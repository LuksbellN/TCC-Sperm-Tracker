from __future__ import annotations

import gzip
import json

import pytest

from sperm_tracker.evaluation.runner import evaluate_run
from sperm_tracker.web.publication import build_publication
from sperm_tracker.web.store import RunStore

from test_web import web_run


def test_publication_exposes_only_verified_static_results(web_run):
    root, tracking, video = web_run
    evaluate_run(tracking, root / "evaluation")
    frontend = root / "frontend"
    (frontend / "assets").mkdir(parents=True)
    (frontend / "index.html").write_text("<html></html>", encoding="utf-8")
    (frontend / "local.env").write_text("excluded", encoding="utf-8")
    store = RunStore(root)
    output = root / "published"
    media = root / "originals" / "13" / "13.mp4"
    media.parent.mkdir(parents=True)
    media.write_bytes(b"wrong video")
    with pytest.raises(ValueError, match="difere do original"):
        build_publication(store, media.parents[1], frontend, output)
    assert not output.exists()

    media.write_bytes(video.read_bytes())
    report = build_publication(store, media.parents[1], frontend, output)
    assert report["videos"] == report["runs"] == 1
    assert not (output / "functions").exists()
    static = output / "static"
    assert not (static / "local.env").exists()
    assert (static / "published/media/13.mp4").read_bytes() == video.read_bytes()
    exported = static / "published/runs/13-1"
    details = json.loads(gzip.decompress((exported / "detail.json.gz").read_bytes()))
    assert details["downloads"] == []
    assert details["metrics"]["scores"] == store.details("evaluation")["metrics"]["scores"]
    events = json.loads(gzip.decompress((exported / "events.json.gz").read_bytes()))
    assert [row["gt_id"] for row in events] == ["1"]
    for path in static.rglob("*.json.gz"):
        payload = gzip.decompress(path.read_bytes())
        assert str(root).encode() not in payload and root.as_posix().encode() not in payload
    with pytest.raises(ValueError, match="diretório de saída novo"):
        build_publication(store, media.parents[1], frontend, output)
