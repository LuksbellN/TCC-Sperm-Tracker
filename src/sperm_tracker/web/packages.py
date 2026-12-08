"""Bounded, allowlisted transport of completed results, without executing pipelines."""
from __future__ import annotations

import hashlib
import csv
import io
import json
import re
import shutil
import stat
import zipfile
from pathlib import Path, PurePosixPath, PureWindowsPath
from uuid import uuid4

from sperm_tracker.web.store import RunStore, read_json

MAX_COMPRESSED = 128 * 1024 * 1024
MAX_EXPANDED = 512 * 1024 * 1024
# Import-only budgets: checked before RunStore/_source allocates saved frame arrays.
MAX_FRAMES = 100_000
MAX_OBSERVATIONS = 500_000
TRACKING = ("manifest.json", "tracks.csv", "validation.json", "tracking-summary.json", "resolved-config.json")
TRACKING_EXTRAS = ("detections.csv", "frames.csv", "track-lifecycle.csv")
EVALUATION = ("manifest.json", "metrics.json", "events.csv", "matches.csv", "validation.json",
              "tracking-summary.json", "resolved-config.json")


def _json(path: Path, value: dict) -> None:
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")


def _fields(value: dict, names: tuple[str, ...]) -> dict:
    return {name: value[name] for name in names if name in value}


def _portable_metadata(value: dict, has_video: bool) -> dict[str, bytes]:
    def encode(record: dict) -> bytes:
        return json.dumps(record, ensure_ascii=False, indent=2).encode("utf-8")

    source = value["source"]
    config = _fields(source["config"], ("video_id", "class_ids", "expected_metadata", "tracker", "evaluation", "visualization"))
    video_name = "video.mp4" if has_video else "video-missing.mp4"
    config.update(workspace_root=".", resolved_workspace_root=".", output_root=".",
                  inputs={"video": video_name, "reference_dir": "reference-unavailable"})
    tracking = _fields(source["manifest"], (
        "schema_version", "stage", "status", "video_id", "started_at_utc", "finished_at_utc",
        "coordinate_unit", "frame_index_base", "position_measure", "reference_labels_read", "environment",
        "counts", "tracker", "tracking_policy", "tracking_counts",
    ))
    tracking["outputs"] = list(TRACKING)
    inputs = source["manifest"].get("input_files", {})
    tracking["input_files"] = {
        name: _fields(inputs[name], ("size_bytes", "sha256"))
        for name in ("video", "detections_csv", "frames_csv") if isinstance(inputs.get(name), dict)
    }
    tracking["input_files"].setdefault("video", {})["path"] = video_name
    overrides = {"tracking/resolved-config.json": encode(config), "tracking/manifest.json": encode(tracking)}
    if value["metrics"] is None:
        return overrides

    original = value["manifest"]
    evaluation = _fields(original, (
        "schema_version", "stage", "status", "video_id", "started_at_utc", "finished_at_utc",
        "reference_labels_read", "frame_index_base", "coordinate_unit", "scientific_class_id", "mot_frame_index_base",
        "mot_technical_class_id", "mot_class_name", "biological_class_renamed", "evaluation_policy",
        "trace_reconciled", "counts", "environment",
    ))
    evaluation["outputs"] = list(EVALUATION)
    evaluation["source_tracking_run"] = "tracking"
    evaluation["source_files"] = {}
    for name in TRACKING:
        archive_name = f"tracking/{name}"
        replacement = overrides.get(archive_name)
        info = original["source_files"][name]
        evaluation["source_files"][name] = dict(path=archive_name,
            size_bytes=len(replacement) if replacement is not None else (value["source_path"] / name).stat().st_size,
            sha256=hashlib.sha256(replacement).hexdigest() if replacement is not None else info["sha256"])
    evaluation["reference_files"] = [dict(_fields(ref, ("size_bytes", "sha256")),
        path=PureWindowsPath(ref["path"]).name) for ref in original.get("reference_files", [])]
    trackeval = original.get("trackeval", {})
    evaluation["trackeval"] = _fields(trackeval, ("revision", "version", "compatibility"))
    evaluation["trackeval"]["dataset_config"] = _fields(trackeval.get("dataset_config", {}), (
        "TRACKERS_TO_EVAL", "CLASSES_TO_EVAL", "BENCHMARK", "SPLIT_TO_EVAL", "DO_PREPROC", "SEQ_INFO",
    ))
    overrides["evaluation/manifest.json"] = encode(evaluation)
    overrides["evaluation/resolved-config.json"] = overrides["tracking/resolved-config.json"]
    return overrides


