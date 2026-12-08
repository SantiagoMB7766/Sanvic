"""Rehearse a backend transition on a disposable, loopback-only synthetic instance."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, contextmanager
from hashlib import sha256
from http.client import HTTPConnection
import json
import os
from pathlib import Path
import socket
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Condition, Event
import time

from tools import backend_compatibility, local_artifact
from sanvic.synthetic_alerts import synthetic_events

_SERVE = """
import socket
import sys
from pathlib import Path
import uvicorn
from sanvic.backend.api import create_app
from sanvic.backend.config import Settings

db, credentials, fd = sys.argv[1:]
app = create_app(Settings(Path(db), Path(credentials)))
config = uvicorn.Config(app, workers=1, proxy_headers=False, access_log=False,
                        server_header=False, http="h11", ws="none", limit_concurrency=32)
with socket.socket(fileno=int(fd)) as listener:
    uvicorn.Server(config).run(sockets=[listener])
"""


class TransitionError(RuntimeError):
    pass


class Admission:
    """All traffic in the rehearsal goes through this in-process admission barrier."""

    def __init__(self) -> None:
        self.condition = Condition()
        self.accepting = True
        self.active = 0

    @contextmanager
    def lease(self):
        with self.condition:
            if not self.accepting:
                raise TransitionError("admission_paused")
            self.active += 1
        try:
            yield
        finally:
            with self.condition:
                self.active -= 1
                self.condition.notify_all()

    def pause(self) -> None:
        with self.condition:
            self.accepting = False
            self.condition.notify_all()

    def drain(self, *, timeout: float = 5) -> None:
        with self.condition:
            if not self.condition.wait_for(lambda: not self.active, timeout=timeout):
                raise TransitionError("drain_timeout")

    def resume(self) -> None:
        with self.condition:
            self.accepting = True


def _require(condition: bool, code: str) -> None:
    if not condition:
        raise TransitionError(code)


class Runtime:
    def __init__(self, work: Path) -> None:
        self.database = work / "synthetic.sqlite3"
        self.credentials = work / "credentials.json"
        self.tokens = {role: os.urandom(32).hex() for role in ("reader", "ingest", "reviewer", "admin")}
        with os.fdopen(os.open(self.credentials, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "w") as stream:
            json.dump([
                {"role": role, "principal": f"transition-{role}", "expires_at_s": int(time.time()) + 600,
                 "token_sha256": sha256(token.encode()).hexdigest()}
                for role, token in self.tokens.items()
            ], stream)
        self.child: subprocess.Popen | None = None
        self.port = 0

    def request(self, path: str, *, role: str = "reader", data: bytes | None = None, expected: int = 200) -> dict:
        connection = HTTPConnection("127.0.0.1", self.port, timeout=2)
        try:
            headers = {"Content-Type": "application/json"} if data is not None else {}
            if path != "health":
                headers["Authorization"] = "Bearer " + self.tokens[role]
            connection.request("POST" if data is not None else "GET", "/api/v1/" + path, data, headers)
            response = connection.getresponse()
            _require(response.status == expected, "unexpected_http_status")
            return json.loads(response.read(256 * 1024))
        finally:
            connection.close()

    def start(self, python: Path, *, fail_start: bool = False) -> None:
        _require(self.child is None, "backend_already_running")
        with socket.socket() as reservation:
            reservation.bind(("127.0.0.1", 0))
            self.port = reservation.getsockname()[1]
            credential_file = self.credentials if not fail_start else self.credentials.with_suffix(".missing")
            descriptor = reservation.fileno()
            self.child = subprocess.Popen(
                [str(python.absolute()), "-I", "-c", _SERVE, str(self.database), str(credential_file), str(descriptor)],
                cwd=self.database.parent, env={"PATH": "/usr/bin:/bin", "LC_ALL": "C"}, pass_fds=(descriptor,),
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
        try:
            deadline = time.monotonic() + 10
            while time.monotonic() < deadline and self.child.poll() is None:
                try:
                    if self.request("health") == {"schema_version": 1, "kind": "health", "status": "ok"}:
                        return
                except (OSError, TransitionError):
                    time.sleep(0.05)
            raise TransitionError("startup_failed")
        except BaseException:
            self.stop()
            raise

    def stop(self) -> None:
        if self.child is not None:
            if self.child.poll() is None:
                self.child.terminate()
                try:
                    self.child.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    self.child.kill()
                    self.child.wait()
            self.child = None


def exercise(previous: Path, candidate: Path) -> dict:
    matrix = backend_compatibility.run(previous, candidate)
    _require(matrix["result"] == "compatible_in_synthetic_profile", "incompatible_pair")
    with TemporaryDirectory(prefix="sanvic-transition-") as work:
        runtime = Runtime(Path(work))
        gate = Admission()
        first, second = synthetic_events(2, session_id="synthetic-transition")
        release = Event()
        accepted = Event()

        def held_write() -> dict:
            with gate.lease():
                accepted.set()
                _require(release.wait(5), "write_fixture_timeout")
                return runtime.request("events", role="ingest", data=first, expected=201)

        def switch(target: Path, *, fail_at: str | None = None) -> None:
            gate.pause()
            gate.drain()
            if fail_at == "after_drain":
                raise TransitionError("interrupted_after_drain")
            runtime.stop()
            _require(backend_compatibility.schema(runtime.database) == matrix["sqlite"], "unexpected_schema")
            if fail_at == "after_stop":
                raise TransitionError("interrupted_after_stop")
            runtime.start(target, fail_start=fail_at == "startup")
            _require(backend_compatibility.schema(runtime.database) == matrix["sqlite"], "unexpected_schema")
            gate.resume()

        runtime.start(previous)
        try:
            with ThreadPoolExecutor(max_workers=1) as pool:
                pending = pool.submit(held_write)
                _require(accepted.wait(3), "write_fixture_timeout")
                gate.pause()
                try:
                    with gate.lease():
                        raise AssertionError("an admission passed the barrier")
                except TransitionError as error:
                    _require(str(error) == "admission_paused", "admission_barrier")
                try:
                    gate.drain(timeout=0)
                except TransitionError as error:
                    _require(str(error) == "drain_timeout" and not gate.accepting, "drain_must_fail_closed")
                else:
                    raise TransitionError("undrained_write_not_detected")
                finally:
                    release.set()
                gate.drain()
                initial = pending.result()
            gate.resume()
            for fault, code in (("after_drain", "interrupted_after_drain"),
                                ("after_stop", "interrupted_after_stop"), ("startup", "startup_failed")):
                try:
                    switch(candidate, fail_at=fault)
                except TransitionError as error:
                    _require(str(error) == code, "unexpected_transition_failure")
                    switch(previous)
                else:
                    raise TransitionError("fault_not_detected")
                with gate.lease():
                    _require(runtime.request("alerts")["items"] == [initial], "previous_write_lost")

            switch(candidate)
            with gate.lease():
                later = runtime.request("events", role="ingest", data=second, expected=201)
                reviewed = runtime.request(
                    f"alerts/{later['alert_id']}/review", role="reviewer",
                    data=json.dumps(backend_compatibility.REVIEW).encode(),
                )
                ledger = runtime.request("audit", role="admin")
            switch(previous)
            with gate.lease():
                _require(runtime.request("alerts")["items"] == [initial, reviewed], "rollback_lost_writes")
                _require(runtime.request("audit", role="admin") == ledger, "rollback_lost_audit")
            # Future schema simulation occurs on this disposable database only.
            gate.pause()
            runtime.stop()
            with closing(sqlite3.connect(runtime.database)) as db:
                db.execute("PRAGMA user_version = 2147483647")
            try:
                switch(candidate)
            except TransitionError as error:
                _require(str(error) == "unexpected_schema" and runtime.child is None and not gate.accepting,
                         "incompatible_schema_did_not_fail_closed")
            else:
                raise TransitionError("incompatible_schema_accepted")
        finally:
            runtime.stop()
    return {"matrix": matrix, "admitted_write_drained": True, "new_admission_rejected": True,
            "drain_timeout": "failed_closed",
            "recovered_failures": 3, "rollback_events": 2, "rollback_reviews": 1,
            "incompatible_schema": "rejected_before_start", "persistent_activation": False}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    for role in ("previous", "candidate"):
        parser.add_argument(f"--{role}", type=Path, required=True)
        parser.add_argument(f"--{role}-sha256", required=True)
    parser.add_argument("--wheelhouse", type=Path, required=True)
    parser.add_argument("--openapi-sha256", required=True)
    args = parser.parse_args()
    try:
        with TemporaryDirectory(prefix="sanvic-transition-runtimes-") as work:
            root = Path(work)
            staged = [
                local_artifact.stage_backend(artifact, pin, args.wheelhouse, root / name, args.openapi_sha256)
                for name, artifact, pin in (("previous", args.previous, args.previous_sha256),
                                            ("candidate", args.candidate, args.candidate_sha256))
            ]
            result = exercise(root / "previous/venv/bin/python", root / "candidate/venv/bin/python")
            result["snapshots"] = [instance["commit"] for instance in staged]
            print(json.dumps(result, indent=2))
    except (TransitionError, ValueError, OSError, subprocess.SubprocessError):
        print("Ensayo rechazado o fallido; ninguna instalación existente se ha abierto.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
