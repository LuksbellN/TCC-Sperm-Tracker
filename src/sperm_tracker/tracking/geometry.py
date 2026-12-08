from __future__ import annotations

import numpy as np
from scipy.optimize import linear_sum_assignment


def _boxes(values) -> np.ndarray:
    values = np.asarray(values, dtype=float)
    if values.ndim != 2 or values.shape[1] != 4:
        raise ValueError("Boxes must have shape (N, 4) in xywh format")
    if not np.isfinite(values).all() or (values[:, 2:] <= 0).any():
        raise ValueError("Boxes must be finite with positive dimensions")
    return values


def iou_matrix(boxes_a, boxes_b) -> np.ndarray:
    a, b = _boxes(boxes_a), _boxes(boxes_b)
    upper_left = np.maximum(a[:, None, :2], b[None, :, :2])
    lower_right = np.minimum(a[:, None, :2] + a[:, None, 2:], b[None, :, :2] + b[None, :, 2:])
    overlap = np.maximum(lower_right - upper_left, 0).prod(axis=2)
    union = a[:, 2:].prod(axis=1)[:, None] + b[:, 2:].prod(axis=1)[None, :] - overlap
    return np.divide(overlap, union, out=np.zeros_like(overlap), where=union > 0)


def associate(predictions, detections, *, threshold: float):
    scores = iou_matrix(predictions, detections)
    rows, columns = linear_sum_assignment(-scores)
    matches = [(int(t), int(d), float(scores[t, d])) for t, d in zip(rows, columns)
               if scores[t, d] >= threshold]
    used_tracks = {t for t, _, _ in matches}
    used_detections = {d for _, d, _ in matches}
    return (matches, [t for t in range(scores.shape[0]) if t not in used_tracks],
            [d for d in range(scores.shape[1]) if d not in used_detections])
