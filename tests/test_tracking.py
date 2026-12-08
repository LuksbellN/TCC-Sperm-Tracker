from __future__ import annotations

import numpy as np
import pytest

from sperm_tracker.schemas import Detection, FrameBatch, ReaderResult, ValidationReport


def detection(frame, index=0, *, x=0, width=20, cls=0, video="13"):
    return Detection(video, frame, index, cls, x, 0, width, 10, frame / 10, "test")


def batch(frame, *detections, video="13"):
    return FrameBatch(video, frame, frame / 10, len(detections), tuple(detections))


def tracker(**options):
    from sperm_tracker.tracking.sort_style import SortTracker, TrackerParameters
    return SortTracker(TrackerParameters(**options), video_id="13")


def test_iou_uses_intersection_over_union_and_touching_boxes_have_zero_overlap():
    from sperm_tracker.tracking.geometry import iou_matrix
    actual = iou_matrix(np.array([[0, 0, 10, 10]]), np.array([
        [0, 0, 10, 10], [5, 0, 10, 10], [10, 0, 10, 10],
    ]))
    assert actual.tolist()[0] == pytest.approx([1, 1 / 3, 0])
    assert iou_matrix(np.empty((0, 4)), np.array([[0, 0, 10, 10], [20, 0, 10, 10]])).shape == (0, 2)


def test_assignment_is_global_one_to_one_instead_of_greedy():
    from sperm_tracker.tracking.geometry import associate
    matched, unused_tracks, unused_detections = associate(
        np.array([[0, 0, 10, 10], [4, 0, 10, 10]]),
        np.array([[2, 0, 10, 10], [0, 0, 10, 10]]), threshold=0.5,
    )
    assert [(t, d) for t, d, _ in matched] == [(0, 1), (1, 0)]
    assert unused_tracks == unused_detections == []


def test_matches_below_threshold_are_rejected():
    from sperm_tracker.tracking.geometry import associate
    matched, tracks, detections = associate(
        np.array([[0, 0, 10, 10]]), np.array([[8, 0, 10, 10]]), threshold=0.3,
    )
    assert matched == []
    assert tracks == detections == [0]


def test_kalman_prediction_keeps_identity_when_last_observed_box_is_too_far():
    subject = tracker(iou_threshold=0.5)
    first = subject.update(batch(0, detection(0, x=0)))
    second = subject.update(batch(1, detection(1, x=6)))
    third = subject.update(batch(2, detection(2, x=15)))
    assert [first[0].track_id, second[0].track_id, third[0].track_id] == [1, 1, 1]
    # Export the measured box, not the internally smoothed/predicted box.
    assert third[0].to_record()["bbox_x_px"] == 15


def test_predictions_advance_through_empty_frames_without_publishing_fake_observations():
    subject = tracker(iou_threshold=0.5)
    subject.update(batch(0, detection(0, x=0, width=12)))
    subject.update(batch(1, detection(1, x=4, width=12)))
    assert subject.update(batch(2)) == ()
    returned = subject.update(batch(3, detection(3, x=12, width=12)))
    assert returned[0].track_id == 1
    assert [e["event"] for e in subject.events] == ["created", "gap_started", "resumed"]


def test_three_missing_frames_are_tolerated_when_observation_returns():
    subject = tracker(max_age=3)
    subject.update(batch(0, detection(0)))
    for frame in (1, 2, 3):
        assert subject.update(batch(frame)) == ()
    assert subject.update(batch(4, detection(4)))[0].track_id == 1
    assert subject.events[-1]["missing_frames"] == 3


def test_fourth_missing_frame_terminates_track_and_later_observation_gets_new_id():
    subject = tracker(max_age=3)
    subject.update(batch(0, detection(0)))
    for frame in (1, 2, 3, 4):
        subject.update(batch(frame))
    assert subject.events[-1]["event"] == "terminated"
    assert subject.events[-1]["reason"] == "max_age"
    assert subject.events[-1]["frame_id"] == 4
    assert subject.update(batch(5, detection(5)))[0].track_id == 2


def test_two_detections_cannot_receive_the_same_track_id_in_one_frame():
    subject = tracker()
    subject.update(batch(0, detection(0)))
    observed = subject.update(batch(1, detection(1, index=0, x=1), detection(1, index=1, x=2)))
    assert [o.track_id for o in observed] == [1, 2]
    assert [o.detection.detection_id for o in observed] == [0, 1]


def test_overlapping_objects_of_different_classes_never_exchange_ids():
    subject = tracker()
    first = subject.update(batch(0, detection(0, index=0, cls=0), detection(0, index=1, cls=1)))
    second = subject.update(batch(1, detection(1, index=0, cls=1), detection(1, index=1, cls=0)))
    assert {o.detection.class_id: o.track_id for o in first} == {0: 1, 1: 2}
    assert {o.detection.class_id: o.track_id for o in second} == {0: 1, 1: 2}


def test_reset_starts_new_video_with_id_one_and_no_previous_events():
    subject = tracker()
    subject.update(batch(0, detection(0), detection(0, index=1, x=50)))
    subject.reset(video_id="29")
    observed = subject.update(batch(0, detection(0, video="29"), video="29"))
    assert observed[0].track_id == 1
    assert len(subject.events) == 1
    assert subject.events[0]["video_id"] == "29"


def test_rejects_skipped_frame_before_mutating_tracker_state():
    subject = tracker()
    subject.update(batch(0, detection(0)))
    with pytest.raises(ValueError, match="sequential"):
        subject.update(batch(2, detection(2)))
    assert subject.update(batch(1, detection(1)))[0].track_id == 1


def test_rejects_duplicate_detection_indices_at_tracker_boundary():
    subject = tracker()
    with pytest.raises(ValueError, match="duplicate"):
        subject.update(batch(0, detection(0), detection(0, x=1)))


def test_min_hits_confirmation_does_not_export_unconfirmed_observations():
    subject = tracker(min_hits=2)
    assert subject.update(batch(0, detection(0))) == ()
    assert subject.update(batch(1, detection(1)))[0].track_id == 1
    subject.update(batch(2))
    assert subject.update(batch(3, detection(3)))[0].track_id == 1


@pytest.mark.parametrize("options", [
    {"iou_threshold": 0}, {"iou_threshold": float("nan")}, {"iou_threshold": True},
    {"max_age": -1}, {"max_age": True}, {"min_hits": 0},
])
def test_invalid_tracking_parameters_are_rejected(options):
    from sperm_tracker.tracking.sort_style import TrackerParameters
    with pytest.raises(ValueError):
        TrackerParameters(**options)


def test_invalid_reader_result_cannot_feed_the_tracker():
    from sperm_tracker.tracking.sort_style import TrackerParameters, track_sequence
    report = ValidationReport("13", (0,))
    report.add("missing_frame", "Invalid sequence")
    with pytest.raises(ValueError, match="valid"):
        track_sequence(ReaderResult((), report), TrackerParameters())
