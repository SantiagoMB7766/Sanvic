"""Provisioned bearer credentials with a fixed, least-privilege role matrix."""

from hashlib import sha256
from pathlib import Path
import re
import secrets
import time
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, SecretStr, TypeAdapter, ValidationError

from sanvic.alerts import MAX_NS, AlertError, decode_message


Role = Literal["ingest", "reader", "reviewer", "admin", "eraser"]
Permission = Literal["ingest", "read", "review", "audit", "erase"]
PERMISSIONS: dict[Role, frozenset[Permission]] = {
    "ingest": frozenset({"ingest"}),
    "reader": frozenset({"read"}),
    "reviewer": frozenset({"read", "review"}),
    "admin": frozenset({"audit"}),
    "eraser": frozenset({"erase"}),
}
TechnicalId = Annotated[str, Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")]
_HEX_TOKEN = re.compile(r"[a-f0-9]{64}")
_MAX_CONFIG_BYTES = 64 * 1024


class Credential(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", frozen=True)

    principal: TechnicalId
    role: Role
    token_sha256: SecretStr
    expires_at_s: Annotated[int, Field(gt=0, le=MAX_NS)]


_CREDENTIALS = TypeAdapter(Annotated[list[Credential], Field(min_length=1, max_length=128)])


def new_credential(principal: str, role: Role, lifetime_seconds: int) -> tuple[str, Credential]:
    """Return a one-time display token and the verifier to provision locally."""
    if not 1 <= lifetime_seconds <= 365 * 86_400:
        raise ValueError("Invalid credential lifetime")
    token = secrets.token_hex(32)
    credential = Credential(
        principal=principal, role=role, token_sha256=SecretStr(sha256(token.encode("ascii")).hexdigest()),
        expires_at_s=int(time.time()) + lifetime_seconds,
    )
    return token, credential


class Authenticator:
    def __init__(self, path: Path) -> None:
        try:
            with path.open("rb") as stream:
                data = decode_message(stream.read(_MAX_CONFIG_BYTES + 1))
            credentials = _CREDENTIALS.validate_python(data)
        except (OSError, ValidationError, AlertError):
            raise ValueError("Invalid credential configuration") from None

        self._by_digest: dict[str, Credential] = {}
        principals: set[str] = set()
        for credential in credentials:
            digest = credential.token_sha256.get_secret_value()
            if not _HEX_TOKEN.fullmatch(digest) or digest in self._by_digest or credential.principal in principals:
                raise ValueError("Invalid credential configuration")
            principals.add(credential.principal)
            self._by_digest[digest] = credential

    def authenticate(self, token: str) -> Credential | None:
        if not _HEX_TOKEN.fullmatch(token):
            return None
        credential = self._by_digest.get(sha256(token.encode("ascii")).hexdigest())
        if credential is None or credential.expires_at_s <= time.time():
            return None
        return credential
