from __future__ import annotations

import csv
import json
import subprocess
import sys
from pathlib import Path

import pytest

from conftest import write_csv


def run_reader(experiment, *extra):
    return subprocess.run(
        [sys.executable, "-m", "sperm_tracker", "validate",
         "--config", str(experiment["config_path"]),
         "--output-dir", str(experiment["output"]), *extra],
        text=True, capture_output=True, encoding="utf-8",
    )


def read_csv(path: Path):
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def report(experiment):
    return json.loads((experiment["output"] / "validation.json").read_text(encoding="utf-8"))


def test_exports_sorted_observations_and_preserves_empty_frames(experiment):
    result = run_reader(experiment)
    assert result.returncode == 0, result.stderr
    detections = read_csv(experiment["output"] / "detections.csv")
    assert [(int(d["frame_id"]), int(d["detection_id"])) for d in detections] == [(0, 0), (0, 2), (2, 0)]
    assert [(float(d["x_center_px"]), float(d["y_center_px"])) for d in detections] == [(4, 6), (14, 5), (22, 12)]
    assert all(d["class_id"] == "0" for d in detections)
    assert "track_id" not in detections[0]
    assert "reference_track_id" not in detections[0]
    assert "quantidade_anotacoes" not in detections[0]
    frames = read_csv(experiment["output"] / "frames.csv")
    assert [int(f["frame_id"]) for f in frames] == [0, 1, 2]
    assert [int(f["selected_detection_count"]) for f in frames] == [2, 0, 1]
    validation = report(experiment)
    assert validation["valid"] is True
    assert validation["counts"]["source_detections"] == 4
    assert validation["counts"]["selected_detections"] == 3
    assert validation["video"]["decoded_frame_count"] == 3


@pytest.mark.parametrize(("field", "value", "code"), [
    ("caixa_x_px", -1, "invalid_bbox"),
    ("caixa_largura_px", 0, "invalid_bbox"),
    ("caixa_x_px", "NaN", "invalid_number"),
    ("quadro", "1.5", "invalid_integer"),
    ("quadro", 3, "invalid_frame"),
    ("indice_deteccao", -1, "invalid_integer"),
    ("classe", 7, "invalid_class"),
    ("tempo_segundos", 0.1, "timestamp_mismatch"),
    ("imagem_largura_px", 1280, "image_dimensions_mismatch"),
])
def test_rejects_invalid_observations_without_publishing_canonical_csv(experiment, field, value, code):
    experiment["rows"][0][field] = value
    experiment["save"]()
    result = run_reader(experiment)
    assert result.returncode == 1, result.stderr
    assert report(experiment)["valid"] is False
    assert code in {issue["code"] for issue in report(experiment)["issues"]}
    assert not (experiment["output"] / "detections.csv").exists()


def test_duplicate_detection_key_is_invalid_even_across_classes(experiment):
    duplicate = dict(experiment["rows"][0], classe=2)
    experiment["rows"].append(duplicate)
    experiment["frames"][0]["quantidade_deteccoes"] = 3
    experiment["save"]()
    assert run_reader(experiment).returncode == 1
    assert "duplicate_detection" in {i["code"] for i in report(experiment)["issues"]}


def test_missing_empty_frame_is_not_silently_filled(experiment):
    del experiment["frames"][1]
    experiment["save"]()
    assert run_reader(experiment).returncode == 1
    assert "missing_frame" in {i["code"] for i in report(experiment)["issues"]}


def test_declared_counts_include_classes_filtered_out_of_primary_analysis(experiment):
    experiment["frames"][2]["quantidade_deteccoes"] = 1
    experiment["save"]()
    assert run_reader(experiment).returncode == 1
    assert "detection_count_mismatch" in {i["code"] for i in report(experiment)["issues"]}


def test_missing_required_columns_are_reported(experiment):
    for row in experiment["rows"]:
        del row["caixa_x_px"]
    experiment["save"]()
    assert run_reader(experiment).returncode == 1
    assert "missing_columns" in {i["code"] for i in report(experiment)["issues"]}


def test_source_normalized_coordinates_must_match_pixel_box(experiment):
    for row in experiment["rows"]:
        row.update({
            "caixa_centro_x_norm": 0.5, "caixa_centro_y_norm": 0.5,
            "caixa_largura_norm": 0.25, "caixa_altura_norm": 0.25,
        })
    experiment["save"]()
    assert run_reader(experiment).returncode == 1
    assert "normalized_coordinates_mismatch" in {i["code"] for i in report(experiment)["issues"]}


def test_expected_metadata_is_checked_against_decoded_video(experiment):
    experiment["config"]["expected_metadata"]["frame_count"] = 4
    experiment["save"]()
    assert run_reader(experiment).returncode == 1
    assert "video_metadata_mismatch" in {i["code"] for i in report(experiment)["issues"]}


def test_validation_does_not_require_or_read_reference_labels(experiment):
    # The configured reference directory deliberately does not exist.
    assert run_reader(experiment).returncode == 0
    manifest = json.loads((experiment["output"] / "manifest.json").read_text(encoding="utf-8"))
    assert set(manifest["input_files"]) == {"detections_csv", "frames_csv", "video"}
    assert all(len(item["sha256"]) == 64 for item in manifest["input_files"].values())


def test_class_filter_can_leave_all_frames_without_selected_detections(experiment):
    experiment["config"]["class_ids"] = [1]
    experiment["save"]()
    assert run_reader(experiment).returncode == 0
    assert read_csv(experiment["output"] / "detections.csv") == []
    assert len(read_csv(experiment["output"] / "frames.csv")) == 3
    assert report(experiment)["counts"]["selected_detections"] == 0


def test_other_video_rows_are_not_mixed_into_selected_sequence(experiment):
    experiment["rows"].append(dict(experiment["rows"][0], video_id="29", caixa_x_px="invalid"))
    experiment["save"]()
    assert run_reader(experiment).returncode == 0
    assert report(experiment)["counts"]["source_detections"] == 4


def test_existing_run_directory_is_not_overwritten(experiment):
    assert run_reader(experiment).returncode == 0
    original = (experiment["output"] / "manifest.json").read_bytes()
    second = run_reader(experiment)
    assert second.returncode == 2
    assert (experiment["output"] / "manifest.json").read_bytes() == original


def test_invalid_config_exits_cleanly_before_creating_run(experiment):
    experiment["config"]["class_ids"] = [True]
    experiment["save"]()
    result = run_reader(experiment)
    assert result.returncode == 2
    assert "class_ids" in result.stderr
    assert not experiment["output"].exists()


def test_video_id_cannot_create_nested_default_run_directories(experiment):
    video_id = "camera/13"
    experiment["config"]["video_id"] = video_id
    for row in experiment["rows"] + experiment["frames"]:
        row["video_id"] = video_id
    experiment["save"]()
    result = subprocess.run(
        [sys.executable, "-m", "sperm_tracker", "validate", "--config", str(experiment["config_path"])],
        capture_output=True, text=True,
    )
    assert result.returncode == 0, result.stderr
    output = Path(json.loads(result.stdout)["output_dir"])
    assert output.parent == experiment["workspace"] / "Sperm-Tracker" / "artifacts" / "runs"
    assert read_csv(output / "detections.csv")[0]["video_id"] == video_id