def export_bundle(store: RunStore, run_id: str) -> bytes:
    value = store.get(run_id)
    selected = "evaluation" if value["metrics"] is not None else "tracking"
    files = [(value["source_path"] / name, f"tracking/{name}") for name in TRACKING]
    if selected == "evaluation":
        files += [(value["path"] / name, f"evaluation/{name}") for name in EVALUATION]
    video, _ = store.resolve_video(value)
    if video is not None:
        files.append((video, "video.mp4"))
    overrides = _portable_metadata(value, video is not None)
    if sum(len(overrides[name]) if name in overrides else path.stat().st_size for path, name in files) > MAX_EXPANDED:
        raise ValueError("O pacote excede o limite de 512 MiB descompactados")
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("package.json", json.dumps(dict(format="sperm-tracker-result", schema_version=1,
                                                       selected_run=selected)))
        for path, name in files:
            if path.is_symlink():
                raise ValueError("Links simbólicos não são permitidos no pacote")
            if name in overrides:
                archive.writestr(name, overrides[name])
            else:
                archive.write(path, name)
            if output.tell() > MAX_COMPRESSED:
                raise ValueError("O pacote excede o limite de 128 MiB compactados")
    if output.tell() > MAX_COMPRESSED:
        raise ValueError("O pacote excede o limite de 128 MiB compactados")
    return output.getvalue()


def _extract(data: bytes, destination: Path) -> set[str]:
    if len(data) > MAX_COMPRESSED:
        raise ValueError("O pacote excede o limite de 128 MiB")
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        infos = archive.infolist()
        if len(infos) > 1000 or sum(info.file_size for info in infos) > MAX_EXPANDED:
            raise ValueError("O pacote excede o limite de expansão permitido")
        seen, files = set(), set()
        for info in infos:
            name = info.filename
            parts = PurePosixPath(name).parts
            mode = info.external_attr >> 16
            if (not parts or "\\" in name or ":" in name or name.startswith("/")
                    or any(part in ("..", ".") or part.endswith((".", " ")) for part in parts)
                    or any(re.fullmatch(r"CON|PRN|AUX|NUL|COM[1-9¹²³]|LPT[1-9¹²³]|CONIN\$|CONOUT\$",
                                        part.split(".")[0], re.IGNORECASE) for part in parts)
                    or name.rstrip("/") != "/".join(parts)
                    or stat.S_ISLNK(mode) or info.flag_bits & 1):
                raise ValueError("Caminho ou tipo de arquivo não permitido no ZIP")
            key = name.rstrip("/").casefold()
            if key in seen:
                raise ValueError("O ZIP contém caminhos duplicados")
            seen.add(key)
            if not info.is_dir():
                files.add(name)
        # Extraction uses only validated relative paths; ZipFile checks sizes and CRC.
        for info in infos:
            if info.is_dir():
                continue
            target = destination.joinpath(*PurePosixPath(info.filename).parts)
            target.parent.mkdir(parents=True, exist_ok=True)
            with archive.open(info) as source, target.open("xb") as output:
                shutil.copyfileobj(source, output, length=1024 * 1024)
        return files


