from __future__ import annotations

import csv
import hashlib
import json
import platform
from dataclasses import asdict
from datetime import datetime, timezone
from importlib.metadata import version
from pathlib import Path

from sperm_tracker.config import ReaderConfig
from sperm_tracker.schemas import ReaderResult, TrackingResult
from sperm_tracker.tracking.parameters import TrackerParameters

DETECTION_FIELDS = [
    "video_id", "frame_id", "detection_id", "class_id",
    "bbox_x_px", "bbox_y_px", "width_px", "height_px",
    "x_center_px", "y_center_px", "timestamp_s", "source",
]
FRAME_FIELDS = [
    "video_id", "frame_id", "timestamp_s",
    "source_detection_count", "selected_detection_count",
]


def write_json(path: Path, value: dict) -> None:
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
                    encoding="utf-8")


def file_info(path: Path) -> dict:
    try:
        digest = hashlib.sha256()
        with path.open("rb") as handle:
            for block in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(block)
        return {"path": str(path), "size_bytes": path.stat().st_size, "sha256": digest.hexdigest()}
    except OSError as error:
        return {"path": str(path), "error": str(error)}


def _write_csv(path: Path, fields: list[str], rows) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def export_validation(config: ReaderConfig, result: ReaderResult,
                      output: Path, started_at: str, *, tracking: TrackingResult | None = None,
                      tracker_parameters: TrackerParameters | None = None) -> None:
    write_json(output / "resolved-config.json", config.raw | {
        "resolved_workspace_root": str(config.workspace_root),
    })
    write_json(output / "validation.json", result.report.to_record())
    names = ["resolved-config.json", "validation.json", "manifest.json"]
    if result.report.valid:
        _write_csv(output / "detections.csv", DETECTION_FIELDS,
                   (d.to_record() for frame in result.frames for d in frame.detections))
        _write_csv(output / "frames.csv", FRAME_FIELDS, (frame.to_record() for frame in result.frames))
        names += ["detections.csv", "frames.csv"]
    if tracking is not None:
        _write_csv(output / "tracks.csv", DETECTION_FIELDS + ["track_id"],
                   (observation.to_record() for observation in tracking.observations))
        _write_csv(output / "track-lifecycle.csv", [
            "video_id", "frame_id", "track_id", "class_id", "event", "missing_frames", "reason",
        ], tracking.events)
        write_json(output / "tracking-summary.json", tracking.summary)
        names += ["tracks.csv", "track-lifecycle.csv", "tracking-summary.json"]
    manifest = {
        "schema_version": 1, "stage": "tracking" if tracker_parameters else "read_and_standardize",
        "status": "tracked" if tracking else ("validated" if result.report.valid else "input_invalid"),
        "video_id": config.video_id, "started_at_utc": started_at,
        "finished_at_utc": datetime.now(timezone.utc).isoformat(),
        "coordinate_unit": "pixel", "frame_index_base": 0,
        "position_measure": "bounding_box_center",
        "reference_labels_read": False,
        "config": file_info(config.path),
        "input_files": {
            "detections_csv": file_info(config.detections_csv),
            "frames_csv": file_info(config.frames_csv),
            "video": file_info(config.video),
        },
        "environment": {
            "python": platform.python_version(), "platform": platform.platform(),
            "sperm-tracker": version("sperm-tracker"),
            **{name: version(name) for name in ("numpy", "pandas", "opencv-python-headless")},
        },
        "counts": result.report.counts, "outputs": names,
    }
    if tracker_parameters is not None:
        manifest["tracker"] = {"name": "sort_style", **asdict(tracker_parameters)}
        manifest["environment"].update({name: version(name) for name in ("scipy", "filterpy")})
        manifest["tracking_policy"] = {
            "state": ["center_x", "center_y", "area", "aspect_ratio", "velocity_x", "velocity_y", "velocity_area"],
            "time_step": "one_frame", "assignment": "maximum_total_iou_then_threshold_rejection_by_class",
            "initial_covariance_diagonal": [10, 10, 10, 10, 10000, 10000, 10000],
            "measurement_noise_diagonal": [1, 1, 10, 10],
            "process_noise_diagonal": [1, 1, 1, 1, 0.01, 0.01, 0.0001],
            "published_boxes": "original_observations", "publish_prediction_only": False,
            "id_scope": "one_video", "confirmation": "consecutive_hits_then_permanent_confirmation",
            "expiry": "terminate_after_more_than_max_age_completed_missing_frames",
        }
        if tracking is not None:
            manifest["tracking_counts"] = {key: value for key, value in tracking.summary.items()
                                            if key != "trajectories"}
    write_json(output / "manifest.json", manifest)
