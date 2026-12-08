from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from time import perf_counter

import numpy as np

from sperm_tracker.schemas import Detection, FrameBatch, ReaderResult, TrackObservation, TrackingResult
from sperm_tracker.tracking.geometry import associate
from sperm_tracker.tracking.kalman import BoxMotion
from sperm_tracker.tracking.parameters import TrackerParameters


@dataclass(slots=True)
class _Trajectory:
    track_id: int
    class_id: int
    motion: BoxMotion
    last_observed_frame: int
    hit_streak: int
    confirmed: bool
    missing_frames: int = 0


class SortTracker:
    def __init__(self, parameters: TrackerParameters, *, video_id: str):
        self.parameters = parameters
        self.reset(video_id=video_id)

    def reset(self, *, video_id: str) -> None:
        self.video_id = video_id
        self._active: dict[int, _Trajectory] = {}
        self._next_id = 1
        self._next_frame = 0
        self._finished = False
        self.events: list[dict] = []
        self.association_matches = 0

    @property
    def tracks_created(self) -> int:
        return self._next_id - 1

    def _event(self, state: _Trajectory, frame_id: int, event: str,
               reason: str = "", *, missing_frames: int | None = None) -> None:
        self.events.append({
            "video_id": self.video_id, "frame_id": frame_id, "track_id": state.track_id,
            "class_id": state.class_id, "event": event,
            "missing_frames": state.missing_frames if missing_frames is None else missing_frames,
            "reason": reason,
        })

    def _validate_batch(self, frame: FrameBatch) -> None:
        if self._finished:
            raise ValueError("Sequence is finished; reset before updating")
        if frame.video_id != self.video_id:
            raise ValueError("Video differs from tracker; reset between videos")
        if frame.frame_id != self._next_frame:
            raise ValueError("Frames must be sequential, starting at zero")
        seen = set()
        for detection in frame.detections:
            if detection.detection_id in seen:
                raise ValueError("duplicate detection_id within frame")
            seen.add(detection.detection_id)
            if detection.video_id != frame.video_id or detection.frame_id != frame.frame_id:
                raise ValueError("Detection differs from its frame")
            values = [detection.bbox_x_px, detection.bbox_y_px, detection.width_px,
                      detection.height_px, detection.timestamp_s]
            if (not np.isfinite(values).all() or min(detection.width_px, detection.height_px) <= 0
                    or detection.class_id not in (0, 1, 2)):
                raise ValueError("Invalid detection geometry or class")

    def update(self, frame: FrameBatch) -> tuple[TrackObservation, ...]:
        self._validate_batch(frame)
        predictions = {}
        for track_id, state in list(self._active.items()):
            predicted = state.motion.predict()
            if predicted is None:
                self._event(state, frame.frame_id, "terminated", "invalid_prediction")
                del self._active[track_id]
            else:
                predictions[track_id] = predicted
        detections = sorted(frame.detections, key=lambda d: d.detection_id)
        matched_ids, matched_detections = set(), set()
        published = []
        classes = sorted({d.class_id for d in detections} | {s.class_id for s in self._active.values()})
        for class_id in classes:
            states = [s for s in self._active.values() if s.class_id == class_id]
            indexed = [(i, d) for i, d in enumerate(detections) if d.class_id == class_id]
            boxes = np.array([predictions[s.track_id] for s in states], dtype=float).reshape(-1, 4)
            observed = np.array([[d.bbox_x_px, d.bbox_y_px, d.width_px, d.height_px]
                                 for _, d in indexed], dtype=float).reshape(-1, 4)
            matches, _, _ = associate(boxes, observed, threshold=self.parameters.iou_threshold)
            for state_index, observation_index, _ in matches:
                state = states[state_index]
                index, detection = indexed[observation_index]
                if state.missing_frames:
                    self._event(state, frame.frame_id, "resumed", "iou_match")
                state.hit_streak = state.hit_streak + 1 if state.missing_frames == 0 else 1
                state.motion.correct(detection)
                state.missing_frames = 0
                state.last_observed_frame = frame.frame_id
                state.confirmed |= state.hit_streak >= self.parameters.min_hits
                matched_ids.add(state.track_id)
                matched_detections.add(index)
                self.association_matches += 1
                if state.confirmed:
                    published.append(TrackObservation(detection, state.track_id))
        for track_id, state in list(self._active.items()):
            if track_id in matched_ids:
                continue
            state.missing_frames = frame.frame_id - state.last_observed_frame
            state.hit_streak = 0
            if state.missing_frames == 1:
                self._event(state, frame.frame_id, "gap_started", "unmatched")
            if state.missing_frames > self.parameters.max_age:
                self._event(state, frame.frame_id, "terminated", "max_age")
                del self._active[track_id]
        for index, detection in enumerate(detections):
            if index in matched_detections:
                continue
            state = _Trajectory(self._next_id, detection.class_id, BoxMotion(detection),
                                frame.frame_id, 1, self.parameters.min_hits == 1)
            self._active[state.track_id] = state
            self._next_id += 1
            self._event(state, frame.frame_id, "created", "unmatched_detection")
            if state.confirmed:
                published.append(TrackObservation(detection, state.track_id))
        self._next_frame += 1
        return tuple(sorted(published, key=lambda o: o.detection.detection_id))

    def finish(self) -> None:
        if self._finished:
            return
        for state in self._active.values():
            self._event(state, self._next_frame - 1, "terminated", "end_of_sequence")
        self._active.clear()
        self._finished = True


def track_sequence(result: ReaderResult, parameters: TrackerParameters) -> TrackingResult:
    if not result.report.valid or not result.frames:
        raise ValueError("A valid nonempty ReaderResult is required")
    started = perf_counter()
    tracker = SortTracker(parameters, video_id=result.report.video_id)
    observations, empty_frames = [], 0
    for frame in result.frames:
        published = tracker.update(frame)
        observations.extend(published)
        empty_frames += not published
    tracker.finish()
    groups = defaultdict(list)
    for observation in observations:
        groups[observation.track_id].append(observation.detection)
    summaries = []
    for track_id, values in sorted(groups.items()):
        first, last = values[0], values[-1]
        summaries.append({
            "track_id": track_id, "class_id": first.class_id,
            "first_observed_frame": first.frame_id, "last_observed_frame": last.frame_id,
            "observation_count": len(values), "observed_span_s": last.timestamp_s - first.timestamp_s,
            "missing_frames_within_span": last.frame_id - first.frame_id + 1 - len(values),
        })
    summary = {
        "schema_version": 1, "video_id": result.report.video_id,
        "frames_processed": len(result.frames), "observations": len(observations),
        "tracks_created": tracker.tracks_created, "tracks_published": len(groups),
        "association_matches": tracker.association_matches,
        "frames_without_observations": empty_frames, "lifecycle_events": len(tracker.events),
        "tracking_elapsed_s": perf_counter() - started, "trajectories": summaries,
    }
    return TrackingResult(tuple(observations), tuple(tracker.events), summary)
