from __future__ import annotations

import os
from pathlib import Path
from urllib.parse import urlsplit

from sperm_tracker.web.app import create_app


def app_from_env():
    """Create an API-only deployment from environment and a mounted data directory."""
    origins = tuple(
        origin.strip().rstrip("/") for origin in
        os.environ.get("SPERM_TRACKER_FRONTEND_ORIGINS", "").split(",") if origin.strip()
    )
    for origin in origins:
        parsed = urlsplit(origin)
        if (parsed.scheme not in ("http", "https") or not parsed.hostname or "*" in origin
                or parsed.path or parsed.query or parsed.fragment or parsed.username is not None):
            raise ValueError("SPERM_TRACKER_FRONTEND_ORIGINS requires exact HTTP(S) origins")

    writes = os.environ.get("SPERM_TRACKER_ALLOW_WRITES", "0")
    if writes not in ("0", "1"):
        raise ValueError("SPERM_TRACKER_ALLOW_WRITES must be 0 or 1")

    return create_app(
        Path(os.environ.get("SPERM_TRACKER_RUNS_DIR", "artifacts/runs")),
        config_dir=Path(os.environ.get("SPERM_TRACKER_CONFIG_DIR", "configs")),
        allowed_origins=origins,
        allow_writes=writes == "1",
    )
