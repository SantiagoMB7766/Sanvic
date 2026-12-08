"""Compare two approved test runtimes on one disposable synthetic database."""

import argparse
from contextlib import closing
from hashlib import sha256
from importlib.metadata import version
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory

API = "/api/v1"
REVIEW = {"expected_revision": 0, "decision": "confirmed_observation", "reason_code": "visible_example"}
ROLES = ("reader", "ingest", "reviewer", "audit", "eraser")


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def schema(path: Path) -> dict[str, int | str]:
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        require(db.execute("PRAGMA integrity_check").fetchall() == [("ok",)], "Integridad SQLite")
        require(not db.execute("PRAGMA foreign_key_check").fetchall(), "Claves foráneas")
        ddl = db.execute("SELECT type, name, tbl_name, sql FROM sqlite_master ORDER BY type, name").fetchall()
        return {
            "application_id": db.execute("PRAGMA application_id").fetchone()[0],
            "user_version": db.execute("PRAGMA user_version").fetchone()[0],
            "ddl_sha256": sha256(json.dumps(ddl, separators=(",", ":")).encode()).hexdigest(),
        }


def worker(phase: str, root: Path) -> dict:
    from fastapi.testclient import TestClient

    from sanvic.backend.api import create_app
    from sanvic.backend.config import Settings
    from sanvic.backend.storage import StorageError
    from sanvic.synthetic_alerts import synthetic_events

    database = root / ("incompatible.sqlite3" if phase == "reject" else "synthetic.sqlite3")
    settings = Settings(database, root / "credentials.json", retention_seconds=10)
    headers = {
        role: {"Authorization": f"Bearer {fixture_token(role)}", "Content-Type": "application/json"}
        for role in ROLES
    }
    now = {"previous_write": 100, "candidate_write": 101, "previous_read": 101,
           "candidate_purge": 109, "previous_verify": 110, "reject": 110}[phase] * 10**9
    app = create_app(settings, clock_ns=lambda: now)
    client = TestClient(app, base_url="http://127.0.0.1")

    if phase == "reject":
        try:
            with client:
                pass
        except StorageError as error:
            require(error.code == "incompatible_schema", "Se esperaba incompatible_schema")
            return {"rejected": True}
        raise ValueError("El backend aceptó un esquema incompatible")

    def request(method: str, endpoint: str, role: str | None = None, status: int = 200, **kwargs) -> dict:
        response = client.request(method, API + endpoint, headers=headers.get(role or ""), **kwargs)
        require(response.status_code == status, f"{method} {endpoint.split('/')[1]}: HTTP {response.status_code}")
        return response.json()

    with client:
        require(request("GET", "/health")["status"] == "ok", "Health")
        specification = request("GET", "/openapi.json")
        canonical = json.dumps(specification, sort_keys=True, indent=2, allow_nan=False) + "\n"
        contract = sha256(canonical.encode()).hexdigest()
        if phase in ("previous_write", "candidate_write"):
            index = int(phase == "candidate_write")
            payload = list(synthetic_events(2, uncertain_every=1, step_ns=9_007_199_254_740_993))[index]
            admitted = request("POST", "/events", "ingest", 201, content=payload)
            endpoint = f"/alerts/{admitted['alert_id']}"
            require(request("GET", endpoint, status=401)["code"] == "unauthenticated", "Autenticación")
            require(request("POST", endpoint + "/review", "reader", 403, json=REVIEW)["code"] == "forbidden",
                    "Permiso de revisión")
            reviewed = request("POST", endpoint + "/review", "reviewer", json=REVIEW)
            require(reviewed["state"] == "confirmed_observation" and reviewed["revision"] == 1, "Revisión")
            require(request("POST", "/events", "ingest", content=payload) == reviewed, "Reintento de admisión")
        if phase == "candidate_purge":
            now += 10**9
            purged = request("POST", "/retention/purge", "eraser")
            require((purged["events_deleted"], purged["reviews_deleted"]) == (1, 1), "Retención y cascada")
        alerts = request("GET", "/alerts", "reader")["items"]
        details = [request("GET", f"/alerts/{alert['alert_id']}", "reader") for alert in alerts]
        audit = request("GET", "/audit", "audit")["items"]
        require([entry["alert_id"] for entry in audit] == [entry["alert_id"] for entry in details], "Auditoría")
        require(all(entry["actor"] == "compatibility-reviewer" for entry in audit), "Actor de auditoría")
    return {"details": details, "audit": audit, "contract": contract, "schema": schema(database),
            "runtime_version": version("sanvic-edge")}


