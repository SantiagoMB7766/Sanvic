"""Install and operate an isolated Sanvic synthetic instance on macOS or Linux."""

import argparse
import json
import os
from pathlib import Path
import sqlite3
import sys

from sanvic.backend.maintenance import Admission, MaintenanceError
from . import backup, install, services
from .config import DEFAULT_STATE, ROLES, OperationError, database_path, load_config, lock, private_directory
from .frontend_release import selection


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if sys.platform not in ("darwin", "linux"):
        print("El gestor operativo se admite en macOS y Linux.", file=sys.stderr)
        return 2
    if argv[:1] == ["_guard"]:
        return services.guard(argv[1:])

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state-dir", type=Path, default=DEFAULT_STATE, help="directorio privado de la instancia")
    actions = parser.add_subparsers(dest="action", required=True)
    for action, help_text in {
        "init": "Crear configuración privada editable",
        "install": "Instalar desde ambos locks, validar y preparar la base",
        "start": "Arrancar backend y frontend",
        "stop": "Detener los servicios propios",
        "restart": "Reiniciar los servicios propios",
        "status": "Mostrar estado y disponibilidad HTTP",
        "diagnose": "Mostrar recursos, disco, SQLite, versiones y eventos recientes",
        "renew": "Renovar credenciales temporales con los servicios detenidos",
    }.items():
        actions.add_parser(action, help=help_text)
    actions.add_parser("token", help="Mostrar una credencial; no redirigir a logs").add_argument("role", choices=ROLES)
    actions.add_parser("seed", help="Añadir eventos sintéticos").add_argument("--count", type=int, default=8)
    backup_command = actions.add_parser("backup", help="Crear una copia consistente de SQLite")
    backup_command.add_argument("--label", help="Etiqueta local opcional (máximo 64 caracteres)")
    actions.add_parser("backups", help="Listar copias y su estado básico")
    maintenance = actions.add_parser("maintenance", help="Barrera de escrituras del perfil sintético desechable")
    maintenance.add_argument("phase", choices=("init", "status", "pause", "drain", "verify", "resume"))
    verify_command = actions.add_parser("backup-verify", help="Verificar SHA-256, esquema e integridad")
    verify_command.add_argument("name")
    restore_command = actions.add_parser("restore", help="Validar y restaurar una copia")
    restore_command.add_argument("name")
    restore_command.add_argument("--to", type=Path, help="destino independiente; por defecto, la base de la instancia")
    restore_command.add_argument("--replace", action="store_true", help="sustituir un destino existente")
    benchmark = actions.add_parser("benchmark", help="Medir bases desechables independientes")
    benchmark.add_argument("--counts", type=int, nargs="+", default=[0, 100, 1000])
    benchmark.add_argument("--repetitions", type=int, default=3)
    benchmark.add_argument("--samples", type=int, default=20)
    loadtest = actions.add_parser("loadtest", help="Medir carga concurrente con bases desechables")
    loadtest.add_argument("--counts", type=int, nargs="+", default=[100, 1000, 10000])
    loadtest.add_argument("--concurrency", type=int, nargs="+", default=[1, 4, 8])
    loadtest.add_argument("--write-events", type=int, default=200)
    loadtest.add_argument("--read-requests", type=int, default=200)
    loadtest.add_argument("--repetitions", type=int, default=1)
    actions.add_parser("_supervise").add_argument("generation")
    args = parser.parse_args(argv)
    os.umask(0o077)
    try:
        state = private_directory(args.state_dir)
        action = args.action
        if action == "_supervise":
            return services.supervise(state, args.generation)
        with lock(state / "control.lock") as control:
            if control is None:
                raise OperationError("Otra operación está en curso para esta instancia.")
            if action == "stop":
                services.stop(state)
                print("Servicios detenidos; se conserva SQLite.")
                return 0
            config = load_config(state, create=action in ("init", "install"))
            marker = state / "maintenance"
            managed = config.synthetic_maintenance or marker.exists() or marker.is_symlink()
            if managed and (action == "install" or action == "restore" and (args.replace or args.to is None)):
                raise OperationError("El perfil de mantenimiento impide reinstalar o sustituir SQLite.")
            if action in ("install", "start", "restart"):
                selected = selection(state)
                if selected["pending"] is not None:
                    raise OperationError("Hay una actualización interrumpida; usa local_ops.update recover.")
                if action == "install" and selected["active"] is not None:
                    raise OperationError("Vuelve a la versión instalada antes de reinstalar el runtime.")
            if action == "init":
                print(f"Configuración: {state / 'config.json'}")
            elif action == "maintenance":
                if not managed:
                    raise OperationError("Habilita synthetic_maintenance solo en la instancia desechable.")
                gate = Admission(database_path(state, config))
                if args.phase == "init":
                    services.stopped(state)
                    result = gate.initialize()
                elif args.phase == "status":
                    result = gate.read()
                else:
                    result = gate.advance(args.phase)
                print(json.dumps(result, sort_keys=True))
            elif action == "install":
                services.stopped(state)
                print(json.dumps(install.install(state, config)))
            elif action in ("start", "restart"):
                if action == "restart":
                    services.stop(state)
                started = services.start(state)
                print(f"Consola: http://{services.LOOPBACK}:{started['frontend_port']}")
            elif action in ("status", "diagnose"):
                print(json.dumps(services.diagnose(state, config, detailed=action == "diagnose"), indent=2))
            elif action == "renew":
                services.stopped(state)
                services.installed_runtime(state)
                install.provision(state)
                print("Credenciales de 24 horas renovadas.")
            elif action == "token":
                print(services.token(state, args.role))
            elif action == "seed":
                if not 1 <= args.count <= 1000:
                    raise OperationError("Usa entre 1 y 1.000 eventos por ejecución.")
                snapshot = services.status(state)
                if not services.running(state) or snapshot["phase"] != "running":
                    raise OperationError("Arranca primero los servicios de esta instancia.")
                print(f"Eventos admitidos: {services.seed(state, snapshot['backend_port'], args.count)}.")
            elif action == "backup":
                print(json.dumps(backup.create(state, config, label=args.label), indent=2))
            elif action == "backups":
                print(json.dumps(backup.list_backups(state, config), indent=2))
            elif action == "backup-verify":
                print(json.dumps(backup.verify(state, args.name), indent=2))
            elif action == "restore":
                print(json.dumps(backup.restore(
                    state, config, args.name, target=args.to, replace=args.replace,
                ), indent=2))
            elif action == "benchmark":
                from .benchmark import measure

                services.stopped(state)
                result = measure(state, config, args.counts, args.repetitions, args.samples)
                print(json.dumps(result, indent=2))
            elif action == "loadtest":
                from .loadtest import measure as measure_load

                services.stopped(state)
                result = measure_load(state, config, args.counts, args.concurrency,
                                      args.write_events, args.read_requests, args.repetitions)
                print(json.dumps(result, indent=2))
        return 0
    except OperationError as error:
        print(error, file=sys.stderr)
    except MaintenanceError as error:
        print(f"Mantenimiento: {error}", file=sys.stderr)
    except (OSError, ValueError, sqlite3.Error):
        print("No se pudo completar la operación. Revisa permisos, configuración y espacio.", file=sys.stderr)
    except KeyboardInterrupt:
        print("Operación interrumpida.", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
