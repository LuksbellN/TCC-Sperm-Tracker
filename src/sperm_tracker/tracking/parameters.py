from __future__ import annotations

import math
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class TrackerParameters:
    iou_threshold: float = 0.3
    max_age: int = 3
    min_hits: int = 1

    def __post_init__(self):
        if (type(self.iou_threshold) not in (int, float)
                or not math.isfinite(self.iou_threshold) or not 0 < self.iou_threshold <= 1):
            raise ValueError("tracker.iou_threshold must be finite in (0, 1]")
        if type(self.max_age) is not int or self.max_age < 0:
            raise ValueError("tracker.max_age must be a nonnegative integer")
        if type(self.min_hits) is not int or self.min_hits < 1:
            raise ValueError("tracker.min_hits must be a positive integer")

    @classmethod
    def from_mapping(cls, value: dict):
        if not isinstance(value, dict) or value.get("name") != "sort_style":
            raise ValueError("tracker.name must be sort_style")
        for name in ("iou_threshold", "max_age", "min_hits"):
            if name not in value:
                raise ValueError(f"tracker.{name} is required")
        return cls(value["iou_threshold"], value["max_age"], value["min_hits"])
