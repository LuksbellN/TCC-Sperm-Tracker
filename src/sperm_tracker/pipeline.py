from __future__ import annotations

from pathlib import Path

from sperm_tracker.artifacts import export_validation
from sperm_tracker.config import ReaderConfig
from sperm_tracker.io.leandro import read_detections
from sperm_tracker.schemas import ReaderResult
from sperm_tracker.tracking.parameters import TrackerParameters


def execute_tracking(config: ReaderConfig, output: Path, started_at: str,
                     parameters: TrackerParameters | None, *, validated: ReaderResult | None = None):
    result = read_detections(config) if validated is None else validated
    tracking = None
    if parameters is not None and result.report.valid:
        from sperm_tracker.tracking.sort_style import track_sequence
        tracking = track_sequence(result, parameters)
    export_validation(config, result, output, started_at,
                      tracking=tracking, tracker_parameters=parameters)
    return result, tracking
