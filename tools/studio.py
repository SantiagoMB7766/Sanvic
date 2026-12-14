"""Opt-in local generated studio. No upload, camera, or user-supplied media paths."""

import argparse
import asyncio
import json
import os
from pathlib import Path
import re
import socket
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import monotonic, perf_counter

import cv2
from anyio import CancelScope
from fastapi import FastAPI, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles
from fastapi.testclient import TestClient
import uvicorn

from sanvic.backend.api import create_app
from sanvic.backend.auth import PERMISSIONS, Authenticator
from sanvic.backend.config import Settings
from sanvic.synthetic_alerts import synthetic_events
from tools.studio_engine import MODELS, analyse, fixture, inventory, make_example
from tools import studio_history, studio_local

BASE = Path(__file__).resolve().parents[1]


async def neural(python: Path, root: Path, weights: Path) -> dict:
    return await worker(python, ["-m", "tools.studio_dino", str(root), str(weights)])


async def worker(python: Path, args: list[str], region: bytes | None = None) -> dict:
    with CancelScope(shield=True):
        # AnyIO's shield alone does not defer a direct asyncio Task.cancel().
        spawn = asyncio.create_task(asyncio.create_subprocess_exec(
            str(python), *args, stdin=subprocess.PIPE if region else subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, cwd=BASE,
            env={**os.environ, "PYTHONPATH": str(BASE), "HF_HUB_OFFLINE": "1", "TRANSFORMERS_OFFLINE": "1"},
        ))
    try:
        child = await asyncio.shield(spawn)
        output, _ = await asyncio.wait_for(child.communicate(region), timeout=60)
        if child.returncode:
            raise ValueError("Inference unavailable")
        return json.loads(output)
    finally:
        with CancelScope(shield=True):
            # Retain ownership even if cancelled before the process handle arrived.
            child = await spawn
            if child.returncode is None:
                try:
                    child.kill()
                except ProcessLookupError:
                    pass
                await child.communicate()


async def generated_v4(dino: tuple[Path, Path], script: Path, base: str,
                       source: tuple[Path, str] | None = None) -> dict:
    with TemporaryDirectory() as work:
        if source:
            drawing, digest = source
            grant = studio_local.DrawingGrant(digest, monotonic()+60)
            studio_local.verified_copy(Path(work), grant, "reviewer", drawing=drawing)
            return await worker(dino[0], ["-m", "tools.studio_batch", str(script.parent), work,
                                          str(dino[1]), digest], base.encode("ascii"))
        return await worker(dino[0], [str(script), work, str(dino[1])], base.encode("ascii"))