def _layout(stage: Path, files: set[str]) -> tuple[Path, Path | None, Path | None]:
    if "package.json" in files:
        package = read_json(stage / "package.json")
        selected = package.get("selected_run")
        if (package.get("format") != "sperm-tracker-result" or package.get("schema_version") != 1
                or selected not in ("tracking", "evaluation")):
            raise ValueError("Formato ou versão do pacote não suportado")
        allowed = {"package.json", "video.mp4"} | {f"tracking/{n}" for n in TRACKING}
        if selected == "evaluation":
            allowed |= {f"evaluation/{n}" for n in EVALUATION}
        if files - allowed:
            raise ValueError("O pacote contém arquivos fora do formato permitido")
        return stage / "tracking", stage / "evaluation" if selected == "evaluation" else None, (
            stage / "video.mp4" if "video.mp4" in files else None)
    manifests = [name for name in files if PurePosixPath(name).name == "manifest.json"]
    if len(manifests) != 1:
        raise ValueError("Selecione um pacote exportado pelo portal ou uma pasta de tracking concluído em ZIP")
    tracking = stage.joinpath(*PurePosixPath(manifests[0]).parts).parent
    if read_json(tracking / "manifest.json").get("status") != "tracked":
        raise ValueError("Para importar avaliação, exporte o pacote completo pelo portal de origem")
    prefix = str(PurePosixPath(manifests[0]).parent)
    allowed = {n if prefix == "." else f"{prefix}/{n}" for n in TRACKING + TRACKING_EXTRAS}
    if files - allowed:
        raise ValueError("O ZIP de tracking deve conter somente os arquivos padrão do resultado concluído")
    return tracking, None, None


def _relocate(tracking: Path, evaluation: Path | None, target_tracking: Path, has_video: bool) -> None:
    config = read_json(tracking / "resolved-config.json")
    config["resolved_workspace_root"] = str(target_tracking)
    # Uploaded paths are provenance only, never sources of filesystem access.
    config["inputs"] = dict(video="video.mp4" if has_video else "video-missing.mp4",
                            reference_dir="reference-unavailable", detections_dir="detections-unavailable")
    _json(tracking / "resolved-config.json", config)
    manifest = read_json(tracking / "manifest.json")
    inputs = manifest.get("input_files", {})
    if not isinstance(inputs, dict) or not isinstance(inputs.get("video", {}), dict):
        raise ValueError("Metadados de vídeo inválidos")
    video_info = dict(inputs.get("video", {}))
    video_info["path"] = str(target_tracking / config["inputs"]["video"])
    manifest["input_files"] = {"video": video_info}
    for name in ("detections_csv", "frames_csv"):
        original = inputs.get(name)
        digest = original.get("sha256") if isinstance(original, dict) else None
        if isinstance(digest, str) and re.fullmatch(r"[0-9a-f]{64}", digest):
            manifest["input_files"][name] = {"sha256": digest}
    _json(tracking / "manifest.json", manifest)
    if evaluation is not None:
        manifest = read_json(evaluation / "manifest.json")
        manifest["source_tracking_run"] = str(target_tracking)
        manifest["source_files"] = {name: dict(path=str(target_tracking / name),
            sha256=hashlib.sha256((tracking / name).read_bytes()).hexdigest(),
            size_bytes=(tracking / name).stat().st_size) for name in TRACKING}
        _json(evaluation / "manifest.json", manifest)
        _json(evaluation / "resolved-config.json", config)


def _resource_preflight(tracking: Path, evaluation: Path | None) -> None:
    limit_error = (f"Limites de importação: {MAX_FRAMES} quadros e {MAX_OBSERVATIONS} observações; "
                   "quadros devem ser inteiros positivos e observações inteiras não negativas")
    validation = read_json(tracking / "validation.json")
    config = read_json(tracking / "resolved-config.json")
    summary = read_json(tracking / "tracking-summary.json")
    frames = (validation["video"]["decoded_frame_count"], validation["counts"]["frames"],
              config["expected_metadata"]["frame_count"])
    observations = summary["observations"]
    if (any(type(value) is not int or not 0 < value <= MAX_FRAMES for value in frames)
            or type(observations) is not int or not 0 <= observations <= MAX_OBSERVATIONS):
        raise ValueError(limit_error)
    # Count actual records without materializing them: a forged low summary cannot bypass the budget.
    tables = [tracking / "tracks.csv"]
    if evaluation is not None:
        tables += [evaluation / "events.csv", evaluation / "matches.csv"]
    for table in tables:
        with table.open(encoding="utf-8-sig", newline="") as handle:
            for count, _ in enumerate(csv.DictReader(handle, strict=True), start=1):
                if count > MAX_OBSERVATIONS:
                    raise ValueError(f"{limit_error}. Arquivo acima do limite: {table.name}")


