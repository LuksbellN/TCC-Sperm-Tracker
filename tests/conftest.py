from __future__ import annotations

import csv
import json
from pathlib import Path

import cv2
import numpy as np
import pytest


def write_csv(path: Path, rows: list[dict], fields: list[str] | None = None) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields or list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


@pytest.fixture
def experiment(tmp_path):
    workspace = tmp_path / "workspace"
    data = workspace / "Data"
    configs = workspace / "Sperm-Tracker" / "configs"
    data.mkdir(parents=True)
    configs.mkdir(parents=True)
    video = data / "13.mp4"
    writer = cv2.VideoWriter(str(video), cv2.VideoWriter_fourcc(*"mp4v"), 10, (32, 24))
    assert writer.isOpened(), "Test video codec unavailable"
    for _ in range(3):
        writer.write(np.zeros((24, 32, 3), dtype=np.uint8))
    writer.release()

    rows = []
    for frame, index, cls, x, y, width, height in [
        (0, 2, 0, 10, 3, 8, 4),
        (0, 0, 0, 1, 2, 6, 8),
        (2, 0, 0, 18, 10, 8, 4),
        (2, 1, 2, 3, 3, 3, 3),
    ]:
        rows.append({
            "video_id": "13", "quadro": frame, "tempo_segundos": frame / 10,
            "algoritmo": "blobs", "indice_deteccao": index, "classe": cls,
            "imagem_largura_px": 32, "imagem_altura_px": 24,
            "caixa_x_px": x, "caixa_y_px": y,
            "caixa_largura_px": width, "caixa_altura_px": height,
            "centroide_x_px": "", "centroide_y_px": "",
        })
    frames = [
        {"video_id": "13", "quadro": frame, "tempo_segundos": frame / 10,
         "imagem_largura_px": 32, "imagem_altura_px": 24,
         "quantidade_deteccoes": count, "quantidade_anotacoes": 999}
        for frame, count in [(0, 2), (1, 0), (2, 2)]
    ]
    config = {
        "workspace_root": "../..", "video_id": "13", "class_ids": [0],
        "inputs": {
            "detections_csv": "Data/deteccoes.csv", "frames_csv": "Data/por_quadro.csv",
            "video": "Data/13.mp4", "reference_dir": "Data/not-required",
        },
        "expected_metadata": {"frame_count": 3, "width_px": 32, "height_px": 24, "fps": 10},
        "output_root": "Sperm-Tracker/artifacts/runs",
    }
    paths = {
        "workspace": workspace, "rows": rows, "frames": frames, "config": config,
        "detections_path": data / "deteccoes.csv", "frames_path": data / "por_quadro.csv",
        "config_path": configs / "test.json", "output": workspace / "Sperm-Tracker/artifacts/test",
    }

    def save():
        write_csv(paths["detections_path"], rows)
        write_csv(paths["frames_path"], frames)
        paths["config_path"].write_text(json.dumps(config), encoding="utf-8")

    paths["save"] = save
    save()
    return paths
