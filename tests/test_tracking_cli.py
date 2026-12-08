from __future__ import annotations

import csv
import json
import subprocess
import sys

import pytest


def run_tracking(experiment):
    return subprocess.run([
        sys.executable, "-m", "sperm_tracker", "track", "--config", str(experiment["config_path"]),
        "--output-dir", str(experiment["output"]),
    ], capture_output=True, text=True, encoding="utf-8")


def configure(experiment):
    experiment["config"]["tracker"] = {
        "name": "sort_style", "iou_threshold": 0.3, "max_age": 3, "min_hits": 1,
    }
    # Two distinct stationary objects; video frame 1 has no detections.
    experiment["rows"][2].update(caixa_x_px=1, caixa_y_px=2, caixa_largura_px=6, caixa_altura_px=8)
    experiment["save"]()


def test_track_command_exports_observed_boxes_and_explicit_lifecycle(experiment):
    configure(experiment)
    completed = run_tracking(experiment)
    assert completed.returncode == 0, completed.stderr
    with (experiment["output"] / "tracks.csv").open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    assert [(int(r["frame_id"]), int(r["detection_id"]), int(r["track_id"])) for r in rows] == [
        (0, 0, 1), (0, 2, 2), (2, 0, 1),
    ]
    assert [(float(r["bbox_x_px"]), float(r["bbox_y_px"])) for r in rows] == [(1, 2), (10, 3), (1, 2)]
    summary = json.loads((experiment["output"] / "tracking-summary.json").read_text(encoding="utf-8"))
    assert summary["observations"] == 3
    assert summary["tracks_created"] == 2
    assert summary["frames_without_observations"] == 1
    manifest = json.loads((experiment["output"] / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["stage"] == "tracking"
    assert manifest["status"] == "tracked"
    assert manifest["reference_labels_read"] is False
    assert "scipy" in manifest["environment"] and "filterpy" in manifest["environment"]
    assert "track-lifecycle.csv" in manifest["outputs"]


def test_invalid_input_never_publishes_tracks(experiment):
    configure(experiment)
    experiment["rows"][0]["caixa_x_px"] = -1
    experiment["save"]()
    completed = run_tracking(experiment)
    assert completed.returncode == 1, completed.stderr
    assert not (experiment["output"] / "tracks.csv").exists()
    assert json.loads((experiment["output"] / "manifest.json").read_text(encoding="utf-8"))["status"] == "input_invalid"


def test_tracking_is_deterministic_and_reference_config_has_no_effect(experiment):
    configure(experiment)
    assert run_tracking(experiment).returncode == 0
    original = (experiment["output"] / "tracks.csv").read_bytes()
    experiment["config"]["inputs"]["reference_dir"] = "Data/a-different-nonexistent-reference"
    experiment["output"] = experiment["output"].parent / "second-run"
    experiment["save"]()
    assert run_tracking(experiment).returncode == 0
    assert (experiment["output"] / "tracks.csv").read_bytes() == original


@pytest.mark.parametrize("field,value", [("max_age", True), ("name", "unknown"), ("min_hits", 0)])
def test_invalid_tracker_configuration_exits_before_creating_output(experiment, field, value):
    configure(experiment)
    experiment["config"]["tracker"][field] = value
    experiment["save"]()
    completed = run_tracking(experiment)
    assert completed.returncode == 2
    assert "Configuration error" in completed.stderr
    assert not experiment["output"].exists()
