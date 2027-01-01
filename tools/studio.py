"""Opt-in local generated studio. No upload, camera, or user-supplied media paths."""

import argparse
import asyncio
from contextlib import asynccontextmanager, contextmanager
from http.client import HTTPConnection, HTTPException as ProtocolError
import json
import os
from pathlib import Path
import re
import shutil
import socket
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import monotonic, perf_counter, time

from typing import TYPE_CHECKING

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
from tools import studio_history, studio_import, studio_local

if TYPE_CHECKING:
    from tools.studio_visual_review import VisualReview

BASE = Path(__file__).resolve().parents[1]


@contextmanager
def workspace_for(state: Path):
    """Reclaim only our marked, unlocked POSIX sessions after abrupt exit."""
    import fcntl
    import stat

    marker = ".studio-owner-v1"
    # Serialize the gap between creating a marker and acquiring its lease.
    with os.fdopen(os.open(state / ".studio-start", os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW
                           | os.O_NONBLOCK, 0o600), "r+b") as lock, TemporaryDirectory(
                               prefix="studio-v1-", dir=state) as work:
        if not stat.S_ISREG(os.fstat(lock.fileno()).st_mode):
            raise ValueError("Invalid startup lock")
        fcntl.flock(lock, fcntl.LOCK_EX)
        with (Path(work) / marker).open("xb") as lease:
            fcntl.flock(lease, fcntl.LOCK_EX)
            for other in state.glob("studio-v1-*"):
                if other == Path(work):
                    continue
                try:
                    info = other.lstat()
                    if (not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid()
                            or info.st_mode & 0o077 or not stat.S_ISREG((other / marker).lstat().st_mode)):
                        continue
                    with os.fdopen(os.open(other / marker, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as old:
                        try:
                            fcntl.flock(old, fcntl.LOCK_EX | fcntl.LOCK_NB)
                        except BlockingIOError:
                            continue
                        shutil.rmtree(other)
                except FileNotFoundError:
                    # A concurrent normal shutdown, or an unmarked directory.
                    continue
            fcntl.flock(lock, fcntl.LOCK_UN)
            yield work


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
    with TemporaryDirectory(dir=source[0].parent if source else None) as work:
        if source:
            drawing, digest = source
            grant = studio_local.DrawingGrant(digest, monotonic()+60)
            studio_local.verified_copy(Path(work), grant, "reviewer", drawing=drawing)
            return await worker(dino[0], ["-m", "tools.studio_batch", str(script.parent), work,
                                          str(dino[1]), digest], base.encode("ascii"))
        return await worker(dino[0], [str(script), work, str(dino[1])], base.encode("ascii"))


def attach(app: FastAPI, settings: Settings, models: Path, root: Path | None,
           dino: tuple[Path, Path] | None = None, example: tuple[Path, str] | None = None,
           v4: Path | None = None, writer: str | None = None, demo_events: list | None = None,
           *, rehearse_import: bool = False, experimental: bool = False, generated_jobs: bool = False,
           visual_review: "VisualReview | None" = None) -> None:
    if visual_review is not None and (generated_jobs or experimental or rehearse_import):
        raise ValueError("Visual review requires a separate host from import and job modes")
    visual_busy = asyncio.Lock()
    auth = Authenticator(settings.credentials_path)
    available = inventory(models, root)
    workspace = settings.credentials_path.parent
    if generated_jobs:
        if rehearse_import or example or experimental:
            raise ValueError("The isolated job host cannot load legacy media catalogs")
        available.pop("AVI", None)
    examples = studio_import.catalog(workspace, tabletop=experimental) if rehearse_import else {}
    pulses = {}
    used_imports: set[tuple[str, str]] = set()
    revisions: dict[tuple[str, str], int] = {}
    active_sources: dict[tuple[str, str], asyncio.Event] = {}
    cleanup_failed = False
    visual = v4 and v4.name == "visual_adapter.py"
    catalog = studio_local.drawing_catalog(workspace) if visual and not generated_jobs else {}
    drawing = catalog[50].previews[0] if catalog else studio_local.preview() if v4 and not generated_jobs else None
    extended = catalog[265].previews if catalog else None
    model = studio_local.model_identity(v4) if visual else None

    def verify_drawing(data: dict, base: str) -> None:
        if catalog:
            count = 265 if len(studio_local.anchors(base)) == 2 else 50
            catalog[count].verify(data, model)
        elif data.get("sources") is not None:
            raise ValueError("No matching visual catalog")
    archive = settings.db_path.with_suffix(".drawings.db")
    if dino and available.get("DINO") == "Replay verificado":
        available["DINO-CPU"] = "Validar al ejecutar" if all(p.is_file() for p in dino) else "Ausente"
    idle = asyncio.Event()
    idle.set()
    jobs = None
    if generated_jobs:
        if not (model and dino and writer and all(p.is_file() for p in dino)):
            raise ValueError("Missing generated CPU resources")
        from tools.studio_jobs import Jobs, verify_package
        verify_package(v4)
        jobs = Jobs(settings.db_path.parent / "jobs-r1", workspace, dino, v4, model, idle)
        original = app.router.lifespan_context

        @asynccontextmanager
        async def lifespan(application):
            async with original(application) as context, jobs.lifespan():
                yield context

        app.router.lifespan_context = lifespan

    running: dict[tuple[str, str], asyncio.Event] = {}

    @app.middleware("http")
    async def local_content(request: Request, call_next):
        # Bodyless resume and preparation each have one receiver. Keep the outer ASGI channel so
        # nested BaseHTTPMiddleware task groups cannot delay an already
        # queued disconnect until after the first internal POST.
        if request.method == "POST" and (
            request.url.path.startswith("/studio/resume-") or request.url.path == "/studio/prepare"
        ):
            request.state.resume_receive = request.receive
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
        nonlocal cleanup_failed
        headers = request.headers.getlist("authorization")
        token = headers[0].removeprefix("Bearer ") if len(headers) == 1 and headers[0].startswith("Bearer ") else ""
        user = auth.authenticate(token)
        if not user:
            raise HTTPException(401)
        if "read" not in PERMISSIONS[user.role]:
            raise HTTPException(403)
        if (profile in ("visual-mark", "cancel", "V4", "prepare", "disable", "restore", "jobs") or profile.startswith(("revoke-", "resume-"))) != (request.method == "POST"):
            raise HTTPException(405)
        enabled = bool(not jobs and v4 and dino and writer and user.role == "reviewer")
        if profile == "jobs":
            if not jobs or user.role != "reviewer":
                raise HTTPException(403)
            if request.headers.getlist("content-type") != ["application/json"]:
                raise HTTPException(415)
            body = bytearray()
            async for chunk in request.stream():
                if len(body) + len(chunk) > 512:
                    raise HTTPException(413)
                body.extend(chunk)
            try:
                return await jobs.command(json.loads(body), user.principal, token,
                                          lambda: auth.authenticate(token) == user)
            except PermissionError:
                raise HTTPException(403) from None
            except (BlockingIOError, sqlite3.IntegrityError):
                raise HTTPException(409) from None
            except ValueError:
                raise HTTPException(422) from None
            except (OSError, sqlite3.Error, RuntimeError):
                raise HTTPException(503) from None
        if profile.startswith("pulse-"):
            source_key = (user.principal, profile[6:])
            if not experimental or not enabled or source_key not in pulses:
                raise HTTPException(403)
            path, owner, check = pulses[source_key]
            if owner != token:
                raise HTTPException(403)
            check()
            return json.loads(path.read_bytes()) if path.exists() else {"processed": 0}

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

        def review_allowed():
            return (visual_review is not None and auth.authenticate(token) == user
                    and visual_review.allows(user) and auth.authenticate(token) == user)

        if profile.startswith("visual-"):
            if not await run_in_threadpool(review_allowed):
                raise HTTPException(403)
            if profile == "visual-live":
                return {"active": True}
            if profile == "visual-mark":
                from tools.visual_audit import StaleReview

                if visual_review.audit is None:
                    raise HTTPException(403)
                if request.headers.get("content-type") != "application/json":
                    raise HTTPException(415)
                data = bytearray()
                async for chunk in request.stream():
                    if len(data) + len(chunk) > 256:
                        raise HTTPException(413)
                    data.extend(chunk)
                if visual_busy.locked():
                    raise HTTPException(409)
                async with visual_busy:
                    try:
                        command = json.loads(data)
                        result = await run_in_threadpool(visual_review.audit.save, visual_review,
                                                         command, review_allowed)
                    except PermissionError:
                        raise HTTPException(403) from None
                    except StaleReview:
                        raise HTTPException(409) from None
                    except (ValueError, sqlite3.Error, OSError, RuntimeError):
                        raise HTTPException(400) from None
                    if not await run_in_threadpool(review_allowed):
                        raise HTTPException(403)
                    return result
            match = re.fullmatch(r"visual-page-(0|[1-9][0-9]{0,3})", profile)
            if not match or int(match[1]) >= 128:
                raise HTTPException(404)
            if visual_busy.locked():
                raise HTTPException(409)
            async with visual_busy:
                try:
                    page = await run_in_threadpool(visual_review.page, int(match[1])*32, review_allowed)
                except PermissionError:
                    raise HTTPException(403) from None
                except (ValueError, sqlite3.Error, OSError, RuntimeError):
                    raise HTTPException(404) from None
                if not await run_in_threadpool(review_allowed):
                    raise HTTPException(403)
                return page

        if profile == "models":
            result = {"profiles": available, "sample": example[1] if example else None}
            if await run_in_threadpool(review_allowed):
                result["visualReview"] = True
            if jobs and user.role == "reviewer":
                result["jobs"] = True
            if examples and user.role == "reviewer":
                result["imports"] = [
                    dict(entry.summary(), revision=revisions.get((user.principal, entry.digest), 0),
                         neural=("V4" if enabled and model else "DINOv2") if dino else None,
                         **({"experiment": "camera" if entry.scene else "full"}
                            if experimental and enabled and model else {}))
                    for entry in examples.values()
                    if not entry.scene or (enabled and model)
                ]
            if enabled:
                result.update(profiles={**available, "V4": "Validar al ejecutar"}, drawing=drawing, extended=extended)
                result["drawings"] = {count: entry.original for count, entry in catalog.items()}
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
                    try:
                        verify_drawing(data, data["base"])
                    except (ValueError, KeyError):
                        raise HTTPException(409) from None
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
        job_headers = request.headers.getlist("x-studio-job")
        job = job_headers[0] if job_headers else ""
        if (profile == "V4" or profile.startswith("resume-")) and not enabled:
            raise HTTPException(403)
        if (job_headers or profile in ("V4", "cancel", "prepare", "disable", "restore") or profile.startswith("resume-")) and (
            len(job_headers) != 1 or not re.fullmatch("[a-f0-9]{8}-[a-f0-9]{4}-4[a-f0-9]{3}-[89ab][a-f0-9]{3}-[a-f0-9]{12}", job)
        ):
            raise HTTPException(400)
        key = (user.principal, job)

        async def watch_connection(ready, signal):
            # Event.set does not yield. Drain queued messages before the
            # first operation, then wait for a live socket to disconnect.
            try:
                ready.set()
                while (await request.state.resume_receive())["type"] != "http.disconnect":
                    pass
            finally:
                signal.set()

        if profile == "cancel":
            if key in running:
                running[key].set()
            if examples and user.role == "reviewer" and request.headers.get("x-studio-purpose") == "prepare-generated":
                if len(used_imports) < 1024:
                    used_imports.add(key)
            return {"requested": True}
        if profile in ("prepare", "disable", "restore"):
            if user.role != "reviewer" or not examples:
                raise HTTPException(403)
            sources = request.headers.getlist("x-generated-source")
            if (len(sources) != 1 or sources[0] not in examples
                    or request.headers.getlist("x-studio-purpose") != ["prepare-generated"]
                    or request.headers.get("content-length", "0") != "0" or "transfer-encoding" in request.headers):
                raise HTTPException(403)
            source_key = (user.principal, sources[0])
            revision = revisions.get(source_key, 0)
            supplied = request.headers.getlist("x-studio-revision")
            modes = request.headers.getlist("x-studio-sample")
            if supplied != [str(revision)] and (revision or supplied or profile != "prepare"):
                raise HTTPException(403)
            if profile != "prepare":
                if modes or (profile == "restore") != bool(revision % 2):
                    raise HTTPException(403)
                # Odd revisions block all new jobs. Restoring cannot revive a previous job.
                revisions[source_key] = revision + 1
                if source_key in active_sources:
                    active_sources[source_key].set()
                return {"revision": revision + 1}
            expected = "V4" if enabled and model else "DINOv2"
            entry = examples[sources[0]]
            complete = (experimental and expected == "V4" and supplied == [str(revision)]
                        and modes == ["camera" if entry.scene else "full"])
            if revision % 2 or (not complete and (entry.scene or (modes and (not dino or modes != [expected])))):
                raise HTTPException(403)
            if cleanup_failed:
                raise HTTPException(503)
            if key in used_imports or len(used_imports) >= 1024:
                raise HTTPException(403)
            if not idle.is_set():
                raise HTTPException(409)
            used_imports.add(key)
            grant = studio_local.DrawingGrant(entry.digest, monotonic()+60, principal=user.principal)
            idle.clear()
            cancel = active_sources[source_key] = running[key] = asyncio.Event()
            ready = asyncio.Event()
            watcher = asyncio.create_task(watch_connection(ready, cancel))
            temp = None

            def check_access():
                if (cancel.is_set() or revisions.get(source_key, 0) != revision
                        or auth.authenticate(token) != user or monotonic() >= grant.expires):
                    raise HTTPException(403)

            try:
                await ready.wait()
                check_access()
                with TemporaryDirectory(dir=workspace) as temp:
                    entry.stage(Path(temp), grant, user.principal)
                    check_access()
                    args = ["-m", "tools.studio_import", temp, str(entry.count), entry.digest]
                    python = Path(sys.executable)
                    if modes:
                        python = dino[0]
                        args.append(str(dino[1]))
                        if expected == "V4":
                            args.extend([str(v4), model])
                        if complete:
                            args.append(modes[0])
                            pulses[source_key] = Path(temp) / "pulse.json", token, check_access
                    work = asyncio.create_task(worker(python, args))
                    stop = asyncio.create_task(cancel.wait())
                    try:
                        while not work.done():
                            check_access()
                            await asyncio.wait((work, stop), timeout=max(0, min(
                                0.5, grant.expires-monotonic(), user.expires_at_s-time())),
                                return_when=asyncio.FIRST_COMPLETED)
                        check_access()
                        result = work.result()
                        entry.verify()
                    finally:
                        with CancelScope(shield=True):
                            stop.cancel()
                            work.cancel()
                            await asyncio.gather(work, stop, return_exceptions=True)
                check_access()
                return result
            except (OSError, ValueError, RuntimeError, TimeoutError, asyncio.TimeoutError):
                raise HTTPException(422) from None
            finally:
                # Never reuse the preparation service after incomplete cleanup.
                if temp is not None and os.path.lexists(temp):
                    cleanup_failed = True
                active_sources.pop(source_key, None)
                pulses.pop(source_key, None)
                running.pop(key, None)
                watcher.cancel()
                with CancelScope(shield=True):
                    await asyncio.gather(watcher, return_exceptions=True)
                idle.set()
        if profile.startswith("resume-"):
            match = re.fullmatch(r"resume-([1-9][0-9]{0,17})-([0-9a-f]{64})", profile)
            if not match:
                raise HTTPException(400)
            if not idle.is_set():
                raise HTTPException(409)
            idle.clear()
            cancel = running[key] = asyncio.Event()

            ready = asyncio.Event()

            watcher = None
            try:
                studio_history.expire(archive, settings.retention_seconds)
                run = int(match[1])
                data = studio_history.pending(archive, run, match[2])
                if data is None:
                    raise HTTPException(404)
                verify_drawing(data, data["base"])
                if catalog:
                    count = len(data["rows"])
                    with TemporaryDirectory(dir=workspace) as temp:
                        grant = studio_local.DrawingGrant(catalog[count].original, monotonic()+60)
                        studio_local.verified_copy(Path(temp), grant, "reviewer",
                                                   drawing=workspace / f"dibujo-{count}.mp4")
                    if studio_local.model_identity(v4) != model:
                        raise ValueError("Worker changed")
                events = studio_local.closures(data, data["base"])
                if [e.event_id for e in events] != data["events"]:
                    raise ValueError("Incompatible analysis")
                watcher = asyncio.create_task(watch_connection(ready, cancel))
                await ready.wait()
                return {"delivered": await submit(events, run, cancel)}
            except (ValueError, KeyError, OSError, sqlite3.Error):
                raise HTTPException(409) from None
            finally:
                running.pop(key, None)
                idle.set()
                if watcher is not None:
                    watcher.cancel()
                    with CancelScope(shield=True):
                        await asyncio.gather(watcher, return_exceptions=True)
        base = request.headers.get("x-generated-base", "")
        source = None
        if profile == "V4":
            try:
                if len(request.headers.getlist("x-generated-base")) != 1:
                    raise ValueError("Ambiguous base")
                count = 265 if len(studio_local.anchors(base)) == 2 else 50
                if count == 265 and not extended:
                    raise ValueError("Missing segments")
                if catalog:
                    digest = catalog[count].original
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
            if auth.authenticate(token) != user:
                return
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
                        # Sleep until completion, explicit cancellation or expiry.
                        # Recheck wall time on long jobs even if the clock jumps.
                        while not work.done() and not cancel.is_set():
                            remaining = user.expires_at_s - time()
                            if remaining <= 0 or auth.authenticate(token) != user:
                                return
                            await asyncio.wait((work, stop), timeout=min(remaining, 0.5),
                                               return_when=asyncio.FIRST_COMPLETED)
                        if cancel.is_set() or auth.authenticate(token) != user:
                            return
                        live = work.result()
                    finally:
                        with CancelScope(shield=True):
                            stop.cancel()
                            work.cancel()
                            await asyncio.gather(work, stop, return_exceptions=True)
                if profile == "V4":
                    events = studio_local.validated(live, base, extended=bool(extended))
                    verify_drawing(live, base)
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
                    if cancel.is_set() or auth.authenticate(token) != user:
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
            dino: tuple[Path, Path] | None = None, example: bool = False, v4: Path | None = None,
            *, rehearse_import: bool = False, generated_jobs: bool = False) -> FastAPI:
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
           v4, tokens["writer"] if v4 else None, demo_events, rehearse_import=rehearse_import,
           generated_jobs=generated_jobs)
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


