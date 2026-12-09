"""Build a read-only Vercel deployment from evaluated runs and public VISEM media."""
from __future__ import annotations

import gzip
import json
import re
import shutil
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

from sperm_tracker.web.store import RunStore

MAX_UPLOAD_BYTES = 100_000_000
DETECTORS = {"blobs", "yolo", "faster_rcnn", "faster-rcnn", "watershed", "limiarizacao"}


def _write_json(path: Path, data: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(path, "wt", encoding="utf-8", compresslevel=4) as stream:
        json.dump(data, stream, separators=(",", ":"), allow_nan=False)


def _select(data: dict, *names: str) -> dict:
    return {name: data[name] for name in names if name in data}


def _public_run(run: dict, index: int) -> dict:
    return dict(id=f'{run["video_id"]}-{index}', video_id=run["video_id"], status="evaluated",
                video_available=True,
                tracker=_select(run["tracker"], "max_age", "iou_threshold", "min_hits"),
                detectors=[name for name in run["detectors"] if name in DETECTORS],
                **_select(run, "comparison_group", "detector_comparison_group"))


def build_publication(store: RunStore, visem_root: Path, frontend: Path, output: Path) -> dict:
    """Package the frontend and a fixed catalogue. Output must be a new directory."""
    if output.exists():
        raise ValueError("Escolha um diretório de saída novo.")
    if not (frontend / "index.html").is_file():
        raise ValueError("Compile a edição de consulta antes de gerar a publicação.")
    # Copy only Vite's entry point and compiled assets. Never copy arbitrary public files.
    if any(path.is_symlink() for path in frontend.rglob("*")):
        raise ValueError("O build contém links simbólicos.")
    visem_root = visem_root.resolve(strict=True)
    runs = [run for run in store.catalogue()["runs"] if run["status"] == "evaluated" and run["video_available"]]
    if not runs:
        raise ValueError("Nenhuma execução avaliada com vídeo está disponível.")
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as temporary:
        staging = Path(temporary) / "output"
        static = staging / "static"
        static.mkdir(parents=True)
        shutil.copyfile(frontend / "index.html", static / "index.html")
        shutil.copytree(frontend / "assets", static / "assets")
        public = static / "published"
        media = public / "media"
        media.mkdir(parents=True)
        indexed: Counter[str] = Counter()
        catalogue = []
        for run in runs:
            video_id = run["video_id"]
            if not re.fullmatch(r"[0-9]{1,6}", video_id):
                raise ValueError("A publicação aceita apenas vídeos identificados no VISEM-Tracking.")
            original = (visem_root / video_id / f"{video_id}.mp4").resolve()
            value = store.get(run["id"])
            if not original.is_relative_to(visem_root) or not store.video_status(
                    dict(video_path=original, video_info=value["video_info"]))[0]:
                raise ValueError(f"O vídeo {video_id} difere do original VISEM informado.")
            if not indexed[video_id]:
                shutil.copyfile(original, media / f"{video_id}.mp4")
                (media / f"{video_id}.jpg").write_bytes(store.image(run["id"], 0))
            indexed[video_id] += 1
            row = _public_run(run, indexed[video_id])
            catalogue.append(row)
            detail = store.details(run["id"])
            metrics = detail["metrics"]
            public_metrics = dict(
                scores=_select(metrics["scores"], "MOTA", "IDF1", "HOTA", "DetA", "AssA"),
                counts=_select(metrics["counts"], "TP", "FP", "FN", "IDSW", "Frag"),
                thresholds=_select(metrics["thresholds"], "clear_iou_threshold", "identity_iou_threshold"),
                **_select(metrics, "reference_observations", "reference_identities"),
            )
            folder = public / "runs" / row["id"]
            _write_json(folder / "detail.json.gz", dict(row, downloads=[], metrics=public_metrics, **_select(
                detail, "width", "height", "fps", "frame_count", "observations", "track_count",
                "input_detections", "timeline", "tracks")))
            _write_json(folder / "playback.json.gz", store.playback(run["id"]))
            # Keep reference IDs consistent within a run without exporting the original identifiers.
            reference_ids: dict[str, str] = {}
            events = []
            for item in value["events"]:
                key = item["gt_id"]
                public_id = reference_ids.setdefault(key, str(len(reference_ids) + 1)) if key else None
                events.append(dict(gt_id=public_id, **_select(
                    item, "frame_id", "event", "track_id", "previous_track_id", "iou", "gt_box", "track_box")))
            _write_json(folder / "events.json.gz", events)
        _write_json(public / "catalogue.json.gz", {"runs": catalogue})
        headers = {
            "Content-Security-Policy": "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
            "img-src 'self' blob: data:; media-src 'self'; connect-src 'self'; "
            "object-src 'none'; base-uri 'self'; frame-ancestors 'none'; form-action 'none'",
            "Referrer-Policy": "no-referrer",
            "X-Content-Type-Options": "nosniff",
        }
        (staging / "config.json").write_text(json.dumps({
            "version": 3,
            "routes": [
                {"src": "/api(?:/.*)?", "status": 404},
                {"src": "/(.*)", "headers": headers, "continue": True},
            ],
        }, indent=2), encoding="utf-8")
        size = sum(path.stat().st_size for path in staging.rglob("*") if path.is_file())
        if size > MAX_UPLOAD_BYTES:
            raise ValueError(f"A publicação ocupa {size} bytes e ultrapassa o limite de 100 MB desta entrega.")
        staging.rename(output)
    return dict(videos=len(indexed), runs=len(catalogue), bytes=size)
