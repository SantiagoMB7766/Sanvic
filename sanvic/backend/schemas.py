"""HTTP v1 DTOs. Nanosecond outputs and cursors preserve 64-bit precision in JS."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from sanvic.action_events import ActionEvent
from sanvic.alerts import MAX_NS, AlertState, Decision, Review, Uncertainty

from .auth import TechnicalId
from .storage import Deletion, StoredAlert


class ReviewInput(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    expected_revision: Annotated[int, Field(ge=0, le=MAX_NS)]
    decision: Decision
    reason_code: Literal["visible_example", "insufficient_evidence", "test_discard"]


class PageQuery(BaseModel):
    model_config = ConfigDict(extra="forbid")

    cursor: Annotated[str, Field(pattern=r"^(?:0|[1-9][0-9]{0,18})$")] = "0"
    limit: Annotated[int, Field(ge=1, le=100)] = 25


class AlertQuery(PageQuery):
    state: Literal["all", "pending_review"] = "all"


class ErrorResponse(BaseModel):
    schema_version: Literal[1] = 1
    kind: Literal["error"] = "error"
    code: str
    retryable: bool


class Health(BaseModel):
    schema_version: Literal[1] = 1
    kind: Literal["health"] = "health"
    status: Literal["ok"] = "ok"


class ReviewSummary(BaseModel):
    reason_code: str
    reviewed_at_ns: str


class AlertResponse(BaseModel):
    schema_version: Literal[1] = 1
    kind: Literal["alert"] = "alert"
    alert_id: TechnicalId
    event_id: TechnicalId
    source_id: TechnicalId
    session_id: TechnicalId
    event_type: Literal["generic_test"] = "generic_test"
    start_ns: str
    end_ns: str
    admitted_at_ns: str
    uncertainty: Uncertainty
    scenario_id: TechnicalId | None
    scenario_sequence: str | None
    state: AlertState
    revision: int
    review: ReviewSummary | None

    @classmethod
    def from_record(cls, record: StoredAlert) -> "AlertResponse":
        alert = record.alert
        event, review = alert.event, alert.review
        metadata = event.metadata
        return cls(
            alert_id=record.alert_id, event_id=event.event_id, source_id=event.source_id,
            session_id=event.session_id, start_ns=str(event.start_ns), end_ns=str(event.end_ns),
            admitted_at_ns=str(record.admitted_at_ns), uncertainty=event.uncertainty,
            scenario_id=metadata.scenario_id if metadata else None,
            scenario_sequence=str(metadata.sequence) if metadata else None,
            state=alert.state, revision=alert.revision,
            review=ReviewSummary(reason_code=review.reason_code, reviewed_at_ns=str(review.reviewed_at_ns))
            if review else None,
        )


class AlertPage(BaseModel):
    schema_version: Literal[1] = 1
    kind: Literal["alerts"] = "alerts"
    items: list[AlertResponse]
    next_cursor: str | None


class AuditEntry(BaseModel):
    alert_id: TechnicalId
    actor: TechnicalId
    previous_state: Literal["pending_review"]
    state: Decision
    revision: int
    reason_code: str
    reviewed_at_ns: str
    sequence: str

    @classmethod
    def from_record(cls, review: Review) -> "AuditEntry":
        return cls(
            alert_id=review.alert_id, actor=review.audit_ref, previous_state=review.previous_state,
            state=review.state, revision=review.revision, reason_code=review.reason_code,
            reviewed_at_ns=str(review.reviewed_at_ns), sequence=str(review.sequence),
        )


class AuditPage(BaseModel):
    schema_version: Literal[1] = 1
    kind: Literal["audit"] = "audit"
    items: list[AuditEntry]
    next_cursor: str | None


class DeleteResponse(BaseModel):
    schema_version: Literal[1] = 1
    kind: Literal["deletion"] = "deletion"
    events_deleted: int
    reviews_deleted: int
    verified_at_ns: str

    @classmethod
    def from_record(cls, deletion: Deletion) -> "DeleteResponse":
        return cls(
            events_deleted=deletion.events, reviews_deleted=deletion.reviews,
            verified_at_ns=str(deletion.at_ns),
        )


class ActionAlertResponse(BaseModel):
    schema_version: Literal[1] = 1
    kind: Literal["action_alert"] = "action_alert"
    alert_id: TechnicalId
    event_id: TechnicalId
    event: ActionEvent
    admitted_at_ns: str
    state: AlertState
    revision: int
    review: ReviewSummary | None

    @classmethod
    def from_record(cls, record: StoredAlert) -> "ActionAlertResponse":
        alert = record.alert
        event, review = alert.event, alert.review
        if not isinstance(event, ActionEvent):
            raise ValueError("Expected action record")
        return cls(
            alert_id=record.alert_id, event_id=event.event_id, event=event,
            admitted_at_ns=str(record.admitted_at_ns), state=alert.state, revision=alert.revision,
            review=ReviewSummary(reason_code=review.reason_code, reviewed_at_ns=str(review.reviewed_at_ns))
            if review else None,
        )


class ActionAlertPage(BaseModel):
    schema_version: Literal[1] = 1
    items: list[ActionAlertResponse]
    next_cursor: str | None
