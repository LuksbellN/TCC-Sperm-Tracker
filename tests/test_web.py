from __future__ import annotations

import csv
import json
import mimetypes
import hashlib
from shutil import copytree

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient

from test_evaluation import make_run
from sperm_tracker.web.hosted import app_from_env


def test_hosted_api_uses_only_the_configured_origins_and_defaults_to_read_only(tmp_path, monkeypatch):
    origin = 'https://tracker.example'
    monkeypatch.setenv('SPERM_TRACKER_FRONTEND_ORIGINS', origin)
    monkeypatch.setenv('SPERM_TRACKER_RUNS_DIR', str(tmp_path))
    monkeypatch.delenv('SPERM_TRACKER_ALLOW_WRITES', raising=False)
    with TestClient(app_from_env()) as client:
        assert client.get('/api/health').json() == {'status': 'ok'}
        response = client.get('/api/runs', headers={'Origin': origin})
        assert response.headers['access-control-allow-origin'] == origin
        assert response.json()['runs'] == []
        assert 'access-control-allow-origin' not in client.get(
            '/api/runs', headers={'Origin': 'https://other.example'}).headers
        assert client.get('/api/capabilities').json() == {'writes': False}
        assert client.post('/api/imports', headers={'Origin': origin}).status_code == 403
        assert client.post('/api/simulations', json={'video_id': '13', 'max_age': 1, 'iou_threshold': .3},
                           headers={'Origin': origin}).status_code == 403

    monkeypatch.setenv('SPERM_TRACKER_ALLOW_WRITES', '1')
    with TestClient(app_from_env()) as client:
        headers = {'Origin': origin, 'Sec-Fetch-Site': 'cross-site'}
        assert client.get('/api/capabilities').json() == {'writes': True}
        assert client.post('/api/imports', headers=headers).status_code == 415
        assert client.post('/api/imports', headers=headers | {'Origin': 'https://other.example'}).status_code == 403


@pytest.fixture
def web_run(tmp_path):
    gt = [[("A", 0, 20, 20)]] * 4
    predicted = [[(7, 0, 20, 20)], [(7, 0, 21, 20)], [], [(7, 0, 23, 20)]]
    run, _ = make_run(tmp_path, gt, predicted)
    video = tmp_path / "original.mp4"
    writer = cv2.VideoWriter(str(video), cv2.VideoWriter_fourcc(*"mp4v"), 10, (100, 50))
    assert writer.isOpened()
    for brightness in (20, 60, 100, 140):
        writer.write(np.full((50, 100, 3), brightness, dtype=np.uint8))
    writer.release()
    config_path = run / "resolved-config.json"
    config = json.loads(config_path.read_text())
    config["inputs"]["video"] = "original.mp4"
    config_path.write_text(json.dumps(config))
    manifest_path = run / "manifest.json"
    manifest = json.loads(manifest_path.read_text())
    manifest["input_files"] = {"video": {"path": str(video), "size_bytes": video.stat().st_size,
                                         "sha256": hashlib.sha256(video.read_bytes()).hexdigest()}}
    manifest_path.write_text(json.dumps(manifest))
    return tmp_path, run, video


def client_for(root):
    from sperm_tracker.web.app import create_app
    return TestClient(create_app(root))


def test_frontend_modules_have_browser_compatible_mime_types(tmp_path, monkeypatch):
    from sperm_tracker.web.app import create_app
    frontend = tmp_path / "frontend"
    assets = frontend / "assets"
    assets.mkdir(parents=True)
    (frontend / "index.html").write_text('<script type="module" src="/assets/app.js"></script>')
    (assets / "app.js").write_text('document.body.textContent = "Sperm-Tracker"')
    (assets / "app.css").write_text('body { color: black; }')
    original = mimetypes.guess_type
    # Windows registry entries can misidentify JS/CSS as plain text.
    monkeypatch.setattr(mimetypes, "guess_type", lambda path, strict=True:
                        ("text/plain", None) if str(path).endswith((".js", ".css"))
                        else original(path, strict))
    with TestClient(create_app(tmp_path / "runs", frontend)) as client:
        assert client.get("/").status_code == 200
        script = client.get("/assets/app.js")
        assert script.status_code == 200
        assert script.headers["content-type"].startswith("application/javascript")
        assert client.get("/assets/app.css").headers["content-type"].startswith("text/css")
        cached = client.get("/assets/app.js", headers={"If-None-Match": script.headers["etag"]})
        # Return the full corrected module, even if a browser cached an old MIME type.
        assert cached.status_code == 200
        assert cached.headers["content-type"].startswith("application/javascript")


