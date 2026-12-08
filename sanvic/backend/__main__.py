"""Provision opaque credentials or start the backend on IPv4 loopback."""

import argparse
import json
import os
from pathlib import Path
import sys

import uvicorn

from .api import create_app
from .auth import PERMISSIONS, new_credential
from .config import Settings


def _provision(path: Path, identities: list[str], lifetime_seconds: int) -> None:
    if not 1 <= len(identities) <= 128:
        raise ValueError("Invalid number of identities")
    principals: set[str] = set()
    tokens = {}
    verifiers = []
    for identity in identities:
        principal, _, role = identity.partition(":")
        if principal in principals or role not in PERMISSIONS:
            raise ValueError("Invalid identity")
        token, credential = new_credential(principal, role, lifetime_seconds)
        principals.add(principal)
        tokens[principal] = token
        verifiers.append(credential.model_dump() | {"token_sha256": credential.token_sha256.get_secret_value()})
    data = json.dumps(verifiers, indent=2)
    with os.fdopen(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "w", encoding="utf-8") as file:
        file.write(data + "\n")
    # This is the one-time output of the provisioning command, never a service log.
    print(json.dumps(tokens))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    provision = commands.add_parser("provision")
    provision.add_argument("--credentials", type=Path, required=True)
    provision.add_argument("--identity", action="append", required=True, metavar="PRINCIPAL:ROLE")
    provision.add_argument("--lifetime-seconds", type=int, default=86_400)
    serve = commands.add_parser("serve")
    serve.add_argument("--credentials", type=Path, required=True)
    serve.add_argument("--db", type=Path, required=True)
    serve.add_argument("--port", type=int, default=8000)
    serve.add_argument("--max-events", type=int, default=10_000)
    serve.add_argument("--max-db-mib", type=int, default=32)
    serve.add_argument("--retention-seconds", type=int, default=7 * 86_400)
    serve.add_argument("--sweep-seconds", type=int, default=60)
    serve.add_argument("--synthetic-maintenance", action="store_true")
    args = parser.parse_args(argv)
    try:
        if args.command == "provision":
            _provision(args.credentials, args.identity, args.lifetime_seconds)
            return 0
        if not 1 <= args.port <= 65535:
            raise ValueError("Invalid port")
        app = create_app(Settings(
            args.db, args.credentials, args.max_events, args.max_db_mib,
            args.retention_seconds, args.sweep_seconds,
            args.synthetic_maintenance,
        ))
    except (OSError, ValueError):
        # Configuration errors must not echo paths, provisioning data or secrets.
        parser.exit(2, "Invalid or inaccessible backend configuration\n")

    uvicorn.run(
        app, host="127.0.0.1", port=args.port, workers=1,
        proxy_headers=False, access_log=False, server_header=False,
        http="h11", ws="none", limit_concurrency=32, timeout_keep_alive=5,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
