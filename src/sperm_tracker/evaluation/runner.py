from __future__ import annotations

import csv
import json
import math
import platform
import shutil
from datetime import datetime, timezone
from importlib.metadata import version
from pathlib import Path

import numpy as np

from sperm_tracker.artifacts import DETECTION_FIELDS, _write_csv, file_info, write_json
from sperm_tracker.evaluation.official import REVISION, json_value, load_official
from sperm_tracker.evaluation.reference import read_reference
from sperm_tracker.evaluation.trace import FIELDS, clear_trace


def _json(path: Path) -> dict:
    value = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(value, dict):
        raise ValueError(f"Expected JSON object: {path.name}")
    return value


def _source(run: Path) -> dict:
    manifest = _json(run / "manifest.json")
    if (manifest.get("schema_version") != 1 or manifest.get("stage") != "tracking"
            or manifest.get("status") != "tracked"):
        raise ValueError("Evaluation requires a completed tracking manifest")
    if manifest.get("frame_index_base") != 0 or manifest.get("coordinate_unit") != "pixel":
        raise ValueError("Tracking input must use frame base 0 and original pixel coordinates")
    validation = _json(run / "validation.json")
    config = _json(run / "resolved-config.json")
    summary = _json(run / "tracking-summary.json")
    video_id = manifest["video_id"]
    if (validation.get("valid") is not True or validation.get("video_id") != video_id
            or config.get("video_id") != video_id or 0 not in validation.get("selected_classes", [])):
        raise ValueError("Validated tracking metadata does not match the selected video/class")
    # Use the saved absolute root, not the snapshot's relative workspace_root.
    root = Path(config["resolved_workspace_root"])
    if not root.is_absolute():
        raise ValueError("Saved resolved_workspace_root must be absolute")
    reference = (root / config["inputs"]["reference_dir"]).resolve()
    video = validation["video"]
    expected = config["expected_metadata"]
    for key in ("width_px", "height_px"):
        if type(video[key]) is not int or video[key] <= 0 or video[key] != expected[key]:
            raise ValueError("Video dimensions do not match the saved configuration")
    n = video["decoded_frame_count"]
    if (type(n) is not int or n <= 0 or n != expected["frame_count"]
            or n != validation["counts"]["frames"]):
        raise ValueError("Video frame count does not match the saved configuration")
    fps = float(video["fps"])
    if not math.isfinite(fps) or fps <= 0 or not math.isclose(fps, expected["fps"], rel_tol=1e-6):
        raise ValueError("Video FPS does not match the saved configuration")
    policy = config.get("evaluation", {})
    if (policy.get("hota_thresholds", "trackeval_default") != "trackeval_default"
            or policy.get("do_preproc", False) is not False):
        raise ValueError("Use official HOTA thresholds and do_preproc=false for VISEM")
    thresholds = {}
    for name in ("clear_iou_threshold", "identity_iou_threshold"):
        value = policy.get(name, .5)
        if type(value) not in (int, float) or not math.isfinite(value) or not 0 < value <= 1:
            raise ValueError(f"Invalid evaluation threshold: {name}")
        thresholds[name] = float(value)
    frames = [[] for _ in range(n)]
    seen, seen_detections, classes = set(), set(), {}
    observations = 0
    with (run / "tracks.csv").open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if not set(DETECTION_FIELDS + ["track_id"]).issubset(reader.fieldnames or []):
            raise ValueError("Tracking CSV is missing required fields")
        for row in reader:
            observations += 1
            frame, identity, cls, detection = (int(row[k]) for k in
                                               ("frame_id", "track_id", "class_id", "detection_id"))
            if (row["video_id"] != video_id or not 0 <= frame < n or identity <= 0
                    or detection < 0 or cls not in (0, 1, 2)):
                raise ValueError("Invalid video/frame/identity/class in tracking CSV")
            if (frame, identity) in seen or (frame, detection) in seen_detections:
                raise ValueError("Duplicate track ID or detection in a frame")
            seen.add((frame, identity))
            seen_detections.add((frame, detection))
            if classes.setdefault(identity, cls) != cls:
                raise ValueError("Track identity changes class")
            x, y, w, h, cx, cy, timestamp = (float(row[k]) for k in (
                "bbox_x_px", "bbox_y_px", "width_px", "height_px", "x_center_px", "y_center_px", "timestamp_s"))
            if (not all(math.isfinite(v) for v in (x, y, w, h, cx, cy, timestamp))
                    or w <= 0 or h <= 0 or x < -1e-6 or y < -1e-6
                    or x + w > video["width_px"] + 1e-6 or y + h > video["height_px"] + 1e-6
                    or not math.isclose(cx, x + w/2, abs_tol=1e-6)
                    or not math.isclose(cy, y + h/2, abs_tol=1e-6)
                    or not math.isclose(timestamp, frame/fps, abs_tol=1e-6)):
                raise ValueError("Invalid tracking box, center or timestamp")
            if cls == 0:
                frames[frame].append(dict(track_id=identity, box=[x, y, w, h]))
    if observations != summary["observations"]:
        raise ValueError("Tracking observation count differs from completed summary")
    return dict(manifest=manifest, validation=validation, config=config, summary=summary,
        video_id=video_id, video=video, n=n, reference_dir=reference, frames=frames,
        thresholds=thresholds, track_ids=sorted({r["track_id"] for rows in frames for r in rows}))