def fixture_token(role: str) -> str:
    return sha256(f"non-production-compatibility-fixture:{role}".encode()).hexdigest()


def run(previous: Path, candidate: Path) -> dict:
    with TemporaryDirectory(prefix="sanvic-compatibility-") as work:
        root = Path(work)
        credentials = [
            {"principal": f"compatibility-{role}", "role": "admin" if role == "audit" else role,
             "expires_at_s": 4_102_444_800, "token_sha256": sha256(fixture_token(role).encode()).hexdigest()}
            for role in ROLES
        ]
        auth = root / "credentials.json"
        with os.fdopen(os.open(auth, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "w") as stream:
            json.dump(credentials, stream)

        def invoke(runtime: Path, phase: str) -> dict:
            result = subprocess.run(
                [str(runtime.absolute()), "-I", str(Path(__file__).resolve()), "_worker", phase, str(root)],
                cwd=root, capture_output=True, timeout=30, check=False,
            )
            if result.returncode:
                sys.stderr.write(result.stderr.decode(errors="replace"))
                raise ValueError(f"Fase fallida: {phase}")
            return json.loads(result.stdout)

        baseline = invoke(previous, "previous_write")
        proposed = invoke(candidate, "candidate_write")
        require(baseline["contract"] == proposed["contract"], "OpenAPI divergente")
        require(baseline["schema"] == proposed["schema"], "Migración fuera del perfil reversible")
        for field in ("details", "audit"):
            require(len(baseline[field]) == 1 and len(proposed[field]) == 2, f"Conteo: {field}")
            require(proposed[field][:1] == baseline[field], f"Candidato no conserva: {field}")

        switched = invoke(previous, "previous_read")
        require(all(switched[field] == proposed[field] for field in ("details", "audit", "schema", "contract")),
                "La versión anterior no conserva las escrituras posteriores")
        retained = invoke(candidate, "candidate_purge")
        verified = invoke(previous, "previous_verify")
        for field in ("details", "audit"):
            require(verified[field] == retained[field] == proposed[field][1:], f"Retención: {field}")

        # Modify only a separate synthetic copy; verify refusal without changing that copy.
        original = root / "synthetic.sqlite3"
        incompatible = root / "incompatible.sqlite3"
        for pragma in ("user_version = 2147483647", "application_id = 1"):
            with closing(sqlite3.connect(original.as_uri() + "?mode=ro", uri=True)) as db:
                with closing(sqlite3.connect(incompatible)) as clone:
                    db.backup(clone)
                    clone.execute(f"PRAGMA {pragma}")
            before = incompatible.read_bytes()
            for runtime in (previous, candidate):
                require(invoke(runtime, "reject") == {"rejected": True}, "Rechazo de esquema")
                require(incompatible.read_bytes() == before, "El arranque rechazado cambió SQLite")
            incompatible.unlink()

        return {
            "result": "compatible_in_synthetic_profile", "backend_activation_approved": False,
            "previous_version": baseline["runtime_version"], "candidate_version": proposed["runtime_version"],
            "openapi_sha256": baseline["contract"], "sqlite": baseline["schema"],
            "events_and_reviews_before_retention": 2, "events_and_reviews_after_retention": 1,
            "integrity": "ok", "foreign_keys": "ok", "unknown_schema_and_application": "rejected_by_both",
        }


def main() -> int:
    if len(sys.argv) == 4 and sys.argv[1] == "_worker":
        try:
            print(json.dumps(worker(sys.argv[2], Path(sys.argv[3]))))
        except (ValueError, KeyError) as error:
            print(error, file=sys.stderr)
            return 1
        return 0
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--previous-python", type=Path, required=True)
    parser.add_argument("--candidate-python", type=Path, required=True)
    args = parser.parse_args()
    try:
        print(json.dumps(run(args.previous_python, args.candidate_python), indent=2))
    except (OSError, ValueError, sqlite3.Error, subprocess.TimeoutExpired) as error:
        print(f"Compatibilidad no demostrada: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
