from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True, slots=True)
class ReaderConfig:
    path: Path
    raw: dict
    workspace_root: Path
    video_id: str
    class_ids: tuple[int, ...]
    detections_csv: Path
    frames_csv: Path
    video: Path
    expected_metadata: dict
    output_root: Path


def _reject_constant(value: str):
    raise ValueError(f"Non-finite JSON value: {value}")


def load_config(path: Path) -> ReaderConfig:
    path = path.resolve()
    raw = json.loads(path.read_text(encoding="utf-8-sig"), parse_constant=_reject_constant)
    if not isinstance(raw, dict):
        raise ValueError("Configuration must be a JSON object")
    root_value = raw.get("workspace_root")
    if not isinstance(root_value, str) or not root_value.strip():
        raise ValueError("workspace_root must be a nonempty path")
    root = (path.parent / root_value).resolve()
    if not root.is_dir():
        raise ValueError("workspace_root must exist")
    video_id = raw.get("video_id")
    if not isinstance(video_id, str) or not video_id.strip():
        raise ValueError("video_id must be nonempty text")
    classes = raw.get("class_ids")
    if (not isinstance(classes, list) or not classes
            or any(type(c) is not int or c not in (0, 1, 2) for c in classes)
            or len(set(classes)) != len(classes)):
        raise ValueError("class_ids must contain distinct integers from 0, 1, 2")
    inputs = raw.get("inputs")
    if not isinstance(inputs, dict):
        raise ValueError("inputs must be an object")

    def input_path(name: str) -> Path:
        value = inputs.get(name)
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"inputs.{name} must be a nonempty path")
        return (root / value).resolve()

    expected = raw.get("expected_metadata")
    if not isinstance(expected, dict):
        raise ValueError("expected_metadata must be an object")
    for name in ("frame_count", "width_px", "height_px"):
        if type(expected.get(name)) is not int or expected[name] <= 0:
            raise ValueError(f"expected_metadata.{name} must be a positive integer")
    fps = expected.get("fps")
    if type(fps) not in (int, float) or not math.isfinite(fps) or fps <= 0:
        raise ValueError("expected_metadata.fps must be finite and positive")
    output = raw.get("output_root")
    if not isinstance(output, str) or not output.strip():
        raise ValueError("output_root must be a nonempty path")
    return ReaderConfig(
        path, raw, root, video_id.strip(), tuple(sorted(classes)),
        input_path("detections_csv"), input_path("frames_csv"), input_path("video"),
        expected, (root / output).resolve(),
    )