def attach(app: FastAPI, settings: Settings, models: Path, root: Path | None,
           dino: tuple[Path, Path] | None = None, example: tuple[Path, str] | None = None,
           v4: Path | None = None, writer: str | None = None, demo_events: list | None = None) -> None:
    auth = Authenticator(settings.credentials_path)
    available = inventory(models, root)
    workspace = settings.credentials_path.parent
    catalog = studio_local.drawing_catalog(workspace) if v4 and v4.name == "visual_adapter.py" else {}
    drawing = catalog[50][1][0] if catalog else studio_local.preview() if v4 else None
    extended = catalog[265][1] if catalog else None
    archive = settings.db_path.with_suffix(".drawings.db")
    if dino and available.get("DINO") == "Replay verificado":
        available["DINO-CPU"] = "Validar al ejecutar" if all(p.is_file() for p in dino) else "Ausente"
    idle = asyncio.Event()
    idle.set()

    running: dict[tuple[str, str], asyncio.Event] = {}

    @app.middleware("http")
    async def local_content(request: Request, call_next):
        response = await call_next(request)
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; img-src 'self' data:; media-src blob:; style-src 'self' 'unsafe-inline'; "
            "object-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"
        )
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.post("/studio/{profile}", include_in_schema=False)
    @app.get("/studio/{profile}", include_in_schema=False)
    async def studio(request: Request, profile: str):
        headers = request.headers.getlist("authorization")
        token = headers[0].removeprefix("Bearer ") if len(headers) == 1 and headers[0].startswith("Bearer ") else ""
        user = auth.authenticate(token)
        if not user:
            raise HTTPException(401)
        if "read" not in PERMISSIONS[user.role]:
            raise HTTPException(403)
        if (profile in ("cancel", "V4") or profile.startswith(("revoke-", "resume-"))) != (request.method == "POST"):
            raise HTTPException(405)
        enabled = bool(v4 and dino and writer and user.role == "reviewer")

        async def submit(events, run, cancel):
            if sys.version_info >= (3, 11):
                import httpx2 as httpx
            else:
                import httpx
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),
                                         base_url="http://127.0.0.1") as client:
                for event in events:
                    if cancel.is_set() or auth.authenticate(token) != user:
                        return False
                    response = await client.post("/api/v1/action-events", json=event.model_dump(),
                                                 headers={"Authorization": "Bearer " + writer})
                    if response.status_code not in (200, 201):
                        raise ValueError("Generated event rejected")
            studio_history.complete(archive, run)
            return True

        if profile == "models":
            result = {"profiles": available, "sample": example[1] if example else None}
            if enabled:
                result.update(profiles={**available, "V4": "Validar al ejecutar"}, drawing=drawing, extended=extended)
                result["drawings"] = {count: entry[0] for count, entry in catalog.items()}
            return result
        if profile.startswith(("history-", "event-", "drawing-", "thumb-", "revoke-")):
            if user.role != "reviewer":
                raise HTTPException(403)
            kind, identifier = profile.split("-", 1)
            if kind in ("thumb", "event") and demo_events and root:
                target = next((e for e in demo_events if e.event_id == identifier), None)
                if target:
                    frames = list(analyse("DINO", models, root))[1:-1]
                    if kind == "thumb":
                        frame = next(f for f in frames if f["pts"] == target.confirmation_ns)
                        return dict(jpeg=frame["jpeg"], event=target.model_dump())
                    return dict(frames=frames, events=[target.model_dump()], model=target.model_sha256,
                                profile=target.profile_sha256, base=None, sources=None)
            if not enabled:
                raise HTTPException(403)
            if kind == "revoke":
                if not re.fullmatch("[a-f0-9]{64}", identifier):
                    raise HTTPException(400)
                if not idle.is_set():
                    raise HTTPException(409)
                studio_history.expire(archive, settings.retention_seconds, identifier)
                return {"revoked": True}
            studio_history.expire(archive, settings.retention_seconds)
            if kind == "history" and re.fullmatch("[0-9]{1,18}", identifier):
                return studio_history.history(archive, int(identifier) or 2**63-1)
            if kind != "history" and re.fullmatch("[a-f0-9]{64}", identifier):
                data = studio_history.load(archive, identifier, kind != "drawing")
                if data:
                    events = studio_local.closures(data, data["base"])
                    target = next((e for e in events if e.event_id == identifier), None)
                    if kind != "drawing" and not target:
                        raise HTTPException(404)
                    if kind == "thumb":
                        frame = data["rows"][int(target.confirmation_ns)//40_000_000]
                        return dict(jpeg=frame["jpeg"], event=target.model_dump())
                    return dict(frames=studio_local.timeline(data, data["base"]), model=data["model"],
                                profile=data["profile"], base=data["base"], sources=data["sources"],
                                events=[e.model_dump() for e in events])
            raise HTTPException(404)
        job = request.headers.get("x-studio-job", "")
        if job and not re.fullmatch("[a-f0-9-]{36}", job):
            raise HTTPException(400)
        key = (user.principal, job)
        if profile == "cancel" and job:
            if key in running:
                running[key].set()
            return {"requested": True}
        if profile.startswith("resume-"):
            if not enabled:
                raise HTTPException(403)
            match = re.fullmatch(r"resume-([1-9][0-9]{0,17})-([0-9a-f]{64})", profile)
            if not match:
                raise HTTPException(400)
            if not idle.is_set():
                raise HTTPException(409)
            idle.clear()
            cancel = running[key] = asyncio.Event()
            try:
                studio_history.expire(archive, settings.retention_seconds)
                run = int(match[1])
                data = studio_history.pending(archive, run, match[2])
                if data is None:
                    raise HTTPException(404)
                events = studio_local.closures(data, data["base"])
                if [e.event_id for e in events] != data["events"]:
                    raise ValueError("Incompatible analysis")
                return {"delivered": await submit(events, run, cancel)}
            except (ValueError, KeyError, sqlite3.Error):
                raise HTTPException(409) from None
            finally:
                running.pop(key, None)
                idle.set()
        base = request.headers.get("x-generated-base", "")
        source = None
        if profile == "V4":
            if not enabled:
                raise HTTPException(403)
            try:
                count = 265 if len(studio_local.anchors(base)) == 2 else 50
                if count == 265 and not extended:
                    raise ValueError("Missing segments")
                if catalog:
                    digest = catalog[count][0]
                    if request.headers.getlist("x-generated-source") != [digest]:
                        raise HTTPException(403)
                    source = (workspace / f"dibujo-{count}.mp4", digest)
            except ValueError:
                raise HTTPException(400) from None
        elif profile not in (*MODELS, "Video", "Trayectoria", "DINO") and profile not in available:
            raise HTTPException(404)
        speed = request.query_params.get("speed", "1")
        if speed not in ("1", "2", "4"):
            raise HTTPException(400)
        if not idle.is_set():
            # A cancelled browser may reconnect before the current CPU frame returns.
            try:
                await asyncio.wait_for(idle.wait(), timeout=0.5)
            except TimeoutError:
                raise HTTPException(409) from None

        async def chunks():
            if not idle.is_set():
                yield b'{"error":"busy"}\n'
                return
            idle.clear()
            cancel = running[key] = asyncio.Event()
            rows = None
            try:
                started = perf_counter()
                live = None
                if profile in ("DINO-CPU", "V4") and dino and root:
                    work = asyncio.create_task(
                        generated_v4(dino, v4, base, source) if profile == "V4" else neural(dino[0], root, dino[1]))
                    stop = asyncio.create_task(cancel.wait())
                    try:
                        await asyncio.wait((work, stop), return_when=asyncio.FIRST_COMPLETED)
                        if cancel.is_set():
                            return
                        live = work.result()
                    finally:
                        with CancelScope(shield=True):
                            stop.cancel()
                            work.cancel()
                            await asyncio.gather(work, stop, return_exceptions=True)
                if profile == "V4":
                    events = studio_local.validated(live, base, extended=bool(extended))
                    if source and live["sources"][0][0] != source[1]:
                        raise ValueError("Worker source mismatch")
                    if cancel.is_set() or auth.authenticate(token) != user:
                        return
                    studio_history.expire(archive, settings.retention_seconds)
                    run = studio_history.save(archive, live, base, events, perf_counter()-started)
                    if not await submit(events, run, cancel):
                        return
                    rows = studio_local.stream(live, base)
                else:
                    rows = analyse(profile, models, root, live, int(speed), example)
                while (row := await run_in_threadpool(next, rows, None)) is not None:
                    if cancel.is_set() or (profile == "V4" and auth.authenticate(token) != user):
                        return
                    if "seconds" in row:
                        row["seconds"] = perf_counter() - started
                    yield (json.dumps(row, allow_nan=False) + "\n").encode()
            except (OSError, ValueError, RuntimeError, cv2.error, KeyError, sqlite3.Error, subprocess.TimeoutExpired):
                yield b'{"error":"resource"}\n'
            finally:
                running.pop(key, None)
                try:
                    if rows is not None:
                        rows.close()
                finally:
                    idle.set()

        return StreamingResponse(chunks(), media_type="application/x-ndjson")


def prepare(state: Path, work: Path, root: Path | None, actions: bool,
            dino: tuple[Path, Path] | None = None, example: bool = False, v4: Path | None = None) -> FastAPI:
    credentials = work / "credentials.json"
    tokens = json.loads(subprocess.check_output([
        sys.executable, "-m", "sanvic.backend", "provision", "--credentials", str(credentials),
        "--identity", "writer:ingest", "--identity", "reader:reader",
        "--identity", "reviewer:reviewer", "--identity", "audit:admin",
    ]))
    contexts = ()
    if actions:
        # Load the canonical actions demo only on explicit opt-in.
        from tools.action_dino_demo import generated
        from sanvic.action_demo import deliver

        if root is None:
            raise ValueError("Missing canonical fixture")
        fixture(root)
        demo, stream = generated(root / "generated")
        contexts = ((demo.clip, demo.context),)
    if v4:
        if not actions or not dino or not v4.is_file():
            raise ValueError("Missing generated worker prerequisites")
        contexts += ((studio_local.CLIP, studio_local.CONTEXT),)
        if v4.name == "visual_adapter.py":
            contexts += ((studio_local.LONG_CLIP, studio_local.CONTEXT),)
    settings = Settings(state / ("generated-v4.db" if v4 else "actions.db" if actions else "studio.db"), credentials,
                        action_contexts=contexts)
    app = create_app(settings)
    demo_events = []
    attach(app, settings, BASE / "models/public", root, dino, make_example(work) if example else None,
           v4, tokens["writer"] if v4 else None, demo_events)
    with TestClient(app, base_url="http://127.0.0.1") as api:
        headers = {"Authorization": "Bearer " + tokens.pop("writer"), "Content-Type": "application/json"}
        for event in synthetic_events(2, scenario_id="studio-independent"):
            api.post("/api/v1/events", content=event, headers=headers).raise_for_status()
        if actions:
            def post(event) -> int:
                response = api.post("/api/v1/action-events", json=event.model_dump(), headers=headers)
                response.raise_for_status()
                demo_events.append(event)
                return response.status_code

            deliver(stream, post, demo=demo)
    access = work / "access.json"
    with access.open("x", encoding="utf-8") as file:
        json.dump(tokens, file, indent=2)
    app.mount("/", StaticFiles(directory=BASE / "frontend/dist", html=True))
    return app


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--open-local", action="store_true", help="Open browser and reveal access file on macOS")
    parser.add_argument("--generated", type=Path, help="Canonical generated #288 run directory")
    parser.add_argument("--actions", action="store_true", help="Enable the #285 view with the canonical generated fixture")
    parser.add_argument("--example", action="store_true", help="Encode the sign to a temporary VFR MKV with PyAV")
    parser.add_argument("--generated-v4-worker", type=Path, help="Trusted local Python script for drawing only")
    parser.add_argument("--dino", type=Path, nargs=2, metavar=("PYTHON", "WEIGHTS"),
                        help="Trusted local offline neural environment and pinned safetensors")
    args = parser.parse_args()
    if os.name != "posix":
        parser.error("Se requiere un directorio privado POSIX.")
    os.umask(0o077)
    state = Path.home() / ".sanvic-studio"
    state.mkdir(mode=0o700, exist_ok=True)
    if state.is_symlink() or state.stat().st_uid != os.getuid() or state.stat().st_mode & 0o077:
        parser.error("Se requiere estado privado propio (0700).")
    if not (BASE / "frontend/dist/index.html").is_file():
        parser.error("Ejecuta npm --prefix frontend run build.")
    with TemporaryDirectory(dir=state) as work, socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        try:
            app = prepare(state, Path(work), args.generated, args.actions, args.dino, args.example,
                          args.generated_v4_worker)
        except (ImportError, OSError, ValueError, subprocess.TimeoutExpired):
            parser.error("Comprueba los recursos generados y la composición opcional #285.")
        # Queue the first connection even if the browser opens before ASGI startup.
        sock.listen(16)
        print(f"Acceso local: {work}/access.json")
        url = f"http://127.0.0.1:{sock.getsockname()[1]}/?studio=1&actions={int(args.actions)}"
        print(url, flush=True)
        if args.open_local and sys.platform == "darwin":
            subprocess.run(["/usr/bin/open", url], check=False)
            subprocess.run(["/usr/bin/open", "-R", f"{work}/access.json"], check=False)
        if args.example:
            print(f"Vídeo generado VFR: {work}/signal.mkv", flush=True)
        config = uvicorn.Config(app, proxy_headers=False, access_log=False, server_header=False)
        try:
            uvicorn.Server(config).run(sockets=[sock])
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
