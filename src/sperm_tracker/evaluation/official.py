from __future__ import annotations

import importlib
import io
import json
import sys
from contextlib import redirect_stdout
from importlib.metadata import distribution

import numpy as np

REVISION = "12c8791b303e0a0b50f753af204249e622d0281a"


class _LegacyNumpy:
    """Historical dtype aliases scoped to selected TrackEval modules, never global NumPy."""
    def __getattr__(self, name):
        if name == "float":
            return float
        if name == "int":
            return int
        return getattr(np, name)


def load_official():
    # Upstream probes optional datasets on first import and prints their failures.
    # BURST is not used here; keep unrelated diagnostics on stderr, away from CLI JSON.
    diagnostics = io.StringIO()
    with redirect_stdout(diagnostics):
        import trackeval
    for line in diagnostics.getvalue().splitlines():
        if not line.startswith("Error importing BURST due to missing underlying dependency:"):
            print(line, file=sys.stderr)

    installed = distribution("trackeval")
    direct_url = json.loads(installed.read_text("direct_url.json") or "{}")
    if direct_url.get("vcs_info", {}).get("commit_id") != REVISION:
        raise ValueError("TrackEval must be installed from the revision pinned in uv.lock")
    proxy = _LegacyNumpy()
    for name in ("trackeval.metrics.hota", "trackeval.metrics.identity",
                 "trackeval.datasets.mot_challenge_2d_box"):
        importlib.import_module(name).np = proxy
    return trackeval


def json_value(value):
    if isinstance(value, np.ndarray):
        return value.tolist()
    if isinstance(value, np.generic):
        return value.item()
    if isinstance(value, dict):
        return {k: json_value(v) for k, v in value.items()}
    return value