def test_catalogue_includes_only_complete_runs_and_is_read_only(web_run):
    root, run, _ = web_run
    partial = root / "partial"
    partial.mkdir()
    (partial / "manifest.json").write_text('{"status":"started"}')
    before = {p.name: p.read_bytes() for p in run.iterdir()}
    with client_for(root) as client:
        rows = client.get("/api/runs").json()["runs"]
        assert [r["id"] for r in rows] == ["tracking"]
        assert rows[0]["video_id"] == "13"
        assert rows[0]["video_available"] is True
        details = client.get("/api/runs/tracking").json()
        assert details["observations"] == 3 and details["frame_count"] == 4
        assert details["metrics"] is None
        assert details["tracks"][0]["track_id"] == 7
        assert details["video_available"] is True
    assert {p.name: p.read_bytes() for p in run.iterdir()} == before


def test_detector_comparison_holds_tracking_and_reference_fixed(web_run):
    from sperm_tracker.evaluation.runner import evaluate_run

    root, run, _ = web_run
    for name, detector, age, digest in (
        ("baseline", "yolo", 3, "a" * 64),
        ("alternate", "faster_rcnn", 3, "b" * 64),
        ("other-memory", "faster_rcnn", 30, "b" * 64),
    ):
        source = root / name
        copytree(run, source)
        tracks = source / "tracks.csv"
        tracks.write_text(tracks.read_text(encoding="utf-8").replace("fixture", f"leandro:{detector}"), encoding="utf-8")
        path = source / "manifest.json"
        manifest = json.loads(path.read_text())
        manifest["tracker"] = dict(name="sort_style", iou_threshold=.3, max_age=age, min_hits=1)
        manifest["tracking_policy"] = {"assignment": "maximum_total_iou_then_threshold_rejection_by_class"}
        manifest["input_files"].update(detections_csv={"sha256": digest}, frames_csv={"sha256": digest})
        path.write_text(json.dumps(manifest))
        evaluate_run(source, root / f"evaluation-{name}")

    with client_for(root) as client:
        results = {row["id"]: row for row in client.get("/api/runs").json()["runs"]}
    baseline, alternate, other_memory = (results[f"evaluation-{name}"] for name in ("baseline", "alternate", "other-memory"))
    assert baseline["detectors"] == ["yolo"]
    assert alternate["detectors"] == ["faster_rcnn"]
    assert baseline["detector_comparison_group"] == alternate["detector_comparison_group"]
    assert alternate["detector_comparison_group"] != other_memory["detector_comparison_group"]
    assert baseline["comparison_group"] != alternate["comparison_group"]
    assert alternate["comparison_group"] == other_memory["comparison_group"]


def test_catalogue_does_not_load_trajectories_and_detects_missing_video(web_run, monkeypatch):
    from sperm_tracker.web.store import RunStore
    root, _, video = web_run
    def unexpected_get(*_):
        pytest.fail("The catalogue must not load a full execution")
    monkeypatch.setattr(RunStore, "get", unexpected_get)
    with client_for(root) as client:
        assert client.get("/api/runs").json()["runs"][0]["video_available"] is True
        video.unlink()
        assert client.get("/api/runs").json()["runs"][0]["video_available"] is False


def test_frame_boxes_and_trails_keep_original_coordinates_and_break_gaps(web_run):
    with client_for(web_run[0]) as client:
        result = client.get("/api/runs/tracking/frames/3").json()
        assert result["frame_id"] == 3 and result["timestamp_s"] == .3
        assert result["observations"][0]["box"] == [18, 15, 10, 10]
        assert result["observations"][0]["center"] == [23, 20]
        assert result["observations"][0]["segments"] == [[[20, 20], [21, 20]], [[23, 20]]]
        empty = client.get("/api/runs/tracking/frames/2").json()
        assert empty["observations"] == []


def test_frame_image_is_the_requested_original_frame(web_run):
    with client_for(web_run[0]) as client:
        response = client.get("/api/runs/tracking/frames/3/image")
        assert response.status_code == 200 and response.headers["content-type"] == "image/jpeg"
        image = cv2.imdecode(np.frombuffer(response.content, dtype=np.uint8), cv2.IMREAD_COLOR)
        assert image.shape[:2] == (50, 100) and image.mean() > 120


