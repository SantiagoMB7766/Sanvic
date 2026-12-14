"""Export the real backend's OpenAPI without opening a socket or using secrets."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory

from sanvic.backend.api import create_app
from sanvic.backend.config import Settings


if __name__ == "__main__":
    with TemporaryDirectory() as work:
        root = Path(work)
        path = root / "credentials.json"
        path.write_text(json.dumps([{
            "principal": "schema-only", "role": "reader", "expires_at_s": 1, "token_sha256": "0" * 64,
        }]), encoding="utf-8")
        settings = Settings(root / "unused.db", path, action_contexts=(("a" * 32, "b" * 32),))
        print(json.dumps(create_app(settings).openapi()))
