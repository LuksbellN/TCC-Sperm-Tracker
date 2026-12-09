from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

from sperm_tracker.config import load_config
from sperm_tracker.pipeline import execute_tracking
from sperm_tracker.tracking.parameters import TrackerParameters


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate detections and generate observed trajectories.")
    commands = parser.add_subparsers(dest="command", required=True)
    project_root = Path(__file__).resolve().parents[2]
    serve = commands.add_parser("serve", help="Open the local web interface for saved experiments")
    serve.add_argument("--runs-dir", type=Path, default=project_root / "artifacts/runs")
    serve.add_argument("--port", type=int, default=8765)
    serve.add_argument("--no-browser", action="store_true", help="Start the service without opening another browser window")
    import_command = commands.add_parser("import", help="Load a portable result ZIP into a results directory")
    import_command.add_argument("--bundle", type=Path, required=True)
    import_command.add_argument("--runs-dir", type=Path, required=True)
    publish = commands.add_parser("export-public", help="Prepare a static, read-only Vercel deployment")
    publish.add_argument("--runs-dir", type=Path, default=project_root / "artifacts/runs")
    publish.add_argument("--visem-root", type=Path, required=True, help="Directory with public VISEM originals, by video ID")
    publish.add_argument("--frontend", type=Path, required=True, help="Compiled Vercel frontend directory")
    publish.add_argument("--output-dir", type=Path, required=True, help="New .vercel/output directory")
    evaluation = commands.add_parser("evaluate", help="Evaluate saved trajectories against VISEM class-0 reference")
    evaluation.add_argument("--run-dir", type=Path, required=True)
    evaluation.add_argument("--output-dir", type=Path, help="New evaluation directory; existing paths are never overwritten")
    for command, help_text in (
        ("validate", "Normalize detector CSVs and verify the original video"),
        ("track", "Validate inputs and generate persistent IDs with the SORT-style baseline"),
    ):
        subcommand = commands.add_parser(command, help=help_text)
        subcommand.add_argument("--config", type=Path, required=True)
        subcommand.add_argument("--output-dir", type=Path, help="New run directory; existing paths are never overwritten")
    args = parser.parse_args(argv)
    if args.command == "export-public":
        from sperm_tracker.web.publication import build_publication
        from sperm_tracker.web.store import RunStore

        try:
            result = build_publication(RunStore(args.runs_dir), args.visem_root, args.frontend, args.output_dir)
        except (OSError, ValueError, KeyError, TypeError) as error:
            print(f"Publication error: {error}", file=sys.stderr)
            return 2
        print(json.dumps(result))
        return 0
    if args.command == "import":
        from sperm_tracker.web.packages import MAX_COMPRESSED, import_bundle
        from sperm_tracker.web.store import RunStore

        try:
            with args.bundle.open("rb") as bundle:
                data = bundle.read(MAX_COMPRESSED + 1)
            if len(data) > MAX_COMPRESSED:
                raise ValueError("O pacote excede o limite de 128 MiB")
            result = import_bundle(RunStore(args.runs_dir), data)
        except (OSError, ValueError) as error:
            print(f"Import error: {error}", file=sys.stderr)
            return 2
        print(json.dumps(result))
        return 0
    if args.command == "serve":
        from sperm_tracker.web.app import create_app
        if not 1 <= args.port <= 65535:
            print("Web error: port must be between 1 and 65535", file=sys.stderr)
            return 2
        try:
            app = create_app(args.runs_dir, project_root / "frontend/dist")
        except (OSError, ValueError) as error:
            print(f"Web error: {error}", file=sys.stderr)
            return 2
        import uvicorn
        if not args.no_browser:
            import webbrowser
            from threading import Timer
            opener = Timer(1.5, lambda: webbrowser.open(f"http://127.0.0.1:{args.port}"))
            opener.daemon = True
            opener.start()
        uvicorn.run(app, host="127.0.0.1", port=args.port, log_level="warning")
        return 0
    if args.command == "evaluate":
        from sperm_tracker.evaluation.runner import evaluate_run
        output = args.output_dir.resolve() if args.output_dir else args.run_dir.resolve().parent / (
            datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ") + "_eval_" + args.run_dir.name)
        try:
            metrics = evaluate_run(args.run_dir, output)
        except (OSError, ValueError, KeyError, TypeError) as error:
            print(f"Evaluation error: {error}; partial files may exist in {output}", file=sys.stderr)
            return 2
        print(json.dumps({"output_dir": str(output), "scores": metrics["scores"], "counts": metrics["counts"]}))
        return 0
    try:
        config = load_config(args.config)
        parameters = TrackerParameters.from_mapping(config.raw.get("tracker")) if args.command == "track" else None
    except (OSError, ValueError, TypeError) as error:
        print(f"Configuration error: {error}", file=sys.stderr)
        return 2
    started = datetime.now(timezone.utc)
    config_hash = hashlib.sha256(config.path.read_bytes()).hexdigest()[:8]
    video_tag = re.sub(r"[^A-Za-z0-9_-]", "_", config.video_id)[:64]
    stage_tag = "_track" if args.command == "track" else ""
    name = started.strftime("%Y%m%dT%H%M%S%fZ") + f"{stage_tag}_video-{video_tag}_{config_hash}"
    output = args.output_dir.resolve() if args.output_dir else config.output_root / name
    try:
        output.mkdir(parents=True, exist_ok=False)
    except OSError as error:
        print(f"Output directory error: {error}", file=sys.stderr)
        return 2
    try:
        result, tracking = execute_tracking(config, output, started.isoformat(), parameters)
    except (OSError, ValueError) as error:
        print(f"Execution error: {error}; partial files may exist in {output}", file=sys.stderr)
        return 2
    print(json.dumps({
        "valid": result.report.valid, "output_dir": str(output),
        "counts": result.report.counts, "issue_count": result.report.issue_count,
        **({"tracking": {key: value for key, value in tracking.summary.items() if key != "trajectories"}}
           if tracking is not None else {}),
    }, ensure_ascii=True))
    return 0 if result.report.valid else 1