def test_playback_uses_saved_observations_and_streams_verified_original(web_run):
    root, run, video = web_run
    before = {p.name: p.read_bytes() for p in run.iterdir()}
    with client_for(root) as client:
        playback = client.get("/api/runs/tracking/playback").json()
        assert playback["fps"] == 10 and playback["frame_count"] == 4
        assert (playback["width"], playback["height"]) == (100, 50)
        assert playback["frames"] == [
            [{"track_id": 7, "box": [15, 15, 10, 10]}],
            [{"track_id": 7, "box": [16, 15, 10, 10]}], [],
            [{"track_id": 7, "box": [18, 15, 10, 10]}],
        ]
        response = client.get("/api/runs/tracking/video", headers={"Range": "bytes=0-31"})
        assert response.status_code == 206
        assert response.headers["content-type"] == "video/mp4"
        assert response.headers["content-range"] == f"bytes 0-31/{video.stat().st_size}"
        assert response.content == video.read_bytes()[:32]
        video.write_bytes(b"changed original")
        assert client.get("/api/runs/tracking/video").status_code == 409
        assert client.get("/api/runs/tracking/playback").status_code == 200
    assert {p.name: p.read_bytes() for p in run.iterdir()} == before


def test_only_playback_payload_is_compressed(web_run, monkeypatch):
    from sperm_tracker.web.store import RunStore

    root, _, video = web_run
    frames = [[{"track_id": 7, "box": [15, 15, 10, 10]}]] * 100
    monkeypatch.setattr(RunStore, "playback", lambda *args: {"frames": frames})
    with client_for(root) as client:
        playback = client.get("/api/runs/tracking/playback", headers={"Accept-Encoding": "gzip"})
        assert playback.headers["Content-Encoding"] == "gzip"
        assert playback.json()["frames"] == frames
        identity = client.get("/api/runs/tracking/playback", headers={"Accept-Encoding": "identity"})
        assert "Content-Encoding" not in identity.headers and identity.json() == playback.json()
        partial = client.get("/api/runs/tracking/video", headers={"Accept-Encoding": "gzip", "Range": "bytes=0-31"})
        assert partial.status_code == 206 and "Content-Encoding" not in partial.headers
        assert partial.content == video.read_bytes()[:32]


def test_full_trail_keeps_the_start_without_inventing_points(web_run):
    root, run, _ = web_run
    from sperm_tracker.web.store import RunStore
    store = RunStore(root)
    value = store.get(run.name)
    # More than 50 actual observations, with a gap before the final one.
    value["source"]["n"] = 61
    value["source"]["frames"] = [[] for _ in range(61)]
    value["source"]["frames"][60] = [{"track_id": 7, "box": [18, 15, 10, 10]}]
    value["points"][7] = [(f, float(f), 20.) for f in range(59)] + [(60, 60., 20.)]
    recent = store.frame(run.name, 60)
    full = store.frame(run.name, 60, "all")
    assert sum(map(len, recent["observations"][0]["segments"])) == 50
    assert full["observations"][0]["segments"][0][0] == [0., 20.]
    assert sum(map(len, full["observations"][0]["segments"])) == 60
    assert full["observations"][0]["segments"][-1] == [[60., 20.]]
    with client_for(root) as client:
        assert client.get("/api/runs/tracking/frames/3?trail_length=all").status_code == 200
        assert client.get("/api/runs/tracking/frames/3?trail_length=invalid").status_code == 422


@pytest.mark.parametrize("frame", [-1, 4, 100])
def test_out_of_range_frame_returns_error(web_run, frame):
    with client_for(web_run[0]) as client:
        assert client.get(f"/api/runs/tracking/frames/{frame}").status_code == 422
        assert client.get(f"/api/runs/tracking/frames/{frame}/image").status_code == 422


def test_evaluation_keeps_negative_metrics_and_events_are_paginated(web_run):
    from sperm_tracker.evaluation.runner import evaluate_run
    root, run, _ = web_run
    output = root / "evaluation"
    evaluate_run(run, output)
    metrics = json.loads((output / "metrics.json").read_text())
    metrics["scores"]["MOTA"] = -.25
    (output / "metrics.json").write_text(json.dumps(metrics))
    with client_for(root) as client:
        details = client.get("/api/runs/evaluation").json()
        assert details["metrics"]["scores"]["MOTA"] == -.25
        result = client.get("/api/runs/evaluation/events?event=FN&limit=1").json()
        assert result["total"] == 1 and result["items"][0]["frame_id"] == 2
        assert client.get("/api/runs/evaluation/events?offset=1").json()["items"] == []
        assert client.get("/api/runs/evaluation/events?event=FAKE").status_code == 422
        assert client.get("/api/runs/evaluation/downloads/metrics.json").status_code == 200
        assert client.get("/api/runs/evaluation/downloads/resolved-config.json").status_code == 404


