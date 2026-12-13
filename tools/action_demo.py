"""Serve a built console and persistent synthetic actions on loopback only."""

import argparse
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
from tempfile import TemporaryDirectory

from fastapi.staticfiles import StaticFiles
from fastapi.testclient import TestClient
import uvicorn

from sanvic.action_demo import SYNTHETIC, Sample, deliver, fixture
from sanvic.action_events import ActionEvent
from sanvic.backend.api import create_app
from sanvic.backend.config import Settings
from tools.action_dino_demo import generated


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state", type=Path, default=Path.home() / ".sanvic-action-demo")
    parser.add_argument("--generated", type=Path, help="Pinned generated #288 output only")
    args = parser.parse_args()
    demo, stream = generated(args.generated) if args.generated else (SYNTHETIC, fixture())
    state = args.state
    state.mkdir(mode=0o700, exist_ok=True)
    if state.is_symlink() or state.stat().st_uid != os.getuid() or state.stat().st_mode & 0o077:
        parser.error("Use a private state directory (0700)")
    dist = Path(__file__).resolve().parents[1] / "frontend/dist"
    if not (dist / "index.html").is_file():
        parser.error("Run npm --prefix frontend run build first")
    with TemporaryDirectory(dir=state) as work, socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        credentials = Path(work) / "credentials.json"
        tokens = json.loads(subprocess.check_output([
            sys.executable, "-m", "sanvic.backend", "provision", "--credentials", str(credentials),
            "--identity", "writer:ingest", "--identity", "reader:reader",
            "--identity", "reviewer:reviewer", "--identity", "audit:admin",
        ]))
        database = "generated.db" if args.generated else "actions.db"
        settings = Settings(state / database, credentials, action_contexts=((demo.clip, demo.context),))
        app = create_app(settings)
        app.mount("/", StaticFiles(directory=dist, html=True))
        with TestClient(app, base_url="http://127.0.0.1") as api:
            def post(event: ActionEvent) -> int:
                response = api.post("/api/v1/action-events", json=event.model_dump(),
                                    headers={"Authorization": "Bearer " + tokens["writer"]})
                response.raise_for_status()
                return response.status_code

            print(json.dumps({"generated" if args.generated else "synthetic": deliver(stream, post, demo=demo),
                              "coverage_ns": [[str(s.cell.start_ns), str(s.cell.end_ns)]
                                              for s in stream if isinstance(s, Sample) and s.cell]}))
        access = Path(work) / "access.json"
        access.write_text(json.dumps({k: v for k, v in tokens.items() if k != "writer"}, indent=2))
        print(f"Acceso local: {access}", flush=True)
        print(f"http://127.0.0.1:{sock.getsockname()[1]}/?actions=1", flush=True)
        config = uvicorn.Config(app, proxy_headers=False, access_log=False)
        uvicorn.Server(config).run(sockets=[sock])


if __name__ == "__main__":
    main()
