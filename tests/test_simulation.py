import json

from fastapi.testclient import TestClient

from sperm_tracker.web.app import create_app
from test_tracking_cli import configure


def test_simulation_uses_saved_inputs_and_exposes_generated_result(experiment, monkeypatch):
    from sperm_tracker.web import simulation

    original_reader = simulation.read_detections
    reads = []

    def read_once(cfg):
        reads.append(cfg.video_id)
        return original_reader(cfg)

    monkeypatch.setattr(simulation, "read_detections", read_once)
    configure(experiment)
    path = experiment["config_path"]
    config = experiment["config"]
    registered = path.with_name(f"video{config['video_id']}.json")
    registered.write_text(path.read_text(encoding="utf-8"), encoding="utf-8")
    runs = experiment["output"].parent / "web-results"
    app = create_app(runs, config_dir=path.parent)
    with TestClient(app) as client:
        options = client.get("/api/simulation-inputs").json()["videos"]
        assert options[0]["video_id"] == config["video_id"]
        params = {"video_id": config["video_id"], "max_age": 0, "iou_threshold": 0.4}
        response = client.post("/api/simulations", json=params)
        assert response.status_code == 202
        job = client.get(f"/api/simulations/{config['video_id']}").json()["job"]
        assert job["status"] == "done"
        assert job["evaluation"] == "unavailable"
        run = client.get(f"/api/runs/{job['run_id']}").json()
        assert run["tracker"]["max_age"] == 0
        assert run["tracker"]["iou_threshold"] == 0.4
        assert run["track_count"] == 3
        assert json.loads(registered.read_text(encoding="utf-8")) == config

        repeated = client.post("/api/simulations", json=params).json()["job"]
        assert repeated["status"] == "done" and repeated["reused"] is True
        assert repeated["run_id"] == job["run_id"]
        assert len(reads) == 1

        client.post("/api/simulations", json={**params, "max_age": 1})
        alternate = client.get(f"/api/simulations/{config['video_id']}").json()["job"]
        assert alternate["run_id"] != job["run_id"]
        assert len(reads) == 1

        detections = experiment["detections_path"]
        with detections.open("a", encoding="utf-8") as handle:
            handle.write("\n")
        client.post("/api/simulations", json=params)
        after_edit = client.get(f"/api/simulations/{config['video_id']}").json()["job"]
        assert after_edit["status"] == "done" and not after_edit.get("reused")
        assert after_edit["run_id"] != job["run_id"]
        assert len(reads) == 2

        reference = experiment["workspace"] / config["inputs"]["reference_dir"]
        reference.mkdir()
        for frame in range(3):
            content = "A 0 0.125 0.25 0.1875 0.3333333333333333\n" if frame != 1 else ""
            (reference / f"13_frame_{frame}_with_ftid.txt").write_text(content, encoding="utf-8")
        client.post("/api/simulations", json=params)
        evaluated = client.get(f"/api/simulations/{config['video_id']}").json()["job"]
        assert evaluated["evaluation"] == "complete" and len(reads) == 2
        assert client.post("/api/simulations", json=params).json()["job"]["reused"] is True

        (reference / "13_frame_2_with_ftid.txt").write_text("", encoding="utf-8")
        client.post("/api/simulations", json=params)
        updated = client.get(f"/api/simulations/{config['video_id']}").json()["job"]
        assert updated["evaluation"] == "complete" and len(reads) == 2
        assert updated["run_id"] != evaluated["run_id"]

        assert client.post("/api/simulations", json={**params, "max_age": -1}).status_code == 422
        assert client.post("/api/simulations", json={**params, "video_id": "../../other"}).status_code == 404