def test_catalogue_groups_equal_results_and_keeps_different_evaluations(web_run):
    from sperm_tracker.evaluation.runner import evaluate_run
    root, run, _ = web_run
    evaluate_run(run, root / "evaluation-a")
    evaluate_run(run, root / "evaluation-b")
    with client_for(root) as client:
        data = client.get("/api/runs").json()
        assert [row["id"] for row in data["runs"]] == ["evaluation-b"]
        assert data["aliases"] == {"tracking": "evaluation-b", "evaluation-a": "evaluation-b"}
        assert client.get("/api/runs/evaluation-b/downloads/tracks.csv").content == (run / "tracks.csv").read_bytes()
        metrics_file = root / "evaluation-a" / "metrics.json"
        metrics = json.loads(metrics_file.read_text(encoding="utf-8"))
        metrics["scores"]["MOTA"] = -.25
        metrics_file.write_text(json.dumps(metrics), encoding="utf-8")
        data = client.get("/api/runs").json()
        assert [row["id"] for row in data["runs"]] == ["evaluation-b", "evaluation-a"]


@pytest.mark.parametrize("missing", ["tracks.csv", "tracking-summary.json", "manifest.json"])
def test_damaged_completed_run_is_rejected(web_run, missing):
    root, run, _ = web_run
    (run / missing).unlink()
    with client_for(root) as client:
        assert client.get("/api/runs").json()["runs"] == []
        assert client.get("/api/runs/tracking").status_code in (404, 409)


def test_missing_original_does_not_fabricate_image(web_run):
    root, _, video = web_run
    video.unlink()
    with client_for(root) as client:
        assert client.get("/api/runs/tracking").json()["video_available"] is False
        assert client.get("/api/runs/tracking/frames/0/image").status_code == 404


def test_arbitrary_file_routes_are_not_available(web_run):
    with client_for(web_run[0]) as client:
        assert client.get("/api/runs/not-a-run").status_code == 404
        assert client.get("/api/runs/tracking/downloads/tracks.csv").status_code == 200
        assert client.get("/api/runs/%2E%2E%5Coutside").status_code == 404
        assert client.post("/api/runs/tracking").status_code == 405


def test_replaced_original_is_rejected_even_with_same_size_and_dimensions(web_run):
    root, run, video = web_run
    # Equal-sized valid MP4s prove that checking dimensions/size alone is insufficient.
    original = video.read_bytes()
    assert len(original) < 8192
    video.write_bytes(original.ljust(8192, b"\0"))
    manifest_path = run / "manifest.json"
    manifest = json.loads(manifest_path.read_text())
    manifest["input_files"]["video"].update(size_bytes=8192,
        sha256=hashlib.sha256(video.read_bytes()).hexdigest())
    manifest_path.write_text(json.dumps(manifest))
    replacement = root / "replacement.mp4"
    writer = cv2.VideoWriter(str(replacement), cv2.VideoWriter_fourcc(*"mp4v"), 10, (100, 50))
    assert writer.isOpened()
    for brightness in (210, 220, 230, 240):
        writer.write(np.full((50, 100, 3), brightness, dtype=np.uint8))
    writer.release()
    assert replacement.stat().st_size < 8192
    replacement.write_bytes(replacement.read_bytes().ljust(8192, b"\0"))
    with client_for(root) as client:
        assert client.get("/api/runs/tracking/frames/0/image").status_code == 200
        replacement.replace(video)
        details = client.get("/api/runs/tracking").json()
        assert details["video_available"] is False
        assert "alterado" in details["video_error"]
        assert client.get("/api/runs/tracking/frames/0/image").status_code == 409
        assert client.get("/api/runs/tracking/frames/0").status_code == 200
        assert client.get("/api/runs/tracking/downloads/tracks.csv").status_code == 200


@pytest.mark.parametrize("provenance", [[], {}, None])
def test_malformed_evaluation_does_not_hide_valid_neighbor(web_run, provenance):
    from sperm_tracker.evaluation.runner import evaluate_run
    root, run, _ = web_run
    evaluation = root / "damaged-evaluation"
    evaluate_run(run, evaluation)
    manifest_path = evaluation / "manifest.json"
    manifest = json.loads(manifest_path.read_text())
    manifest["source_files"] = provenance
    manifest_path.write_text(json.dumps(manifest))
    with client_for(root) as client:
        response = client.get("/api/runs")
        assert response.status_code == 200
        assert [run["id"] for run in response.json()["runs"]] == ["tracking"]
        assert response.json()["ignored_runs"] == 1
        assert client.get("/api/runs/damaged-evaluation").status_code == 409


