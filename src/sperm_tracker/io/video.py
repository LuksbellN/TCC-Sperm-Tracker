from __future__ import annotations

import math
from pathlib import Path

import cv2

from sperm_tracker.schemas import ValidationReport, VideoMetadata


def inspect_video(path: Path, expected: dict, report: ValidationReport) -> VideoMetadata | None:
    if not path.is_file():
        report.add("video_read_error", "Original video file does not exist", path=path)
        return None
    capture = cv2.VideoCapture(str(path))
    try:
        if not capture.isOpened():
            report.add("video_read_error", "Original video could not be opened", path=path)
            return None
        fps = capture.get(cv2.CAP_PROP_FPS)
        reported = capture.get(cv2.CAP_PROP_FRAME_COUNT)
        if not math.isfinite(fps) or fps <= 0 or not math.isfinite(reported):
            report.add("video_read_error", "Video metadata is not finite and usable", path=path)
            return None
        count = 0
        width = height = 0
        while True:
            success, image = capture.read()
            if not success:
                break
            current_height, current_width = image.shape[:2]
            if count == 0:
                width, height = current_width, current_height
            elif (current_width, current_height) != (width, height):
                report.add("video_dimensions_changed", "Decoded frame dimensions changed",
                           path=path, frame_id=count)
            count += 1
        if count == 0:
            report.add("video_read_error", "No video frames could be decoded", path=path)
            return None
        metadata = VideoMetadata(width, height, fps, round(reported), count)
        if metadata.reported_frame_count > 0 and count != metadata.reported_frame_count:
            report.add("video_frame_count_mismatch",
                       "Decoded frame count differs from container metadata", path=path)
        actual = {"width_px": width, "height_px": height, "frame_count": count, "fps": fps}
        for name, value in actual.items():
            if not math.isclose(value, expected[name], rel_tol=0, abs_tol=1e-6):
                report.add("video_metadata_mismatch",
                           f"{name}: expected {expected[name]}, decoded/reported {value}", path=path)
        return metadata
    except cv2.error as error:
        report.add("video_read_error", str(error), path=path)
        return None
    finally:
        capture.release()
