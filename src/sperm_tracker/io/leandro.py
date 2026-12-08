from __future__ import annotations

import csv
import math
import re
from collections import Counter, defaultdict
from pathlib import Path

import pandas as pd

from sperm_tracker.config import ReaderConfig
from sperm_tracker.io.video import inspect_video
from sperm_tracker.schemas import Detection, FrameBatch, ReaderResult, ValidationReport

FRAME_COLUMNS = {
    "video_id", "quadro", "tempo_segundos", "imagem_largura_px",
    "imagem_altura_px", "quantidade_deteccoes",
}
DETECTION_COLUMNS = {
    "video_id", "quadro", "tempo_segundos", "algoritmo", "indice_deteccao",
    "classe", "imagem_largura_px", "imagem_altura_px", "caixa_x_px",
    "caixa_y_px", "caixa_largura_px", "caixa_altura_px",
}
NORMALIZED_COLUMNS = (
    "caixa_centro_x_norm", "caixa_centro_y_norm",
    "caixa_largura_norm", "caixa_altura_norm",
)


class InvalidCell(ValueError):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


def _integer(value: str, name: str) -> int:
    if not re.fullmatch(r"[0-9]+", str(value).strip()):
        raise InvalidCell("invalid_integer", f"{name} must be a nonnegative integer")
    return int(value)


def _number(value: str, name: str) -> float:
    try:
        result = float(value)
    except (TypeError, ValueError):
        raise InvalidCell("invalid_number", f"{name} must be numeric") from None
    if not math.isfinite(result):
        raise InvalidCell("invalid_number", f"{name} must be finite")
    return result


def _load_table(path: Path, required: set[str], optional: tuple[str, ...],
                video_id: str, report: ValidationReport) -> pd.DataFrame | None:
    try:
        with path.open(encoding="utf-8-sig", newline="") as handle:
            header = next(csv.reader(handle), [])
        missing = required - set(header)
        if missing:
            report.add("missing_columns", "Missing columns: " + ", ".join(sorted(missing)), path=path)
            return None
        chosen = required | (set(header) & set(optional))
        if any(header.count(column) > 1 for column in chosen):
            report.add("duplicate_columns", "Required/normalized CSV headers are ambiguous", path=path)
            return None
        if optional and set(header) & set(optional) and not set(optional) <= set(header):
            report.add("missing_columns", "Normalized box columns must be supplied together", path=path)
            return None
        table = pd.read_csv(path, dtype=str, keep_default_na=False,
                            usecols=list(chosen), encoding="utf-8-sig")
        return table.loc[table["video_id"].str.strip() == video_id]
    except (OSError, UnicodeError, csv.Error, pd.errors.ParserError, pd.errors.EmptyDataError) as error:
        report.add("csv_read_error", str(error), path=path)
        return None


def _rows(table: pd.DataFrame):
    columns = list(table.columns)
    for values in table.itertuples(index=True, name=None):
        yield int(values[0]) + 2, dict(zip(columns, values[1:]))


def _frame_values(row: dict, metadata):
    frame = _integer(row["quadro"], "quadro")
    if frame >= metadata.decoded_frame_count:
        raise InvalidCell("invalid_frame", "Frame lies outside the decoded sequence")
    width = _integer(row["imagem_largura_px"], "imagem_largura_px")
    height = _integer(row["imagem_altura_px"], "imagem_altura_px")
    if (width, height) != (metadata.width_px, metadata.height_px):
        raise InvalidCell("image_dimensions_mismatch", "CSV dimensions differ from the original video")
    timestamp = _number(row["tempo_segundos"], "tempo_segundos")
    if not math.isclose(timestamp, frame / metadata.fps, rel_tol=0, abs_tol=1e-6):
        raise InvalidCell("timestamp_mismatch", "Timestamp does not match frame/FPS")
    return frame, timestamp


