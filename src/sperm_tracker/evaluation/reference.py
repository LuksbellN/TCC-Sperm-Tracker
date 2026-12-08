from __future__ import annotations

import hashlib
import math
import re
from pathlib import Path


def read_reference(directory: Path, video_id: str, frame_count: int,
                   width: int, height: int) -> dict:
    """Read VISEM FTID labels; retain textual identities and select scientific class 0."""
    if not directory.is_dir():
        raise ValueError(f"Reference directory does not exist: {directory}")
    pattern = re.compile(re.escape(video_id) + r"_frame_(\d+)_with_ftid\.txt")
    paths = {}
    for path in directory.glob("*_with_ftid.txt"):
        match = pattern.fullmatch(path.name)
        if match is None:
            raise ValueError(f"Unexpected reference filename: {path.name}")
        frame = int(match[1])
        if frame in paths or not 0 <= frame < frame_count:
            raise ValueError(f"Duplicate or out-of-range reference frame: {path.name}")
        paths[frame] = path
    if set(paths) != set(range(frame_count)):
        raise ValueError("Reference must contain exactly one label file for every video frame")
    frames, identities, files = [], {}, []
    for frame in range(frame_count):
        path = paths[frame]
        rows, seen = [], set()
        content = path.read_bytes()
        for line_number, line in enumerate(content.decode("utf-8-sig").splitlines(), 1):
            if not line.strip():
                continue
            fields = line.split()
            if len(fields) != 6:
                raise ValueError(f"Expected 6 FTID fields: {path.name}:{line_number}")
            identity, raw_class, *values = fields
            cls = int(raw_class)
            box = [float(v) for v in values]
            if identity in seen:
                raise ValueError(f"Duplicate GT identity in frame {frame}: {identity}")
            seen.add(identity)
            if cls not in (0, 1, 2) or not all(math.isfinite(v) for v in box):
                raise ValueError(f"Invalid GT class/coordinates: {path.name}:{line_number}")
            cx, cy, w, h = box
            tolerance = 1e-6
            if (w <= 0 or h <= 0 or cx - w/2 < -tolerance or cy - h/2 < -tolerance
                    or cx + w/2 > 1 + tolerance or cy + h/2 > 1 + tolerance):
                raise ValueError(f"Invalid normalized GT box: {path.name}:{line_number}")
            previous_class = identities.setdefault(identity, cls)
            if previous_class != cls:
                raise ValueError(f"GT identity changes class: {identity}")
            if cls == 0:
                rows.append(dict(gt_id=identity, frame_id=frame,
                    box=[(cx - w/2) * width, (cy - h/2) * height, w * width, h * height]))
        frames.append(sorted(rows, key=lambda r: r["gt_id"]))
        files.append(dict(path=str(path), size_bytes=len(content), sha256=hashlib.sha256(content).hexdigest()))
    selected_ids = sorted({r["gt_id"] for rows in frames for r in rows})
    return dict(frames=frames, ids=selected_ids,
                id_map={identity: i + 1 for i, identity in enumerate(selected_ids)}, files=files)
