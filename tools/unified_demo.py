"""Launch a new synthetic Sanvic demo or verify the full local lifecycle."""

import argparse
from dataclasses import asdict, replace
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
from tempfile import TemporaryDirectory
import time

from sanvic.local_ops import backup, diagnostic, install, services
from sanvic.local_ops.config import Config, OperationError, write_json


def require(condition: bool, message: str) -> None:
    if not condition:
        raise OperationError(message)


def prepare(state: Path, *, verify: bool) -> Config:
    parent = state.parent.stat()
    require(parent.st_uid == os.getuid() and not parent.st_mode & 0o022,
            "El directorio padre debe ser propio y no escribible por terceros.")
    state.mkdir(mode=0o700)
    with socket.socket() as backend, socket.socket() as frontend:
        backend.bind((services.LOOPBACK, 0))
        frontend.bind((services.LOOPBACK, 0))
        config = Config(backend_port=backend.getsockname()[1], frontend_port=frontend.getsockname()[1])
    if verify:
        config = replace(config, health_interval_seconds=1, health_failures=1, health_grace_seconds=0)
    write_json(state / "config.json", asdict(config))
    install.install(state, config)
    return config


def verify_cycle(state: Path, config: Config) -> dict:
    port = config.frontend_port

    def request(endpoint: str, *, role: str | None = None, review: dict | None = None,
                expected: int = 200) -> bytes:
        code, body = services.request(
            port, endpoint, token=services.token(state, role) if role else None,
            method="POST" if review is not None else "GET",
            body=json.dumps(review) if review is not None else None,
        )
        require(code == expected, f"Se esperaba HTTP {expected}; respuesta HTTP {code}.")
        return body

    def update(*arguments: str) -> dict:
        result = subprocess.run(
            [sys.executable, "-m", "sanvic.local_ops.update", "--state-dir", str(state), *arguments],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=90, check=False,
        )
        require(result.returncode == 0, f"Fallo del actualizador frontend: {arguments[0]}.")
        return json.loads(result.stdout)

    services.start(state)
    try:
        original_page = request("/")
        require(services.seed(state, config.backend_port, 8) == 8, "Admisión inicial.")
        request("/api/v1/alerts", expected=401)
        alerts = json.loads(request("/api/v1/alerts", role="reader"))["items"]
        require(len(alerts) == 8, "Consulta inicial.")
        detail = f"/api/v1/alerts/{alerts[0]['alert_id']}"
        review = {"expected_revision": 0, "decision": "confirmed_observation", "reason_code": "visible_example"}
        request(detail + "/review", role="reader", review=review, expected=403)
        reviewed = json.loads(request(detail + "/review", role="reviewer", review=review))
        require(reviewed["state"] == "confirmed_observation" and reviewed["revision"] == 1, "Revisión.")
        request("/api/v1/audit", role="reviewer", expected=403)
        audit = json.loads(request("/api/v1/audit", role="audit"))["items"]
        require(len(audit) == 1 and audit[0]["alert_id"] == reviewed["alert_id"], "Auditoría.")

        alerts_at_backup = json.loads(request("/api/v1/alerts", role="reader"))["items"]
        saved = backup.create(state, config, label="verificacion-sintetica")
        require(backup.verify(state, saved["name"])["events"] == 8, "Verificación de copia.")
        services.stop(state)
        # Restore under a different name in this disposable instance, without replacing the original.
        recovery_config = replace(config, database="restored.sqlite3")
        restored = backup.restore(state, recovery_config, saved["name"])
        require((restored["restored_events"], restored["restored_reviews"]) == (8, 1), "Restauración aislada.")
        services.start(state)
        require(json.loads(request(detail, role="reader")) == reviewed, "Persistencia tras arranque.")

        dist = shutil.copytree(state / "frontend/dist", state / "candidate-dist")
        index = dist / "index.html"
        index.write_bytes(index.read_bytes().replace(b"</title>", b" - verificacion</title>", 1))
        candidate_page = index.read_bytes()
        require(candidate_page != original_page, "El candidato estático debe ser distinto.")
        artifact = str(state / "frontend-candidate")
        manifest = update("prepare", "--dist", str(dist), "--artifact", artifact, "--version", "0.1.1")
        update("activate", "--artifact", artifact, "--manifest-sha256", manifest["manifest_sha256"])
        require(request("/") == candidate_page, "Publicación del build candidato.")
        require(services.seed(state, config.backend_port, 1) == 1, "Escritura posterior a activación.")
        after = json.loads(request("/api/v1/alerts", role="reader"))["items"]
        update("rollback")
        require(request("/") == original_page, "Rollback del build original.")
        require(len(after) == 9, "El candidato no vio las nueve alertas.")
        require(json.loads(request("/api/v1/alerts", role="reader"))["items"] == after, "Rollback perdió escrituras.")

        # A temporary missing index makes only this demo's frontend unhealthy.
        index = state / "frontend/dist/index.html"
        holding = state / "index-verification.html"
        index.rename(holding)
        start = time.monotonic()
        try:
            while time.monotonic() - start < 15:
                status = services.status(state)
                if status.get("restart_count") == 1:
                    break
                time.sleep(0.05)
            else:
                raise OperationError("El watchdog no inició recuperación.")
        finally:
            holding.rename(index)
        while time.monotonic() - start < 30:
            if services.status(state)["phase"] == "running":
                break
            time.sleep(0.1)
        else:
            raise OperationError("No volvió a arrancar el par de servicios.")
        require(request("/") == original_page, "El frontend no se recuperó.")
        require(json.loads(request("/api/v1/alerts", role="reader"))["items"] == after, "Recuperación perdió eventos.")
        require(json.loads(request("/api/v1/audit", role="audit"))["items"] == audit, "Recuperación perdió auditoría.")

        report = diagnostic.collect(state, config)
        require(report["sqlite"]["quick_check_status"] == "ok", "Integridad SQLite.")
        require(report["backups"]["metadata_ok"] >= 1, "Inventario de copias.")
        require(all(item["http_healthy"] for item in report["services"].values()), "Salud de servicios.")
        require(report["restart_count"] == 1, "Reinicio por vigilancia.")
        require(report["recent_technical_errors"].get("unresponsive_frontend") == 1, "Atribución del fallo.")
        require([entry["outcome"] for entry in report["updates"]["entries"]] == ["activated", "rolled_back"],
                "Historial de actualización.")

        services.stop(state)
        write_json(state / "config.json", asdict(recovery_config))
        services.start(state)
        recovered_alerts = json.loads(request("/api/v1/alerts", role="reader"))["items"]
        require(recovered_alerts == alerts_at_backup, "La copia arrancada no coincide con la cola al copiar.")
        require(json.loads(request(detail, role="reader")) == reviewed, "La copia arrancada perdió la revisión.")
        recovered_audit = json.loads(request("/api/v1/audit", role="audit"))["items"]
        require(recovered_audit == audit, "La copia arrancada perdió la auditoría.")
    finally:
        services.stop(state)
    with services.available_ports(config):
        require(not services.running(state), "El supervisor sigue activo.")
    return {"events": len(after), "reviews": 1,
            "restored_events": len(recovered_alerts), "restored_reviews": len(recovered_audit),
            "sqlite": "ok", "watchdog_restarts": 1, "frontend_rollback": True, "ports_released": True}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--state-dir", type=Path, help="directorio nuevo para conservar la demostración")
    mode.add_argument("--verify", action="store_true", help="verificar con estado temporal y detener")
    parser.add_argument("--empty", action="store_true", help="arrancar --state-dir sin cargar alertas de ejemplo")
    args = parser.parse_args()
    if args.empty and args.state_dir is None:
        parser.error("--empty requiere --state-dir")
    os.umask(0o077)
    try:
        if args.verify:
            with TemporaryDirectory(prefix="sanvic-unified-test-") as work:
                state = Path(work) / "instance"
                result = verify_cycle(state, prepare(state, verify=True))
            print(json.dumps(result, sort_keys=True))
        else:
            state = args.state_dir.expanduser().absolute()
            config = prepare(state, verify=False)
            services.start(state)
            try:
                count = 0 if args.empty else services.seed(state, config.backend_port, 8)
            except BaseException:
                services.stop(state)
                raise
            contents = "cola vacía" if args.empty else f"{count} eventos sintéticos"
            print(f"Consola: http://{services.LOOPBACK}:{config.frontend_port} · {contents}")
    except (OSError, ValueError, OperationError, subprocess.SubprocessError) as error:
        print(f"No se completó el ciclo de demostración: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