@pytest.fixture
def error_run(tmp_path):
    from sperm_tracker.evaluation.runner import evaluate_run
    gt = [[("A", 0, 20, 20), ("B", 0, 70, 20)]] * 4
    predictions = [
        [(7, 0, 20, 20), (20, 0, 70, 20)],
        [(9, 0, 20, 20), (20, 0, 70, 20), (30, 0, 90, 40)],
        [(20, 0, 70, 20)],
        [(9, 0, 20, 20), (20, 0, 70, 20)],
    ]
    run, _ = make_run(tmp_path, gt, predictions)
    # No original is needed to inspect saved coordinates and counts.
    config_path = run / "resolved-config.json"
    config = json.loads(config_path.read_text())
    config["inputs"]["video"] = "missing.mp4"
    config_path.write_text(json.dumps(config))
    evaluate_run(run, tmp_path / "evaluation")
    return tmp_path


def test_timeline_localizes_all_error_types_without_counting_switches_as_boxes(error_run):
    with client_for(error_run) as client:
        result = client.get("/api/runs/evaluation").json()
        assert result["input_detections"] == 8
        assert result["metrics"]["reference_observations"] == 8
        assert result["observations"] == 8
        assert result["metrics"]["counts"] == dict(TP=7, FP=1, FN=1, IDSW=1, Frag=1)
        assert result["timeline"] == [
            dict(frame_id=0, FP=0, FN=0, IDSW=0, Frag=0),
            dict(frame_id=1, FP=1, FN=0, IDSW=1, Frag=0),
            dict(frame_id=2, FP=0, FN=1, IDSW=0, Frag=0),
            dict(frame_id=3, FP=0, FN=0, IDSW=0, Frag=1),
        ]
        assert client.get("/api/runs/evaluation/frames/1").json()["event_counts"] == dict(FP=1, FN=0, IDSW=1, Frag=0)
        tracking = client.get("/api/runs/tracking").json()
        assert tracking["timeline"] is None
        assert client.get("/api/runs/tracking/frames/1").json()["event_counts"] is None


def test_event_coordinates_explain_missing_spurious_and_switched_observations(error_run):
    files = [p for p in error_run.rglob("*") if p.is_file()]
    before = {str(p): p.read_bytes() for p in files}
    with client_for(error_run) as client:
        fn, = client.get("/api/runs/evaluation/events?event=FN").json()["items"]
        assert fn["gt_box"] == pytest.approx([15, 15, 10, 10]) and fn["track_box"] is None
        fp, = client.get("/api/runs/evaluation/events?event=FP").json()["items"]
        assert fp["gt_box"] is None and fp["track_box"] == [85, 35, 10, 10]
        switch, = client.get("/api/runs/evaluation/events?event=IDSW").json()["items"]
        assert switch["previous_track_id"] == 7 and switch["track_id"] == 9
        assert switch["gt_box"] == pytest.approx([15, 15, 10, 10])
        assert switch["track_box"] == [15, 15, 10, 10]
    assert {str(p): p.read_bytes() for p in files} == before


@pytest.mark.parametrize("invalid", ["nan", "-1", "999"])
def test_invalid_event_geometry_is_rejected_and_valid_tracking_remains(error_run, invalid):
    event_path = error_run / "evaluation" / "events.csv"
    with event_path.open(newline="") as handle:
        reader = csv.DictReader(handle)
        fields, rows = reader.fieldnames, list(reader)
    next(row for row in rows if row["event"] == "FN")["gt_width_px"] = invalid
    with event_path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    with client_for(error_run) as client:
        assert client.get("/api/runs/evaluation").status_code == 409
        assert [r["id"] for r in client.get("/api/runs").json()["runs"]] == ["tracking"]


def test_event_inspector_can_filter_the_current_frame(error_run):
    with client_for(error_run) as client:
        rows = client.get("/api/runs/evaluation/events?frame_id=1").json()
        assert rows["total"] == 2 and {r["event"] for r in rows["items"]} == {"FP", "IDSW"}
        assert {r["frame_id"] for r in rows["items"]} == {1}
        assert client.get("/api/runs/evaluation/events?frame_id=1&event=FN").json()["items"] == []
        assert client.get("/api/runs/evaluation/events?frame_id=4").status_code == 422
