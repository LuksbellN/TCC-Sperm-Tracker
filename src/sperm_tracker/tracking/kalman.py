from __future__ import annotations

import numpy as np
from filterpy.kalman import KalmanFilter

from sperm_tracker.schemas import Detection


def measurement(detection: Detection) -> np.ndarray:
    return np.array([
        detection.x_center_px, detection.y_center_px,
        detection.width_px * detection.height_px, detection.width_px / detection.height_px,
    ]).reshape(4, 1)


class BoxMotion:
    """Constant velocity in center/area; aspect ratio is a measured state."""

    def __init__(self, observation: Detection):
        self.filter = KalmanFilter(dim_x=7, dim_z=4)
        self.filter.F = np.eye(7)
        for position, velocity in ((0, 4), (1, 5), (2, 6)):
            self.filter.F[position, velocity] = 1
        self.filter.H = np.eye(4, 7)
        # Numerical initialization follows SORT's documented reference values.
        self.filter.P = np.diag([10., 10., 10., 10., 10000., 10000., 10000.])
        self.filter.R = np.diag([1., 1., 10., 10.])
        self.filter.Q = np.diag([1., 1., 1., 1., 0.01, 0.01, 0.0001])
        self.filter.x[:4] = measurement(observation)

    def predict(self) -> np.ndarray | None:
        if self.filter.x[2, 0] + self.filter.x[6, 0] <= 0:
            self.filter.x[6, 0] = 0
        self.filter.predict()
        center_x, center_y, area, ratio = self.filter.x[:4, 0]
        if not np.isfinite(self.filter.x).all() or area <= 0 or ratio <= 0:
            return None
        width = np.sqrt(area * ratio)
        height = area / width
        box = np.array([center_x - width / 2, center_y - height / 2, width, height])
        return box if np.isfinite(box).all() and width > 0 and height > 0 else None

    def correct(self, observation: Detection) -> None:
        self.filter.update(measurement(observation))
