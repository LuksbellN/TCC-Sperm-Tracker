from __future__ import annotations

import json
import logging
import re
from collections import OrderedDict
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path
from threading import Lock
from typing import Iterable
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field

from sperm_tracker.artifacts import write_json
from sperm_tracker.config import ReaderConfig, load_config
from sperm_tracker.evaluation.runner import evaluate_run
from sperm_tracker.io.leandro import read_detections
from sperm_tracker.pipeline import execute_tracking
from sperm_tracker.schemas import ReaderResult
from sperm_tracker.tracking.parameters import TrackerParameters
from sperm_tracker.web.store import EVALUATION_FILES, TRACKING_FILES

logger = logging.getLogger(__name__)


def file_signatures(paths: Iterable[Path]) -> tuple:
    signatures = []
    for path in paths:
        stat = path.stat()
        signatures.append((path, stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns, stat.st_ino))
    return tuple(signatures)


class SimulationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    video_id: str = Field(min_length=1, max_length=24)
    max_age: int = Field(strict=True, ge=0)
    iou_threshold: float = Field(strict=True, gt=0, le=1, allow_inf_nan=False)


class SimulationService:
    def __init__(self, configs: Path, runs: Path):
        self.configs = configs
        self.runs = runs
        self.lock = Lock()
        self.jobs: dict[str, dict] = {}
        self.running: str | None = None
        self.validated: tuple[tuple, ReaderResult] | None = None
        self.completed: OrderedDict[tuple, tuple[dict, tuple[Path, ...], tuple]] = OrderedDict()

    def _config(self, video_id: str) -> ReaderConfig:
        if not re.fullmatch(r"[0-9]{1,24}", video_id):
            raise KeyError(video_id)
        path = self.configs / f"video{video_id}.json"
        if not path.is_file():
            raise KeyError(video_id)
        config = load_config(path)
        if config.video_id != video_id or not all(
                path.is_file() for path in (config.detections_csv, config.frames_csv, config.video)):
            raise KeyError(video_id)
        return config

    @staticmethod
    def _reference_available(config: ReaderConfig) -> bool:
        reference = config.raw["inputs"].get("reference_dir")
        if not reference or 0 not in config.class_ids:
            return False
        directory = config.workspace_root / reference
        return directory.is_dir() and any(directory.glob(f"{config.video_id}_frame_*_with_ftid.txt"))

    @staticmethod
    def _input_key(config: ReaderConfig) -> tuple:
        return (config.video_id, config.class_ids, tuple(sorted(config.expected_metadata.items())),
                file_signatures((config.video, config.detections_csv, config.frames_csv)))

    @staticmethod
    def _result_key(config: ReaderConfig, values: dict, input_key: tuple) -> tuple:
        reference = config.raw["inputs"].get("reference_dir")
        labels = ()
        if reference and 0 in config.class_ids:
            directory = config.workspace_root / reference
            labels = file_signatures(sorted(directory.glob("*_with_ftid.txt")))
        return (input_key, json.dumps(config.raw, sort_keys=True), values["max_age"], values["iou_threshold"], labels)

    def inputs(self) -> list[dict]:
        inputs = []
        for path in sorted(self.configs.glob("video*.json")):
            try:
                config = self._config(path.stem.removeprefix("video"))
                defaults = TrackerParameters.from_mapping(config.raw["tracker"])
                inputs.append(dict(video_id=config.video_id, frame_count=config.expected_metadata["frame_count"],
                                   evaluation_available=self._reference_available(config),
                                   max_age=defaults.max_age, iou_threshold=defaults.iou_threshold))
            except (OSError, KeyError, ValueError, TypeError):
                continue
        return inputs

    def start(self, request: SimulationRequest) -> tuple[dict, ReaderConfig | None]:
        config = self._config(request.video_id)
        if request.max_age > config.expected_metadata["frame_count"]:
            raise ValueError("A memória deve caber na quantidade de quadros do vídeo.")
        values = request.model_dump()
        with self.lock:
            if self.running is not None:
                current = self.jobs[self.running]
                if all(current[key] == value for key, value in values.items()):
                    return current.copy(), None
                raise RuntimeError("Já existe uma simulação em andamento. Aguarde a conclusão.")
            if self.completed:
                key = self._result_key(config, values, self._input_key(config))
                saved = self.completed.get(key)
                if saved:
                    job, files, previous = saved
                    try:
                        unchanged = file_signatures(files) == previous
                    except OSError:
                        unchanged = False
                    if unchanged:
                        self.completed.move_to_end(key)
                        self.jobs[request.video_id] = job | {"reused": True}
                        return self.jobs[request.video_id].copy(), None
                    del self.completed[key]
            job = dict(id=uuid4().hex, **values, status="tracking", evaluation=None, run_id=None, error=None)
            self.jobs[request.video_id] = job
            self.running = request.video_id
            return job.copy(), config

    def latest(self, video_id: str) -> dict | None:
        with self.lock:
            job = self.jobs.get(video_id)
            return job.copy() if job else None

    def _update(self, video_id: str, **values) -> None:
        with self.lock:
            self.jobs[video_id].update(values)

    def run(self, job: dict, config: ReaderConfig) -> None:
        video = config.video_id
        track_dir = self.runs / f"simulation-{job['id']}-tracking"
        evaluation_dir = self.runs / f"simulation-{job['id']}-evaluation"
        try:
            started = datetime.now(timezone.utc).isoformat()
            input_key = self._input_key(config)
            result_key = self._result_key(config, job, input_key)
            validation = self.validated
            if validation and validation[0] == input_key:
                result = validation[1]
            else:
                result = read_detections(config)
                if result.report.valid and self._input_key(config) == input_key:
                    self.validated = (input_key, result)
            tracker = dict(config.raw["tracker"], max_age=job["max_age"], iou_threshold=job["iou_threshold"])
            parameters = TrackerParameters.from_mapping(tracker)
            snapshot = config.raw | {"workspace_root": str(config.workspace_root), "tracker": tracker}
            track_dir.mkdir(parents=True, exist_ok=False)
            config_path = track_dir / "simulation-config.json"
            write_json(config_path, snapshot)
            result, _ = execute_tracking(replace(config, path=config_path, raw=snapshot), track_dir,
                                         started, parameters, validated=result)
            if not result.report.valid:
                self._update(video, status="failed", error="Os dados de entrada não passaram na validação.")
                return
            run_id, evaluation = track_dir.name, "unavailable"
            if self._reference_available(config):
                self._update(video, status="evaluating")
                try:
                    evaluate_run(track_dir, evaluation_dir)
                    run_id, evaluation = evaluation_dir.name, "complete"
                except Exception:
                    logger.exception("Simulation evaluation failed for video %s", video)
                    evaluation = "failed"
            self._update(video, status="done", run_id=run_id, evaluation=evaluation)
            if evaluation != "failed":
                files = tuple(track_dir / name for name in TRACKING_FILES)
                if evaluation == "complete":
                    files += tuple(evaluation_dir / name for name in EVALUATION_FILES)
                try:
                    if self._result_key(config, job, self._input_key(config)) != result_key:
                        return
                    output_key = file_signatures(files)
                except OSError:
                    return
                with self.lock:
                    self.completed[result_key] = (self.jobs[video].copy(), files, output_key)
                    self.completed.move_to_end(result_key)
                    while len(self.completed) > 16:
                        self.completed.popitem(last=False)
        except Exception:
            logger.exception("Simulation failed for video %s", video)
            self._update(video, status="failed", error="Não foi possível concluir o rastreamento.")
        finally:
            with self.lock:
                self.running = None
