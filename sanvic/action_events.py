"""Wire contract for versioned, locally reviewable action evidence."""

from hashlib import sha256
import json
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, StringConstraints, ValidationError, model_validator

from .alerts import MAX_NS, AlertError, decode_message

OpaqueId = Annotated[str, StringConstraints(pattern=r"^[a-f0-9]{32}$")]
Digest = Annotated[str, StringConstraints(pattern=r"^[a-f0-9]{64}$")]
Nanoseconds = Annotated[str, StringConstraints(pattern=r"^(0|[1-9][0-9]{0,18})$")]


class ActionEvent(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    schema_version: Literal[1]
    kind: Literal["observable_action"]
    action: Literal["lift", "place"]
    clip_id: OpaqueId
    context_id: OpaqueId
    block_index: Annotated[str, StringConstraints(pattern=r"^(0|[1-9][0-9]{0,18})$")]
    start_ns: Nanoseconds
    confirmation_ns: Nanoseconds
    last_admitted_ns: Nanoseconds
    end_ns: Nanoseconds
    duration_ns: Nanoseconds
    close_reason: Literal["observed_background", "class_change"]
    model_sha256: Digest
    profile_sha256: Digest

    @model_validator(mode="after")
    def check_chronology(self) -> "ActionEvent":
        if int(self.block_index) > MAX_NS:
            raise ValueError("invalid action block")
        start, confirmed, last, end, duration = map(int, (
            self.start_ns, self.confirmation_ns, self.last_admitted_ns, self.end_ns, self.duration_ns,
        ))
        if not 0 <= start <= confirmed <= last < end <= duration <= MAX_NS:
            raise ValueError("invalid action interval")
        return self

    @property
    def event_id(self) -> str:
        identity = (
            self.kind, self.schema_version, self.clip_id, self.block_index, self.action,
            self.start_ns, self.end_ns, self.model_sha256, self.profile_sha256,
        )
        return sha256(json.dumps(identity, separators=(",", ":")).encode("ascii")).hexdigest()


def decode_action_event(payload: bytes) -> ActionEvent:
    data = decode_message(payload)
    if not isinstance(data, dict) or type(data.get("schema_version")) is not int:
        raise AlertError("invalid_message")
    try:
        return ActionEvent.model_validate(data)
    except ValidationError:
        raise AlertError("invalid_message") from None
