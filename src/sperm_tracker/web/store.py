from __future__ import annotations

import csv
import hashlib
import json
import math
import re
from bisect import bisect_right
from collections import OrderedDict
from functools import lru_cache
from pathlib import Path, PureWindowsPath
from threading import Lock, RLock

import cv2

from sperm_tracker.evaluation.runner import _source

TRACKING_FILES = ("manifest.json", "tracks.csv", "validation.json", "tracking-summary.json", "resolved-config.json")
EVALUATION_FILES = ("manifest.json", "metrics.json", "events.csv", "matches.csv", "validation.json", "tracking-summary.json")


def read_json(path: Path) -> dict:
    value = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(value, dict):
        raise ValueError(f"Objeto JSON esperado: {path.name}")
    return value


@lru_cache(maxsize=128)
def detector_sources(path: Path, digest: str) -> tuple[str, ...]:
    # Portable and older runs retain the detection source in their tracking CSV.
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return tuple(sorted({source.removeprefix("leandro:") for row in csv.DictReader(handle)
                             if (source := (row.get("source") or "").strip())}))


def event_box(row: dict, prefix: str, video: dict) -> list[float] | None:
    values = [row[f"{prefix}_{field}"] for field in ("bbox_x_px", "bbox_y_px", "width_px", "height_px")]
    if not any(values):
        return None
    if not all(values):
        raise ValueError("Caixa de evento incompleta")
    x, y, w, h = box = [float(v) for v in values]
    if (not all(math.isfinite(v) for v in box) or w <= 0 or h <= 0 or x < -1e-6 or y < -1e-6
            or x+w > video["width_px"]+1e-6 or y+h > video["height_px"]+1e-6):
        raise ValueError("Caixa de evento fora das coordenadas originais")
    return box


