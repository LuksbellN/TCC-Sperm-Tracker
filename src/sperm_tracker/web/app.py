from __future__ import annotations

from pathlib import Path
from typing import Literal

from fastapi import BackgroundTasks, FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool
from starlette.middleware.gzip import GZipMiddleware

from sperm_tracker.web.store import RunStore
from sperm_tracker.web.packages import MAX_COMPRESSED, export_bundle, import_bundle
from sperm_tracker.web.simulation import SimulationRequest, SimulationService


class PlaybackCompression:
    def __init__(self, app):
        self.app = app
        self.compressed = GZipMiddleware(app, minimum_size=1024, compresslevel=3)

    async def __call__(self, scope, receive, send):
        path = scope.get("path", "")
        app = self.compressed if scope["type"] == "http" and path.startswith("/api/runs/") and path.endswith("/playback") else self.app
        await app(scope, receive, send)


class FrontendFiles(StaticFiles):
    async def get_response(self, path: str, scope):
        # FileResponse consults the Windows registry, which can label JS as plain text.
        media_type = {".js": "application/javascript", ".mjs": "application/javascript",
                      ".css": "text/css"}.get(Path(path).suffix.lower())
        if media_type:
            # A 304 can retain that wrong MIME type in Chromium's module cache.
            scope = {**scope, "headers": [(key, value) for key, value in scope["headers"]
                      if key.lower() not in (b"if-none-match", b"if-modified-since")]}
        response = await super().get_response(path, scope)
        if media_type and 200 <= response.status_code < 300:
            response.headers["content-type"] = f"{media_type}; charset=utf-8"
            response.headers["cache-control"] = "no-cache"
        return response


def create_app(runs_dir: Path, frontend_dir: Path | None = None, *, config_dir: Path | None = None,
               allowed_origins: tuple[str, ...] = (), allow_writes: bool = True) -> FastAPI:
    app = FastAPI(title="Sperm-Tracker", docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(PlaybackCompression)
    store = RunStore(runs_dir)
    simulations = SimulationService(config_dir or Path(__file__).resolve().parents[3] / "configs", store.root)
    if allowed_origins:
        app.add_middleware(CORSMiddleware, allow_origins=allowed_origins,
                           allow_methods=["GET", "HEAD", "POST"] if allow_writes else ["GET", "HEAD"],
                           allow_headers=["Content-Type", "Range"])

    def require_write_access(request: Request) -> None:
        if not allow_writes:
            raise HTTPException(403, "Esta instalação permite apenas consultar resultados.")
        origin = request.headers.get("origin")
        if origin in allowed_origins:
            return
        if ((origin is not None and origin.rstrip("/") != str(request.base_url).rstrip("/"))
                or request.headers.get("sec-fetch-site") == "cross-site"):
            raise HTTPException(403, "Origem não autorizada para gravar resultados.")

    def call(function, *args):
        try:
            return function(*args)
        except IndexError as error:
            raise HTTPException(422, str(error)) from error
        except (KeyError, FileNotFoundError) as error:
            raise HTTPException(404, "Execução ou arquivo não encontrado") from error
        except (OSError, TypeError) as error:
            raise HTTPException(409, "Não foi possível ler os arquivos da execução.") from error
        except ValueError as error:
            raise HTTPException(409, f"Resultado indisponível ou inconsistente: {error}") from error

    @app.get("/api/runs")
    def runs():
        return store.catalogue()

    @app.get("/api/capabilities")
    def capabilities():
        return {"writes": allow_writes}

    @app.get("/api/health")
    def health():
        return {"status": "ok"}

    @app.get("/api/simulation-inputs")
    def simulation_inputs():
        return {"videos": simulations.inputs() if allow_writes else []}

    @app.get("/api/simulations/{video_id}")
    def simulation_status(video_id: str):
        return {"job": simulations.latest(video_id) if allow_writes else None}

    @app.post("/api/simulations", status_code=202)
    def simulate(payload: SimulationRequest, request: Request, tasks: BackgroundTasks):
        require_write_access(request)
        try:
            job, config = simulations.start(payload)
        except KeyError as error:
            raise HTTPException(404, "Este vídeo precisa de um original e de detecções locais.") from error
        except (OSError, TypeError) as error:
            raise HTTPException(409, "Não foi possível ler os arquivos da simulação.") from error
        except (ValueError, RuntimeError) as error:
            raise HTTPException(409, str(error)) from error
        if config is not None:
            tasks.add_task(simulations.run, job, config)
        return {"job": job}

    @app.get("/api/runs/{run_id}/bundle")
    def bundle(run_id: str):
        return Response(call(export_bundle, store, run_id), media_type="application/zip",
                        headers={"Content-Disposition": f'attachment; filename="{run_id}.zip"',
                                 "Cache-Control": "no-store"})

    @app.post("/api/imports", status_code=201)
    async def imports(request: Request):
        require_write_access(request)
        if request.headers.get("content-type", "").split(";")[0].strip().lower() != "application/zip":
            raise HTTPException(415, "Envie um arquivo ZIP de resultado pronto")
        data = bytearray()
        async for chunk in request.stream():
            if len(data) + len(chunk) > MAX_COMPRESSED:
                raise HTTPException(413, "O pacote excede o limite de 128 MiB")
            data.extend(chunk)
        try:
            return await run_in_threadpool(import_bundle, store, bytes(data))
        except ValueError as error:
            raise HTTPException(422, str(error)) from error

    @app.get("/api/runs/{run_id}")
    def details(run_id: str):
        return call(store.details, run_id)

    @app.get("/api/runs/{run_id}/frames/{frame_id}")
    def frame(run_id: str, frame_id: int, trail_length: Literal["50", "all"] = "50"):
        return call(store.frame, run_id, frame_id, trail_length)

    @app.get("/api/runs/{run_id}/playback")
    def playback(run_id: str):
        return JSONResponse(call(store.playback, run_id))

    @app.get("/api/runs/{run_id}/video")
    def video(run_id: str):
        return FileResponse(call(store.video, run_id), media_type="video/mp4",
                            headers={"Cache-Control": "no-store"})

    @app.get("/api/runs/{run_id}/frames/{frame_id}/image")
    def image(run_id: str, frame_id: int):
        return Response(call(store.image, run_id, frame_id), media_type="image/jpeg",
                        headers={"Cache-Control": "no-store"})

    @app.get("/api/runs/{run_id}/events")
    def events(run_id: str, event: Literal["FP", "FN", "IDSW", "Frag"] | None = None,
               frame_id: int | None = Query(None, ge=0),
               offset: int = Query(0, ge=0), limit: int = Query(40, ge=1, le=100)):
        value = call(store.get, run_id)
        if frame_id is not None:
            call(store.check_frame, value["source"], frame_id)
        selected = [row for row in value["events"] if (event is None or row["event"] == event)
                    and (frame_id is None or row["frame_id"] == frame_id)]
        return dict(total=len(selected), offset=offset, limit=limit, items=selected[offset:offset+limit])

    @app.get("/api/runs/{run_id}/downloads/{name}")
    def download(run_id: str, name: str):
        return FileResponse(call(store.download, run_id, name), filename=name)

    # API routes come first. The compiled React app is served from the same local origin.
    if frontend_dir is not None:
        if not (frontend_dir / "index.html").is_file():
            raise ValueError("Frontend não compilado. Execute npm run build na pasta frontend.")
        app.mount("/", FrontendFiles(directory=frontend_dir, html=True), name="frontend")
    return app
