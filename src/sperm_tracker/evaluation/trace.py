from __future__ import annotations

import numpy as np
from scipy.optimize import linear_sum_assignment

FIELDS = ["video_id", "frame_id", "event", "gt_id", "track_id", "previous_track_id", "iou"] + [
    f"{source}_{field}" for source in ("gt", "track")
    for field in ("bbox_x_px", "bbox_y_px", "width_px", "height_px")]


def clear_trace(data: dict, gt_ids: list[str], track_ids: list[int], threshold: float) -> dict:
    """Localize the pinned CLEAR matching; counts must reconcile with official results.

    Upstream's empty-side frame branches deliberately retain the previous-timestep
    state. This trace mirrors that policy, including its effect on fragmentation.
    """
    previous = np.full(data["num_gt_ids"], np.nan)
    previous_timestep = previous.copy()
    segments = np.zeros(data["num_gt_ids"], dtype=int)
    counts = dict(TP=0, FP=0, FN=0, IDSW=0, Frag=0)
    events, matches = [], []
    eps = np.finfo(float).eps
    for frame, (gt, tracks) in enumerate(zip(data["gt_ids"], data["tracker_ids"])):
        def record(event, g=None, p=None, old=None, iou=None):
            row = dict(video_id=data["seq"], frame_id=frame, event=event,
                gt_id=gt_ids[int(gt[g])] if g is not None else "",
                track_id=track_ids[int(tracks[p])] if p is not None else "",
                previous_track_id=track_ids[int(old)] if old is not None else "",
                iou=float(iou) if iou is not None else "")
            for source, index, boxes in (("gt", g, data["gt_dets"][frame]),
                                          ("track", p, data["tracker_dets"][frame])):
                for i, field in enumerate(("bbox_x_px", "bbox_y_px", "width_px", "height_px")):
                    row[f"{source}_{field}"] = float(boxes[index, i]) if index is not None else ""
            counts[event] += 1
            (matches if event == "TP" else events).append(row)

        if not len(gt):
            for p in range(len(tracks)):
                record("FP", p=p)
            continue
        if not len(tracks):
            for g in range(len(gt)):
                record("FN", g=g)
            continue
        similarity = data["similarity_scores"][frame]
        scores = (tracks[None, :] == previous_timestep[gt[:, None]]) * 1000 + similarity
        scores[similarity < threshold - eps] = 0
        gs, ps = linear_sum_assignment(-scores)
        accepted = scores[gs, ps] > eps
        gs, ps = gs[accepted], ps[accepted]
        for g, p in zip(gs, ps):
            identity, predicted = gt[g], tracks[p]
            record("TP", g, p, iou=similarity[g, p])
            if not np.isnan(previous[identity]) and previous[identity] != predicted:
                record("IDSW", g, p, previous[identity], similarity[g, p])
            if np.isnan(previous_timestep[identity]):
                if segments[identity] > 0:
                    record("Frag", g, p, iou=similarity[g, p])
                segments[identity] += 1
        for g in sorted(set(range(len(gt))) - set(gs)):
            record("FN", g=g)
        for p in sorted(set(range(len(tracks))) - set(ps)):
            record("FP", p=p)
        previous[gt[gs]] = tracks[ps]
        previous_timestep[:] = np.nan
        previous_timestep[gt[gs]] = tracks[ps]
    return dict(counts=counts, events=events, matches=matches)