def read_detections(config: ReaderConfig) -> ReaderResult:
    """Read detector observations only; never open annotated reference labels."""
    report = ValidationReport(config.video_id, config.class_ids)
    metadata = inspect_video(config.video, config.expected_metadata, report)
    report.video = metadata
    if metadata is None:
        return ReaderResult((), report)
    frame_table = _load_table(config.frames_csv, FRAME_COLUMNS, (), config.video_id, report)
    detection_table = _load_table(
        config.detections_csv, DETECTION_COLUMNS, NORMALIZED_COLUMNS, config.video_id, report,
    )
    if frame_table is None or detection_table is None:
        return ReaderResult((), report)

    frames = {}
    for row_number, row in _rows(frame_table):
        try:
            frame, timestamp = _frame_values(row, metadata)
            count = _integer(row["quantidade_deteccoes"], "quantidade_deteccoes")
            if frame in frames:
                raise InvalidCell("duplicate_frame", "Frame has more than one coverage record")
            frames[frame] = (timestamp, count)
        except InvalidCell as error:
            report.add(error.code, str(error), path=config.frames_csv, row_number=row_number)
    for frame in range(metadata.decoded_frame_count):
        if frame not in frames:
            report.add("missing_frame", "Frame is absent or invalid in coverage CSV",
                       path=config.frames_csv, frame_id=frame)

    observed_counts = Counter()
    source_classes = Counter()
    selected = defaultdict(list)
    seen_keys = set()
    for row_number, row in _rows(detection_table):
        try:
            # Count every source observation, including classes excluded by the filter.
            raw_frame = _integer(row["quadro"], "quadro")
            observed_counts[raw_frame] += 1
            frame, timestamp = _frame_values(row, metadata)
            detection_id = _integer(row["indice_deteccao"], "indice_deteccao")
            key = (frame, detection_id)
            if key in seen_keys:
                raise InvalidCell("duplicate_detection", "Detection key is duplicated across source observations")
            seen_keys.add(key)
            cls = _integer(row["classe"], "classe")
            if cls not in (0, 1, 2):
                raise InvalidCell("invalid_class", "Unknown VISEM class")
            source_classes[cls] += 1
            x = _number(row["caixa_x_px"], "caixa_x_px")
            y = _number(row["caixa_y_px"], "caixa_y_px")
            width = _number(row["caixa_largura_px"], "caixa_largura_px")
            height = _number(row["caixa_altura_px"], "caixa_altura_px")
            if (x < 0 or y < 0 or width <= 0 or height <= 0
                    or x + width > metadata.width_px + 1e-6
                    or y + height > metadata.height_px + 1e-6):
                raise InvalidCell("invalid_bbox", "Box is nonpositive or outside the original image")
            algorithm = row["algoritmo"].strip()
            if not algorithm:
                raise InvalidCell("invalid_source", "Detector algorithm is missing")
            detection = Detection(config.video_id, frame, detection_id, cls,
                                  x, y, width, height, timestamp, "leandro:" + algorithm)
            if all(column in row for column in NORMALIZED_COLUMNS):
                values = [_number(row[column], column) for column in NORMALIZED_COLUMNS]
                expected = [
                    detection.x_center_px / metadata.width_px,
                    detection.y_center_px / metadata.height_px,
                    width / metadata.width_px, height / metadata.height_px,
                ]
                if any(not 0 <= value <= 1 or not math.isclose(value, want, rel_tol=0, abs_tol=1e-6)
                       for value, want in zip(values, expected)):
                    raise InvalidCell("normalized_coordinates_mismatch",
                                      "Normalized coordinates do not match the pixel box")
            if cls in config.class_ids:
                selected[frame].append(detection)
        except InvalidCell as error:
            report.add(error.code, str(error), path=config.detections_csv, row_number=row_number)

    batches = []
    for frame, (timestamp, count) in sorted(frames.items()):
        if observed_counts[frame] != count:
            report.add("detection_count_mismatch",
                       f"Declared {count} detections; found {observed_counts[frame]}",
                       path=config.frames_csv, frame_id=frame)
        detections = tuple(sorted(selected[frame], key=lambda detection: detection.detection_id))
        batches.append(FrameBatch(config.video_id, frame, timestamp, count, detections))
    report.counts = {
        "frames": len(batches),
        "source_detections": len(detection_table),
        "source_detections_by_class": {str(k): v for k, v in sorted(source_classes.items())},
        "selected_detections": sum(len(batch.detections) for batch in batches),
        "frames_without_source_detections": sum(batch.source_detection_count == 0 for batch in batches),
        "frames_without_selected_detections": sum(not batch.detections for batch in batches),
    }
    return ReaderResult(tuple(batches), report)