def import_bundle(store: RunStore, data: bytes) -> dict:
    root = store.root
    root.mkdir(parents=True, exist_ok=True)
    token = uuid4().hex
    stage = root / f".import-{token}"
    stage.mkdir()
    promoted = []
    try:
        extracted = stage / "extracted"
        extracted.mkdir()
        files = _extract(data, extracted)
        source, evaluation, video = _layout(extracted, files)
        _resource_preflight(source, evaluation)
        # Hash checks use package-relative files only, never uploaded provenance paths.
        if evaluation is not None:
            provenance = read_json(evaluation / "manifest.json").get("source_files")
            if not isinstance(provenance, dict) or set(provenance) != set(TRACKING):
                raise ValueError("Proveniência da avaliação incompleta")
            for name in TRACKING:
                info = provenance[name]
                if not isinstance(info, dict) or info.get("sha256") != hashlib.sha256((source / name).read_bytes()).hexdigest():
                    raise ValueError("Arquivo de tracking difere da proveniência da avaliação")
        tracking_id, evaluation_id = f"import-{token}-tracking", f"import-{token}-evaluation"
        tracking = stage / tracking_id
        tracking.mkdir()
        evaluated = stage / evaluation_id if evaluation is not None else None
        for original, output, names in [(source, tracking, TRACKING)] + (
                [(evaluation, evaluated, EVALUATION)] if evaluation is not None else []):
            output.mkdir(exist_ok=True)
            backup = output / "provenance" / "original"
            backup.mkdir(parents=True)
            for name in names:
                shutil.copyfile(original / name, output / name)
                shutil.copyfile(original / name, backup / name)
        if video is not None:
            shutil.copyfile(video, tracking / "video.mp4")
        _relocate(tracking, evaluated, tracking, video is not None)
        selected = evaluation_id if evaluated is not None else tracking_id
        temporary_store = RunStore(stage)
        temporary_store.get(selected)
        if video is not None and not temporary_store.video_status(temporary_store.get(selected))[0]:
            raise ValueError("O vídeo do pacote não corresponde ao hash do resultado original")
        identity = temporary_store.result_keys(selected)
        with store.publication_lock:
            existing = store.find_equivalent(identity, require_video=video is not None)
            if existing is not None:
                return dict(run=existing, video_available=existing["video_available"], reused=True)
            _relocate(tracking, evaluated, root / tracking_id, video is not None)
            for folder in [tracking] + ([evaluated] if evaluated is not None else []):
                destination = root / folder.name
                folder.rename(destination)
                promoted.append(destination)
            value = store.get(selected)
            original, _ = store.resolve_video(value)
        return dict(run=dict(id=selected, video_id=value["source"]["video_id"],
                             status=value["manifest"]["status"]), video_available=original is not None, reused=False)
    except (zipfile.BadZipFile, RuntimeError, OSError, ValueError, KeyError, TypeError, OverflowError, csv.Error) as error:
        for folder in reversed(promoted):
            shutil.rmtree(folder)
        if isinstance(error, zipfile.BadZipFile):
            raise ValueError("Não foi possível abrir o ZIP. Escolha outro pacote de resultados.") from error
        if isinstance(error, OSError):
            raise ValueError("Não foi possível ler o pacote ou salvar o resultado no servidor.") from error
        raise ValueError(f"Não foi possível importar o resultado: {error}") from error
    finally:
        shutil.rmtree(stage)