def ready(port: int, *, replay: bool = False) -> bool:
    """Only probe our still-bound socket, without proxies or redirects."""
    def failed(code: str) -> bool:
        mode = "replay" if replay else "señal"
        remedy = ("Comprueba el servicio local." if stage == "servicio" else
                  "Reconstruye la interfaz con npm --prefix frontend run build en otra Terminal.")
        print(f"Studio · arranque · {mode} · {stage} · {code}. {remedy} "
              "Reintento automático. Ctrl+C para salir.", file=sys.stderr, flush=True)
        return False

    connection = HTTPConnection("127.0.0.1", port, timeout=1)
    try:
        for stage, path in (("servicio", "/api/v1/health"), ("HTML", "/")):
            connection.request("GET", path)
            response = connection.getresponse()
            body = response.read()
            if response.status != 200:
                return failed(f"HTTP {response.status}")
        assets = re.findall(rb'(?:src|href)="(/assets/[\w.-]+\.(?:js|css))"', body)
        if not any(path.endswith(b".js") for path in assets):
            return failed("SIN_JS")
        for asset in assets:
            stage = "JS" if asset.endswith(b".js") else "CSS"
            connection.request("HEAD", asset.decode("ascii"))
            response = connection.getresponse()
            response.read()
            if response.status != 200:
                return failed(f"HTTP {response.status}")
            # StaticFiles supplies the size on HEAD even when the file is
            # empty. A 200 alone would open a blank page during a rebuild.
            length = response.getheader("Content-Length")
            if length == "0":
                return failed("VACÍO")
            if not length or not re.fullmatch(r"[1-9][0-9]*", length):
                return failed("SIN_TAMAÑO")
        return True
    except (OSError, ProtocolError):
        return failed("CONEXIÓN")
    finally:
        connection.close()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lab-generated-jobs", action="store_true", help="Isolated generated CPU jobs (R3)")
    parser.add_argument("--rehearse-import", action="store_true", help="Prepare generated long videos only")
    parser.add_argument("--open-local", action="store_true", help="Open browser and reveal access file on macOS")
    parser.add_argument("--generated", type=Path, help="Canonical generated #288 run directory")
    parser.add_argument("--actions", action="store_true", help="Enable the #285 view with the canonical generated fixture")
    parser.add_argument("--example", action="store_true", help="Encode the sign to a temporary VFR MKV with PyAV")
    parser.add_argument("--generated-v4-worker", type=Path, help="Trusted local Python script for drawing only")
    parser.add_argument("--dino", type=Path, nargs=2, metavar=("PYTHON", "WEIGHTS"),
                        help="Trusted local offline neural environment and pinned safetensors")
    args = parser.parse_args()
    if args.lab_generated_jobs and (args.example or args.rehearse_import):
        parser.error("El laboratorio usa un decodificador aislado y no admite catálogos heredados.")
    if os.name != "posix":
        parser.error("Se requiere un directorio privado POSIX.")
    os.umask(0o077)
    state = Path.home() / ".sanvic-studio"
    state.mkdir(mode=0o700, exist_ok=True)
    if state.is_symlink() or state.stat().st_uid != os.getuid() or state.stat().st_mode & 0o077:
        parser.error("Se requiere estado privado propio (0700).")
    if not (BASE / "frontend/dist/index.html").is_file():
        parser.error("Ejecuta npm --prefix frontend run build.")
    with workspace_for(state) as work, socket.socket() as sock:
        try:
            sock.bind(("127.0.0.1", 0))
        except OSError:
            parser.error("No hay puerto local disponible. Reintenta más tarde sin cerrar otros servicios.")
        port = sock.getsockname()[1]
        print("Preparando Studio local…", file=sys.stderr, flush=True)
        try:
            app = prepare(state, Path(work), args.generated, args.actions, args.dino, args.example,
                          args.generated_v4_worker, rehearse_import=args.rehearse_import,
                          generated_jobs=args.lab_generated_jobs)
        except (ImportError, OSError, ValueError, subprocess.TimeoutExpired):
            parser.error("Comprueba los recursos generados y la composición opcional #285.")
        url = f"http://127.0.0.1:{port}/?studio=1&actions={int(args.actions)}"

        class StudioServer(uvicorn.Server):
            async def startup(self, sockets=None):
                await super().startup(sockets=sockets)
                delay = 0.5
                while self.started and not self.should_exit:
                    if await asyncio.to_thread(ready, port, replay=args.actions):
                        if self.should_exit:
                            return
                        print(f"Acceso local: {work}/access.json")
                        print(url, flush=True)
                        if args.example:
                            print(f"Vídeo generado VFR: {work}/signal.mkv", flush=True)
                        if args.open_local and sys.platform == "darwin":
                            for params in (["-R", f"{work}/access.json"], [url]):
                                await asyncio.to_thread(subprocess.run, ["/usr/bin/open", *params], check=False)
                        return
                    for _ in range(int(delay * 10)):
                        if self.should_exit:
                            return
                        await asyncio.sleep(0.1)
                    delay = min(8, delay * 2)

        config = uvicorn.Config(app, proxy_headers=False, access_log=False, server_header=False)
        try:
            StudioServer(config).run(sockets=[sock])
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