class RunStore:
    """Bounded cache of immutable snapshots; file signatures invalidate changed artifacts."""
    def __init__(self, root: Path):
        self.root = root.resolve()
        self._cache = OrderedDict()
        self._rejected = OrderedDict()
        self._video_cache = OrderedDict()
        self._digests = OrderedDict()
        self._lock = RLock()
        self.publication_lock = Lock()

    def path(self, run_id: str) -> Path:
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,199}", run_id):
            raise KeyError("Execução não encontrada")
        path = (self.root / run_id).resolve()
        if path.parent != self.root or not path.is_dir():
            raise KeyError("Execução não encontrada")
        return path

    def _metadata(self, run_id: str) -> tuple[Path, dict, Path, set[Path]]:
        path = self.path(run_id)
        manifest = read_json(path / "manifest.json")
        status = manifest.get("status")
        if (manifest.get("schema_version") != 1 or
                (manifest.get("stage"), status) not in (("tracking", "tracked"), ("evaluation", "evaluated"))):
            raise ValueError("A execução não tem um manifesto concluído de tracking ou avaliação")
        source_path = Path(manifest["source_tracking_run"]).resolve() if status == "evaluated" else path
        if not source_path.is_relative_to(self.root) or source_path == self.root:
            raise ValueError("A origem do tracking precisa estar na pasta de execuções configurada")
        files = {source_path / name for name in TRACKING_FILES}
        if status == "evaluated":
            files.update(path / name for name in EVALUATION_FILES)
        return path, manifest, source_path, files

    @staticmethod
    def _video_info(manifest: dict) -> dict:
        inputs = manifest.get("input_files", {})
        if not isinstance(inputs, dict) or not isinstance(inputs.get("video", {}), dict):
            raise ValueError("Metadados do vídeo original inválidos")
        return inputs.get("video", {})

    @staticmethod
    def _provenance(manifest: dict, source_path: Path) -> dict:
        provenance = manifest.get("source_files")
        if not isinstance(provenance, dict) or set(provenance) != set(TRACKING_FILES):
            raise ValueError("A avaliação não tem um mapa completo de arquivos de origem")
        for name, info in provenance.items():
            if (not isinstance(info, dict) or not isinstance(info.get("path"), str)
                    or not isinstance(info.get("sha256"), str)):
                raise ValueError("Metadados de proveniência inválidos")
            file = (source_path / name).resolve()
            if file.parent != source_path or Path(info["path"]).resolve() != file:
                raise ValueError("Proveniência de origem inconsistente")
        return provenance

    @staticmethod
    def _signature(files: set[Path]) -> tuple:
        signatures = []
        for path in sorted(files):
            stat = path.stat()
            signatures.append((str(path), stat.st_mtime_ns, stat.st_ctime_ns, stat.st_size))
        return tuple(signatures)

    def get(self, run_id: str) -> dict:
        with self._lock:
            cached = self._cache.get(run_id)
            if cached and self.path(run_id) == cached[2]["path"]:
                saved_files, saved_signature, value = cached
                try:
                    unchanged = self._signature(saved_files) == saved_signature
                except OSError:
                    unchanged = False
                if unchanged:
                    self._cache.move_to_end(run_id)
                    return value
            path, manifest, source_path, files = self._metadata(run_id)
            signature = self._signature(files)
            try:
                value = self._read_snapshot(path, manifest, source_path)
            except (ValueError, KeyError, TypeError):
                self._rejected[run_id] = signature
                self._rejected.move_to_end(run_id)
                if len(self._rejected) > 16:
                    self._rejected.popitem(last=False)
                raise
            self._rejected.pop(run_id, None)
            self._cache[run_id] = (files, signature, value)
            self._cache.move_to_end(run_id)
            while len(self._cache) > 4:
                self._cache.popitem(last=False)
            return value

    def _read_snapshot(self, path: Path, manifest: dict, source_path: Path) -> dict:
        status = manifest["status"]
        source = _source(source_path)  # validates saved observations; does not open GT or run metrics.
        if source["video_id"] != manifest["video_id"]:
            raise ValueError("O vídeo da avaliação difere do tracking de origem")
        metrics = None
        events = []
        timeline = None
        if status == "evaluated":
            provenance = self._provenance(manifest, source_path)
            for name, info in provenance.items():
                file = source_path / name
                if hashlib.sha256(file.read_bytes()).hexdigest() != info["sha256"]:
                    raise ValueError(f"Arquivo de origem alterado: {name}")
            metrics = read_json(path / "metrics.json")
            if metrics.get("video_id") != source["video_id"] or manifest.get("trace_reconciled") is not True:
                raise ValueError("A avaliação não tem métricas e trace correspondentes")
            for name in ("MOTA", "IDF1", "HOTA", "DetA", "AssA"):
                if not math.isfinite(float(metrics["scores"][name])):
                    raise ValueError("Métrica não finita")
            timeline = [dict(frame_id=f, FP=0, FN=0, IDSW=0, Frag=0) for f in range(source["n"])]
            observations_by_frame = [{r["track_id"]: r["box"] for r in rows} for rows in source["frames"]]
            with (path / "events.csv").open(encoding="utf-8-sig", newline="") as handle:
                for row in csv.DictReader(handle):
                    if row["event"] not in ("FP", "FN", "IDSW", "Frag"):
                        raise ValueError("Evento de avaliação desconhecido")
                    frame = int(row["frame_id"])
                    if not 0 <= frame < source["n"] or row["video_id"] != source["video_id"]:
                        raise ValueError("Evento fora da sequência")
                    gt_box = event_box(row, "gt", source["video"])
                    track_box = event_box(row, "track", source["video"])
                    if ((gt_box is not None) != (row["event"] != "FP")
                            or (track_box is not None) != (row["event"] != "FN")
                            or bool(row["gt_id"]) != (gt_box is not None)
                            or bool(row["track_id"]) != (track_box is not None)):
                        raise ValueError("Identidades e caixas não correspondem ao tipo de evento")
                    if track_box is not None:
                        original_box = observations_by_frame[frame].get(int(row["track_id"]))
                        if original_box is None or not all(math.isclose(a, b, abs_tol=1e-6)
                                                           for a, b in zip(track_box, original_box)):
                            raise ValueError("Caixa de evento difere da observação publicada")
                    iou = float(row["iou"]) if row["iou"] else None
                    if iou is not None and (not math.isfinite(iou) or not 0 <= iou <= 1):
                        raise ValueError("IoU de evento inválida")
                    events.append(dict(event=row["event"], frame_id=frame, gt_id=row["gt_id"] or None,
                        track_id=int(row["track_id"]) if row["track_id"] else None,
                        previous_track_id=int(row["previous_track_id"]) if row["previous_track_id"] else None,
                        iou=iou, gt_box=gt_box, track_box=track_box))
                    timeline[frame][row["event"]] += 1
            for event in ("FP", "FN", "IDSW", "Frag"):
                if sum(row["event"] == event for row in events) != metrics["counts"][event]:
                    raise ValueError("Contagem de eventos difere da métrica salva")
            if (metrics["counts"]["TP"] + metrics["counts"]["FP"] != sum(len(r) for r in source["frames"])
                    or metrics["counts"]["TP"] + metrics["counts"]["FN"] != metrics["reference_observations"]):
                raise ValueError("Totais da comparação diferem das observações salvas")
        points = {}
        for frame, rows in enumerate(source["frames"]):
            for row in rows:
                x, y, w, h = row["box"]
                points.setdefault(row["track_id"], []).append((frame, x+w/2, y+h/2))
        tracks = [dict(track_id=identity, first_frame=rows[0][0], last_frame=rows[-1][0],
            observations=len(rows), missing_frames=rows[-1][0]-rows[0][0]+1-len(rows))
            for identity, rows in sorted(points.items())]
        video_info = self._video_info(source["manifest"])
        video_value = video_info.get("path")
        video_path = Path(video_value).resolve() if video_value else (
            Path(source["config"]["resolved_workspace_root"]) / source["config"]["inputs"]["video"]).resolve()
        return dict(path=path, source_path=source_path, manifest=manifest, source=source, metrics=metrics,
                     events=events, timeline=timeline, points=points, tracks=tracks, video_path=video_path,
                     video_info=video_info)

    def _digest(self, path: Path) -> str:
        signature = self._signature({path})
        with self._lock:
            cached = self._digests.get(path)
            if cached and cached[0] == signature:
                self._digests.move_to_end(path)
                return cached[1]
            with path.open("rb") as handle:
                digest = hashlib.file_digest(handle, "sha256").hexdigest()
            if self._signature({path}) != signature:
                raise ValueError("Arquivo da execução mudou durante a leitura")
            self._digests[path] = (signature, digest)
            self._digests.move_to_end(path)
            if len(self._digests) > 128:
                self._digests.popitem(last=False)
            return digest

    def _result_keys(self, path: Path, manifest: dict, source: Path, tracking: dict) -> tuple[tuple, tuple | None]:
        config = read_json(source / "resolved-config.json")
        video_info = self._video_info(tracking)
        video_hash = video_info.get("sha256")
        video_size = video_info.get("size_bytes")
        video_key = (video_hash, video_size) if (
            isinstance(video_hash, str) and re.fullmatch(r"[a-f0-9]{64}", video_hash)
            and type(video_size) is int and video_size > 0
        ) else (str(source),)
        parameters = json.dumps([config.get("class_ids"), tracking.get("tracker", config.get("tracker"))],
                                sort_keys=True)
        tracks = (manifest["video_id"], video_key, self._digest(source / "tracks.csv"),
                  self._digest(source / "validation.json"), parameters)
        if manifest["status"] == "tracked":
            return tracks, None
        references = manifest.get("reference_files")
        if not references:
            return tracks, (str(path),)
        reference_hashes = sorted((PureWindowsPath(ref["path"]).name, ref["sha256"]) for ref in references)
        criteria = json.dumps([reference_hashes, manifest.get("evaluation_policy"),
                               manifest.get("trackeval", {}).get("revision")], sort_keys=True)
        evaluation = tuple(self._digest(path / name) for name in ("metrics.json", "events.csv", "matches.csv"))
        return tracks, (*evaluation, criteria)

    def result_keys(self, run_id: str) -> tuple[tuple, tuple | None]:
        path, manifest, source, _ = self._metadata(run_id)
        tracking = manifest if source == path else read_json(source / "manifest.json")
        return self._result_keys(path, manifest, source, tracking)

    def _catalogue_entries(self) -> tuple[list, int]:
        runs = []
        ignored = 0
        if self.root.is_dir():
            for path in sorted(self.root.iterdir(), reverse=True):
                if not path.is_dir() or not (path / "manifest.json").is_file():
                    continue
                try:
                    _, manifest, source_path, files = self._metadata(path.name)
                    if not all(file.is_file() for file in files):
                        raise ValueError("A execução não contém todos os arquivos obrigatórios")
                    with self._lock:
                        rejected = self._rejected.get(path.name)
                    if rejected is not None and rejected == self._signature(files):
                        raise ValueError("Uma validação anterior detectou inconsistências na execução")
                    if manifest["status"] == "evaluated":
                        self._provenance(manifest, source_path)
                    tracking_manifest = manifest if source_path == path else read_json(source_path / "manifest.json")
                    video_id = manifest["video_id"]
                    if (not isinstance(video_id, str) or not video_id
                            or tracking_manifest.get("schema_version") != 1
                            or tracking_manifest.get("stage") != "tracking"
                            or tracking_manifest.get("status") != "tracked"
                            or tracking_manifest.get("video_id") != video_id):
                        raise ValueError("A origem do tracking difere da execução")
                    video_info = self._video_info(tracking_manifest)
                    recorded = video_info.get("path")
                    if not recorded and video_info.get("sha256"):
                        config = read_json(source_path / "resolved-config.json")
                        recorded = Path(config["resolved_workspace_root"]) / config["inputs"]["video"]
                    try:
                        available = bool(recorded) and self.video_status(
                            dict(video_path=Path(recorded).resolve(), video_info=video_info))[0]
                    except OSError:
                        available = False
                    finished = manifest.get("finished_at_utc")
                    tracks, evaluation = self._result_keys(path, manifest, source_path, tracking_manifest)
                    detectors = detector_sources(source_path / "tracks.csv", tracks[2])
                    row = dict(id=path.name, video_id=video_id, status=manifest["status"],
                               created_at=finished if isinstance(finished, str) else None,
                               video_available=available, tracker=tracking_manifest.get("tracker") or {},
                               detectors=detectors)
                    if evaluation is not None and len(evaluation) > 1:
                        inputs = tracking_manifest.get("input_files") or {}
                        files = [inputs.get(name) for name in ("video", "detections_csv", "frames_csv")]
                        hashes = [file.get("sha256") if isinstance(file, dict) else None for file in files]
                        if all(isinstance(digest, str) and re.fullmatch(r"[0-9a-f]{64}", digest) for digest in hashes):
                            classes, _ = json.loads(tracks[-1])
                            key = json.dumps([video_id, hashes, classes, evaluation[-1]], sort_keys=True)
                            row["comparison_group"] = hashlib.sha256(key.encode()).hexdigest()
                            if detectors and tracking_manifest.get("tracking_policy"):
                                protocol = json.dumps([video_id, hashes[0], tracks[-1],
                                    tracking_manifest["tracking_policy"], evaluation[-1]], sort_keys=True)
                                row["detector_comparison_group"] = hashlib.sha256(protocol.encode()).hexdigest()
                    runs.append((row, tracks, evaluation))
                except (OSError, ValueError, KeyError, TypeError):
                    ignored += 1
        runs.sort(key=lambda entry: (entry[0]["video_available"], entry[0]["status"] == "evaluated",
                                     entry[0]["created_at"] or "", not entry[0]["id"].startswith("import-"),
                                     entry[0]["id"]), reverse=True)
        return runs, ignored

    def catalogue(self) -> dict:
        with self.publication_lock:
            entries, ignored = self._catalogue_entries()
        available_media = {tracks[1] for row, tracks, _ in entries if row["video_available"]}
        groups = {}
        for row, tracks, evaluation in entries:
            groups.setdefault(tracks, []).append((row, evaluation))
        results, aliases = {}, {}
        for group in groups.values():
            evaluations = {}
            for row, key in group:
                if key is not None:
                    evaluations.setdefault(key, row)
            preferred = next(iter(evaluations.values()), group[0][0])
            for row, key in group:
                representative = evaluations[key] if key is not None else preferred
                if row["id"] == representative["id"]:
                    results[row["id"]] = row
                else:
                    aliases[row["id"]] = representative["id"]
        return dict(runs=[dict(row, video_available=tracks[1] in available_media)
                          for row, tracks, _ in entries if row["id"] in results],
                    aliases=aliases, ignored_runs=ignored)

    def find_equivalent(self, keys: tuple[tuple, tuple | None], require_video: bool) -> dict | None:
        tracks, evaluation = keys
        entries, _ = self._catalogue_entries()
        equivalents = [row for row, other_tracks, other_evaluation in entries
                       if tracks == other_tracks and (evaluation is None or evaluation == other_evaluation)]
        equivalents.sort(key=lambda row: row["status"] == "evaluated", reverse=True)
        for row in equivalents:
            try:
                original, _ = self.resolve_video(self.get(row["id"]))
                if not require_video or original is not None:
                    return dict(row, video_available=original is not None)
            except (OSError, ValueError, KeyError, TypeError):
                continue
        return None

    def details(self, run_id: str) -> dict:
        value = self.get(run_id)
        source, manifest = value["source"], value["manifest"]
        video = source["video"]
        original, video_error = self.resolve_video(value)
        return dict(id=run_id, video_id=source["video_id"], status=manifest["status"],
            width=video["width_px"], height=video["height_px"], fps=video["fps"], frame_count=source["n"],
            observations=sum(len(rows) for rows in source["frames"]), track_count=len(value["tracks"]),
            scientific_class_id=0, metrics=value["metrics"], tracks=value["tracks"],
            input_detections=source["validation"]["counts"].get("source_detections_by_class", {}).get("0",
                source["validation"]["counts"].get("selected_detections")
                if source["validation"].get("selected_classes") == [0] else None),
            timeline=value["timeline"],
            tracker=source["manifest"].get("tracker", source["config"].get("tracker", {})),
            video_available=original is not None, video_error=video_error,
            downloads=["tracks.csv"] + (["metrics.json", "events.csv", "matches.csv"] if value["metrics"] else []))

    def frame(self, run_id: str, frame: int, trail_length: str = "50") -> dict:
        value = self.get(run_id)
        source = value["source"]
        self.check_frame(source, frame)
        observations = []
        for row in source["frames"][frame]:
            points = value["points"][row["track_id"]]
            stop = bisect_right(points, (frame, float("inf"), float("inf")))
            trail = points[0 if trail_length == "all" else max(0, stop-50):stop]
            segments, previous = [], None
            for f, x, y in trail:
                if previous is None or f != previous+1:
                    segments.append([])
                segments[-1].append([x, y])
                previous = f
            x, y, w, h = row["box"]
            observations.append(dict(track_id=row["track_id"], box=row["box"], center=[x+w/2, y+h/2], segments=segments))
        return dict(frame_id=frame, timestamp_s=frame/source["video"]["fps"], observations=observations,
                    event_counts={key: value["timeline"][frame][key] for key in ("FP", "FN", "IDSW", "Frag")}
                    if value["timeline"] is not None else None)

    def playback(self, run_id: str) -> dict:
        source = self.get(run_id)["source"]
        video = source["video"]
        return dict(fps=video["fps"], frame_count=source["n"],
                    width=video["width_px"], height=video["height_px"], frames=source["frames"])

    def video(self, run_id: str) -> Path:
        return self._require_video(self.get(run_id))

    def _require_video(self, value: dict) -> Path:
        path, error = self.resolve_video(value)
        if path is not None:
            return path
        if not value["video_path"].is_file():
            raise FileNotFoundError(error)
        raise ValueError(error)

    def resolve_video(self, value: dict) -> tuple[Path | None, str | None]:
        valid, error = self.video_status(value)
        if valid:
            return value["video_path"], None
        info = value["video_info"]
        expected = info.get("sha256")
        if not isinstance(expected, str) or not re.fullmatch(r"[a-f0-9]{64}", expected):
            return None, error
        # A portable evaluation may share a verified original with another run.
        for entry in self.root.iterdir():
            if not (entry / "manifest.json").is_file():
                continue
            try:
                manifest = read_json(self.path(entry.name) / "manifest.json")
                if manifest.get("status") != "tracked":
                    continue
                candidate = self._video_info(manifest)
                if candidate.get("sha256") != expected or candidate.get("size_bytes") != info.get("size_bytes"):
                    continue
                recorded = candidate.get("path")
                if not recorded:
                    config = read_json(entry / "resolved-config.json")
                    recorded = Path(config["resolved_workspace_root"]) / config["inputs"]["video"]
                path = Path(recorded).resolve()
                if path != value["video_path"] and self.video_status(dict(video_path=path, video_info=info))[0]:
                    return path, None
            except (OSError, ValueError, KeyError, TypeError):
                continue
        return None, error

    @staticmethod
    def check_frame(source, frame):
        if not 0 <= frame < source["n"]:
            raise IndexError("Quadro fora da sequência")

    def video_status(self, value: dict) -> tuple[bool, str | None]:
        path, info = value["video_path"], value["video_info"]
        if not path.is_file():
            return False, "Vídeo original indisponível. Métricas e trajetórias continuam disponíveis."
        expected_hash, expected_size = info.get("sha256"), info.get("size_bytes")
        if (not isinstance(expected_hash, str) or not re.fullmatch(r"[0-9a-f]{64}", expected_hash)
                or type(expected_size) is not int or expected_size <= 0):
            return False, "O vídeo não tem hash de origem válido; não é possível confirmar o quadro original."
        with self._lock:
            stat = path.stat()
            signature = (stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns, stat.st_ino)
            key = (str(path), expected_hash, expected_size)
            cached = self._video_cache.get(key)
            if cached and cached[0] == signature:
                valid = cached[1]
                self._video_cache.move_to_end(key)
            else:
                with path.open("rb") as handle:
                    valid = stat.st_size == expected_size and hashlib.file_digest(handle, "sha256").hexdigest() == expected_hash
                current = path.stat()
                valid = valid and signature == (current.st_size, current.st_mtime_ns, current.st_ctime_ns, current.st_ino)
                self._video_cache[key] = (signature, valid)
                while len(self._video_cache) > 32:
                    self._video_cache.popitem(last=False)
        return (True, None) if valid else (False,
            "Vídeo original alterado em relação à execução. Métricas e trajetórias continuam disponíveis, sem sobreposição.")

    def image(self, run_id: str, frame: int) -> bytes:
        value = self.get(run_id)
        self.check_frame(value["source"], frame)
        capture = cv2.VideoCapture(str(self._require_video(value)))
        try:
            if not capture.isOpened():
                raise ValueError("Não foi possível abrir o vídeo original")
            capture.set(cv2.CAP_PROP_POS_FRAMES, frame)
            ok, image = capture.read()
            video = value["source"]["video"]
            if not ok or image.shape[:2] != (video["height_px"], video["width_px"]):
                raise ValueError("Não foi possível ler o quadro nas dimensões registradas")
            encoded, jpeg = cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, 88])
            if not encoded:
                raise ValueError("Não foi possível apresentar o quadro")
            return jpeg.tobytes()
        finally:
            capture.release()

    def download(self, run_id: str, name: str) -> Path:
        value = self.get(run_id)
        if name == "tracks.csv":
            return value["source_path"] / name
        if value["metrics"] is not None and name in ("metrics.json", "events.csv", "matches.csv"):
            return value["path"] / name
        raise KeyError("Arquivo não disponível para download")
