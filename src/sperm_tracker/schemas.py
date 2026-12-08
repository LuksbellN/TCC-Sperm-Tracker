from __future__ import annotations

from dataclasses import asdict, dataclass, field
from pathlib import Path


@dataclass(frozen=True, slots=True)
class VideoMetadata:
    width_px: int
    height_px: int
    fps: float
    reported_frame_count: int
    decoded_frame_count: int


@dataclass(frozen=True, slots=True)
class Detection:
    video_id: str
    frame_id: int
    detection_id: int
    class_id: int
    bbox_x_px: float
    bbox_y_px: float
    width_px: float
    height_px: float
    timestamp_s: float
    source: str

    @property
    def x_center_px(self) -> float:
        return self.bbox_x_px + self.width_px / 2

    @property
    def y_center_px(self) -> float:
        return self.bbox_y_px + self.height_px / 2

    def to_record(self) -> dict:
        return {
            "video_id": self.video_id,
            "frame_id": self.frame_id,
            "detection_id": self.detection_id,
            "class_id": self.class_id,
            "bbox_x_px": self.bbox_x_px,
            "bbox_y_px": self.bbox_y_px,
            "width_px": self.width_px,
            "height_px": self.height_px,
            "x_center_px": self.x_center_px,
            "y_center_px": self.y_center_px,
            "timestamp_s": self.timestamp_s,
            "source": self.source,
        }


@dataclass(frozen=True, slots=True)
class FrameBatch:
    video_id: str
    frame_id: int
    timestamp_s: float
    source_detection_count: int
    detections: tuple[Detection, ...]

    def to_record(self) -> dict:
        return {
            "video_id": self.video_id,
            "frame_id": self.frame_id,
            "timestamp_s": self.timestamp_s,
            "source_detection_count": self.source_detection_count,
            "selected_detection_count": len(self.detections),
        }


@dataclass(slots=True)
class ValidationReport:
    video_id: str
    selected_classes: tuple[int, ...]
    video: VideoMetadata | None = None
    counts: dict = field(default_factory=dict)
    issues: list[dict] = field(default_factory=list)
    issue_count: int = 0
    issue_counts_by_code: dict[str, int] = field(default_factory=dict)

    @property
    def valid(self) -> bool:
        return self.issue_count == 0

    def add(self, code: str, message: str, *, path: Path | None = None,
            row_number: int | None = None, frame_id: int | None = None) -> None:
        self.issue_count += 1
        self.issue_counts_by_code[code] = self.issue_counts_by_code.get(code, 0) + 1
        if len(self.issues) < 200:
            self.issues.append({
                "code": code, "message": message,
                "file": str(path) if path else None,
                "row_number": row_number, "frame_id": frame_id,
            })

    def to_record(self) -> dict:
        return {
            "schema_version": 1,
            "valid": self.valid,
            "video_id": self.video_id,
            "selected_classes": list(self.selected_classes),
            "video": asdict(self.video) if self.video else None,
            "counts": self.counts,
            "issue_count": self.issue_count,
            "issue_counts_by_code": self.issue_counts_by_code,
            "issues": self.issues,
            "issues_truncated": self.issue_count > len(self.issues),
        }


@dataclass(frozen=True, slots=True)
class ReaderResult:
    frames: tuple[FrameBatch, ...]
    report: ValidationReport


@dataclass(frozen=True, slots=True)
class TrackObservation:
    detection: Detection
    track_id: int

    def to_record(self) -> dict:
        return self.detection.to_record() | {"track_id": self.track_id}


@dataclass(frozen=True, slots=True)
class TrackingResult:
    observations: tuple[TrackObservation, ...]
    events: tuple[dict, ...]
    summary: dict