def _mot_files(output: Path, source: dict, reference: dict) -> None:
    seq = source["video_id"]
    gt_dir = output / "mot" / "gt" / seq / "gt"
    tracker_dir = output / "mot" / "trackers" / "baseline" / "data"
    gt_dir.mkdir(parents=True)
    tracker_dir.mkdir(parents=True)
    with (gt_dir / "gt.txt").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        for frame, rows in enumerate(reference["frames"]):
            for row in rows:
                writer.writerow([frame + 1, reference["id_map"][row["gt_id"]], *row["box"], 1, 1, 1])
    with (tracker_dir / f"{seq}.txt").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        for frame, rows in enumerate(source["frames"]):
            for row in sorted(rows, key=lambda r: r["track_id"]):
                writer.writerow([frame + 1, row["track_id"], *row["box"], 1, 1, -1, -1])
    video = source["video"]
    (gt_dir.parent / "seqinfo.ini").write_text(
        f"[Sequence]\nname={seq}\nimDir=img1\nframeRate={video['fps']}\n"
        f"seqLength={source['n']}\nimWidth={video['width_px']}\nimHeight={video['height_px']}\nimExt=.jpg\n",
        encoding="utf-8")
    write_json(output / "gt-id-map.json", reference["id_map"])


def evaluate_run(run_dir: Path, output: Path) -> dict:
    run_dir, output = run_dir.resolve(), output.resolve()
    if output.exists():
        raise ValueError(f"Output directory already exists: {output}")
    started = datetime.now(timezone.utc)
    source = _source(run_dir)
    reference = read_reference(source["reference_dir"], source["video_id"], source["n"],
                               source["video"]["width_px"], source["video"]["height_px"])
    trackeval = load_official()
    output.mkdir(parents=True, exist_ok=False)
    _mot_files(output, source, reference)
    dataset_config = dict(GT_FOLDER=str(output / "mot/gt"), TRACKERS_FOLDER=str(output / "mot/trackers"),
        TRACKERS_TO_EVAL=["baseline"], CLASSES_TO_EVAL=["pedestrian"], BENCHMARK="VISEM",
        SPLIT_TO_EVAL="train", DO_PREPROC=False, SKIP_SPLIT_FOL=True, PRINT_CONFIG=False,
        SEQ_INFO={source["video_id"]: source["n"]})
    try:
        dataset = trackeval.datasets.MotChallenge2DBox(dataset_config)
        raw = dataset.get_raw_seq_data("baseline", source["video_id"])
        data = dataset.get_preprocessed_seq_data(raw, "pedestrian")
        clear = trackeval.metrics.CLEAR(dict(THRESHOLD=source["thresholds"]["clear_iou_threshold"], PRINT_CONFIG=False))
        identity = trackeval.metrics.Identity(dict(THRESHOLD=source["thresholds"]["identity_iou_threshold"], PRINT_CONFIG=False))
        hota = trackeval.metrics.HOTA()
        families = dict(CLEAR=clear.eval_sequence(data), Identity=identity.eval_sequence(data), HOTA=hota.eval_sequence(data))
    except trackeval.utils.TrackEvalException as error:
        raise ValueError(f"TrackEval input error: {error}") from error
    c = families["CLEAR"]
    counts = dict(TP=int(c["CLR_TP"]), FP=int(c["CLR_FP"]), FN=int(c["CLR_FN"]),
                  IDSW=int(c["IDSW"]), Frag=int(c["Frag"]))
    trace = clear_trace(data, reference["ids"], source["track_ids"], clear.threshold)
    if trace["counts"] != counts:
        raise ValueError(f"CLEAR trace failed reconciliation: {trace['counts']} != {counts}")
    metrics = dict(schema_version=1, video_id=source["video_id"], scientific_class_id=0,
        scores=dict(MOTA=float(c["MOTA"]), IDF1=float(families["Identity"]["IDF1"]),
                    HOTA=float(np.mean(families["HOTA"]["HOTA"])),
                    DetA=float(np.mean(families["HOTA"]["DetA"])), AssA=float(np.mean(families["HOTA"]["AssA"]))),
        counts=counts, reference_observations=data["num_gt_dets"], reference_identities=data["num_gt_ids"],
        tracking_observations=data["num_tracker_dets"], tracking_identities=data["num_tracker_ids"],
        thresholds=source["thresholds"], hota_thresholds=hota.array_labels.tolist(),
        official_results=json_value(families))
    _write_csv(output / "events.csv", FIELDS, trace["events"])
    _write_csv(output / "matches.csv", FIELDS, trace["matches"])
    write_json(output / "metrics.json", metrics)
    for name in ("validation.json", "tracking-summary.json", "resolved-config.json"):
        shutil.copyfile(run_dir / name, output / name)
    manifest = dict(schema_version=1, stage="evaluation", status="evaluated", video_id=source["video_id"],
        started_at_utc=started.isoformat(), finished_at_utc=datetime.now(timezone.utc).isoformat(),
        source_tracking_run=str(run_dir), source_files={name: file_info(run_dir / name) for name in (
            "manifest.json", "tracks.csv", "validation.json", "tracking-summary.json", "resolved-config.json")},
        reference_labels_read=True, reference_files=reference["files"], frame_index_base=0,
        coordinate_unit="pixel", scientific_class_id=0, mot_frame_index_base=1,
        mot_technical_class_id=1, mot_class_name="pedestrian", biological_class_renamed=False,
        trackeval=dict(revision=REVISION, version=version("trackeval"), dataset_config=dataset_config,
                       compatibility="module-local historical numpy.float=float and numpy.int=int aliases"),
        evaluation_policy=dict(**source["thresholds"], hota_thresholds="official 0.05 through 0.95 step 0.05",
            do_preproc=False, published_boxes="observed only", trace_matching="pinned official CLEAR",
            empty_frame_policy="CLEAR retains previous-timestep matching state on empty-side frames"),
        trace_reconciled=True, counts=counts,
        environment={"python": platform.python_version(), **{name: version(name) for name in (
            "sperm-tracker", "numpy", "scipy", "trackeval")}},
        outputs=sorted(str(p.relative_to(output)) for p in output.rglob("*") if p.is_file()) + ["manifest.json"])
    # Completion marker is written last; partial directories cannot be consumed as completed runs.
    write_json(output / "manifest.json", manifest)
    return metrics
