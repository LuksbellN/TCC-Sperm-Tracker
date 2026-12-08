from __future__ import annotations

import csv
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

from sperm_tracker.artifacts import DETECTION_FIELDS
from sperm_tracker.cli import main


def make_run(tmp_path, gt_frames, track_frames):
    run = tmp_path / "tracking"
    run.mkdir()
    reference = tmp_path / "reference"
    reference.mkdir()
    for frame, rows in enumerate(gt_frames):
        (reference / f"13_frame_{frame}_with_ftid.txt").write_text(
            "".join(f"{identity} {cls} {x / 100} {y / 50} 0.1 0.2\n"
                    for identity, cls, x, y in rows), encoding="utf-8")
    records = []
    for frame, rows in enumerate(track_frames):
        for detection, (identity, cls, x, y) in enumerate(rows):
            records.append(dict(video_id="13", frame_id=frame, detection_id=detection,
                class_id=cls, bbox_x_px=x - 5, bbox_y_px=y - 5, width_px=10, height_px=10,
                x_center_px=x, y_center_px=y, timestamp_s=frame / 10, source="fixture", track_id=identity))
    with (run / "tracks.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=DETECTION_FIELDS + ["track_id"])
        writer.writeheader()
        writer.writerows(records)
    metadata = dict(width_px=100, height_px=50, fps=10,
                    decoded_frame_count=len(gt_frames), reported_frame_count=len(gt_frames))
    files = {
        "manifest.json": dict(schema_version=1, stage="tracking", status="tracked", video_id="13",
                              frame_index_base=0, coordinate_unit="pixel", reference_labels_read=False),
        "resolved-config.json": dict(video_id="13", class_ids=[0], resolved_workspace_root=str(tmp_path),
            inputs={"reference_dir": "reference"}, expected_metadata=dict(
                frame_count=len(gt_frames), width_px=100, height_px=50, fps=10),
            evaluation=dict(clear_iou_threshold=0.5, identity_iou_threshold=0.5,
                            hota_thresholds="trackeval_default", do_preproc=False)),
        "validation.json": dict(valid=True, video_id="13", selected_classes=[0], video=metadata,
                                counts=dict(frames=len(gt_frames), selected_detections=len(records))),
        "tracking-summary.json": dict(observations=len(records), tracks_created=len(set(
            r["track_id"] for r in records)), tracking_elapsed_s=0.1, trajectories=[]),
    }
    for name, value in files.items():
        (run / name).write_text(json.dumps(value), encoding="utf-8")
    return run, reference


def evaluate(run, output):
    from sperm_tracker.evaluation.runner import evaluate_run
    return evaluate_run(run, output)


def test_perfect_tracking_official_scores_and_mot_conversion(tmp_path):
    run, _ = make_run(tmp_path, [[("A", 0, 20, 20)]] * 3, [[(7, 0, 20, 20)]] * 3)
    before = {p.name: p.read_bytes() for p in run.iterdir()}
    output = tmp_path / "eval"
    result = evaluate(run, output)
    assert result["scores"]["MOTA"] == pytest.approx(1)
    assert result["scores"]["IDF1"] == pytest.approx(1)
    assert result["scores"]["HOTA"] == pytest.approx(1)
    assert result["counts"] == dict(TP=3, FP=0, FN=0, IDSW=0, Frag=0)
    assert {p.name: p.read_bytes() for p in run.iterdir()} == before
    first = (output / "mot/gt/13/gt/gt.txt").read_text().splitlines()[0].split(",")
    assert first[:2] == ["1", "1"]  # MOT frame base 1; reversible textual GT ID.
    assert first[6:8] == ["1", "1"]  # mark valid; scientific class 0 -> technical class 1.
    assert len(result["hota_thresholds"]) == 19
    assert not hasattr(np, "float") and not hasattr(np, "int")
    manifest = json.loads((output / "manifest.json").read_text())
    assert manifest["status"] == "evaluated" and manifest["reference_labels_read"] is True
    assert manifest["trace_reconciled"] is True
    assert manifest["source_tracking_run"] == str(run.resolve())


def test_switch_is_localized_and_reduces_identity_score(tmp_path):
    run, _ = make_run(tmp_path, [[("A", 0, 20, 20)]] * 4,
                      [[(7, 0, 20, 20)]] * 2 + [[(9, 0, 20, 20)]] * 2)
    output = tmp_path / "eval"
    result = evaluate(run, output)
    assert result["counts"]["IDSW"] == 1
    assert result["scores"]["MOTA"] == pytest.approx(.75)
    assert result["scores"]["IDF1"] == pytest.approx(.5)
    with (output / "events.csv").open() as handle:
        event, = list(csv.DictReader(handle))
    assert (event["event"], event["frame_id"], event["gt_id"], event["track_id"],
            event["previous_track_id"]) == ("IDSW", "2", "A", "9", "7")


def test_missing_extra_and_fragmentation_follow_clear_matching(tmp_path):
    gt = [[("A", 0, 20, 20), ("B", 0, 80, 40)]] * 3
    pred = [[(7, 0, 20, 20), (8, 0, 80, 40)], [(8, 0, 80, 40), (9, 0, 50, 10)],
            [(7, 0, 20, 20), (8, 0, 80, 40)]]
    run, _ = make_run(tmp_path, gt, pred)
    result = evaluate(run, tmp_path / "eval")
    assert result["counts"] == dict(TP=5, FP=1, FN=1, IDSW=0, Frag=1)
    assert result["scores"]["MOTA"] == pytest.approx(2 / 3)


def test_negative_mota_is_preserved(tmp_path):
    run, _ = make_run(tmp_path, [[("A", 0, 20, 20)]],
                      [[(1, 0, 20, 20), (2, 0, 50, 10), (3, 0, 80, 40)]])
    assert evaluate(run, tmp_path / "eval")["scores"]["MOTA"] == pytest.approx(-1)


@pytest.mark.parametrize("empty_gt", [False, True])
def test_empty_sequence_sides_use_official_metric_behavior(tmp_path, empty_gt):
    run, _ = make_run(tmp_path, [[]] if empty_gt else [[("A", 0, 20, 20)]],
                      [[(7, 0, 20, 20)]] if empty_gt else [[]])
    result = evaluate(run, tmp_path / "eval")
    assert result["counts"] == dict(TP=0, FP=int(empty_gt), FN=int(not empty_gt), IDSW=0, Frag=0)
    assert result["scores"]["HOTA"] == 0


def test_completely_empty_prediction_frame_preserves_pinned_clear_fragment_policy(tmp_path):
    run, _ = make_run(tmp_path, [[("A", 0, 20, 20)]] * 3,
                      [[(7, 0, 20, 20)], [], [(7, 0, 20, 20)]])
    result = evaluate(run, tmp_path / "eval")
    assert result["counts"] == dict(TP=2, FP=0, FN=1, IDSW=0, Frag=0)


def test_secondary_classes_are_excluded_from_primary_evaluation(tmp_path):
    run, _ = make_run(tmp_path, [[("A", 0, 20, 20), ("DEBRIS", 1, 80, 40)]],
                      [[(7, 0, 20, 20), (8, 1, 80, 40)]])
    result = evaluate(run, tmp_path / "eval")
    assert result["counts"]["TP"] == 1 and result["reference_observations"] == 1


@pytest.mark.parametrize("corruption", ["missing_frame", "duplicate_gt", "bad_box", "out_of_range"])
def test_invalid_reference_is_rejected_before_metrics(tmp_path, corruption):
    run, reference = make_run(tmp_path, [[("A", 0, 20, 20)]], [[(7, 0, 20, 20)]])
    label = reference / "13_frame_0_with_ftid.txt"
    if corruption == "missing_frame":
        label.unlink()
    elif corruption == "duplicate_gt":
        label.write_text(label.read_text() * 2)
    elif corruption == "bad_box":
        label.write_text("A 0 nan 0.4 0.1 0.2\n")
    else:
        label.rename(reference / "13_frame_1_with_ftid.txt")
    with pytest.raises(ValueError):
        evaluate(run, tmp_path / "eval")
    assert not (tmp_path / "eval/metrics.json").exists()


def test_partial_or_invalid_tracking_is_rejected(tmp_path):
    run, _ = make_run(tmp_path, [[("A", 0, 20, 20)]], [[(7, 0, 20, 20)]])
    (run / "manifest.json").write_text('{"stage":"tracking","status":"started"}')
    with pytest.raises(ValueError, match="completed"):
        evaluate(run, tmp_path / "eval")


def test_duplicate_track_id_in_frame_is_rejected(tmp_path):
    run, _ = make_run(tmp_path, [[("A", 0, 20, 20)]], [[(7, 0, 20, 20), (7, 0, 80, 40)]])
    with pytest.raises(ValueError, match="Duplicate"):
        evaluate(run, tmp_path / "eval")


def test_evaluate_cli_rejects_existing_output(tmp_path, capsys):
    run, _ = make_run(tmp_path, [[("A", 0, 20, 20)]], [[(7, 0, 20, 20)]])
    output = tmp_path / "eval"
    assert main(["evaluate", "--run-dir", str(run), "--output-dir", str(output)]) == 0
    assert json.loads(capsys.readouterr().out)["scores"]["HOTA"] == 1
    assert main(["evaluate", "--run-dir", str(run), "--output-dir", str(output)]) == 2
    assert "already exists" in capsys.readouterr().err


def test_evaluation_cli_stdout_is_json_in_a_fresh_process(tmp_path):
    run, _ = make_run(tmp_path, [[("A", 0, 20, 20)]], [[(7, 0, 20, 20)]])
    result = subprocess.run([sys.executable, "-m", "sperm_tracker", "evaluate", "--run-dir",
        str(run), "--output-dir", str(tmp_path / "eval")], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)["scores"]["MOTA"] == 1
