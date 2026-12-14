"""FastAPI adapter for the versioned localhost-only synthetic service."""

import asyncio
from collections.abc import Callable, Mapping
from contextlib import asynccontextmanager, suppress
import json
import logging
import re
import time
from typing import Annotated

from fastapi import Depends, FastAPI, Path, Query, Request, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import ValidationError
from starlette.exceptions import HTTPException

from sanvic.action_events import ActionEvent, decode_action_event
from sanvic.alerts import MAX_EVENT_BYTES, MAX_NS, AlertError, ReviewRequest, decode_event, decode_message
from sanvic.synthetic_alerts import synthetic_events

from .auth import PERMISSIONS, Authenticator, Credential, Permission
from .config import Settings
from .schemas import (
    ActionAlertPage, ActionAlertResponse, AlertPage, AlertQuery, AlertResponse,
    AuditEntry, AuditPage, DeleteResponse, ErrorResponse,
    Health, PageQuery, ReviewInput,
)
from .storage import Repository, StorageError


_LOG = logging.getLogger(__name__)
_HOST = re.compile(r"(?:localhost|127\.0\.0\.1)(?::[0-9]{1,5})?", re.IGNORECASE)
_ALERT_ID = Annotated[str, Path(pattern=r"^[a-f0-9]{32}$")]
_PREFIX = "/api/v1"
_BEARER = HTTPBearer(auto_error=False, bearerFormat="Opaque")
_DOMAIN_STATUS = {
    "invalid_message": 400, "invalid_review": 400, "id_conflict": 409, "revision_conflict": 409,
    "alert_not_found": 404, "queue_full": 507, "processing_error": 503,
}
_HTTP_CODES = {
    400: "invalid_request", 401: "unauthenticated", 403: "forbidden", 404: "not_found",
    405: "method_not_allowed", 408: "request_timeout", 413: "body_too_large", 415: "unsupported_media_type",
}
_ERRORS: dict[int | str, dict[str, object]] = {
    status: {"model": ErrorResponse, "description": description}
    for status, description in (
        (400, "Invalid request"), (401, "Invalid or missing bearer credential"),
        (403, "Permission denied"), (404, "Alert not found"), (409, "Identity or revision conflict"),
        (408, "Request body deadline exceeded"),
        (413, "Request body exceeds 64 KiB"), (415, "Expected uncompressed application/json"),
        (422, "Invalid query or path parameters"), (503, "Storage or processing unavailable"),
        (507, "Storage capacity exhausted"),
    )
}
_EVENT_EXAMPLE = json.loads(next(synthetic_events(1, uncertain_every=1)))
_EVENT_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": sorted(set(_EVENT_EXAMPLE) - {"extensions"}),
    "properties": {
        **{
            key: {"const": _EVENT_EXAMPLE[key]}
            for key in ("schema_version", "kind", "taxonomy", "event_type", "confidence", "evidence_frame_indexes")
        },
        "event_id": {"type": "string", "maxLength": 64, "pattern": "^[A-Za-z0-9][A-Za-z0-9._-]*$"},
        "source_id": {"type": "string", "maxLength": 64, "pattern": "^synthetic-[A-Za-z0-9._-]+$"},
        "session_id": {"type": "string", "maxLength": 64, "pattern": "^synthetic-[A-Za-z0-9._-]+$"},
        "start_ns": {"type": "integer", "minimum": 0, "maximum": MAX_NS},
        "end_ns": {"type": "integer", "minimum": 1, "maximum": MAX_NS},
        "uncertainty": {"enum": [["none_known"], ["synthetic_uncertainty"]]},
        "extensions": {
            "type": "object", "additionalProperties": False, "required": ["sanvic.synthetic"],
            "properties": {
                "sanvic.synthetic": {
                    "type": "object", "additionalProperties": False, "required": ["scenario_id", "sequence"],
                    "properties": {
                        "scenario_id": {
                            "type": "string", "maxLength": 64, "pattern": "^[A-Za-z0-9][A-Za-z0-9._-]*$",
                        },
                        "sequence": {"type": "integer", "minimum": 0, "maximum": MAX_NS},
                    },
                },
            },
        },
    },
}


def _request_body(schema: dict, example: dict) -> dict:
    return {"requestBody": {"required": True, "content": {
        "application/json": {"schema": schema, "example": example},
    }}}


def _error(
    status: int, code: str, *, retryable: bool = False, headers: Mapping[str, str] | None = None,
) -> JSONResponse:
    return JSONResponse(ErrorResponse(code=code, retryable=retryable).model_dump(), status, headers)


class _SanvicAPI(FastAPI):
    def openapi(self) -> dict:
        specification = super().openapi()
        # FastAPI drops nested nulls and rounds int64 bounds in arbitrary examples.
        specification["paths"][f"{_PREFIX}/events"]["post"].update(_request_body(_EVENT_SCHEMA, _EVENT_EXAMPLE))
        return specification


async def _read_json_body(request: Request) -> bytes:
    if any(len(request.headers.getlist(key)) > 1 for key in ("content-type", "content-encoding", "content-length")):
        raise HTTPException(400)
    content_type = request.headers.get("content-type", "").partition(";")[0].strip().lower()
    if content_type != "application/json" or request.headers.get("content-encoding", "identity") != "identity":
        raise HTTPException(415)
    declared_length = request.headers.get("content-length")
    if declared_length is not None:
        if not re.fullmatch(r"[0-9]{1,19}", declared_length):
            raise HTTPException(400)
        if int(declared_length) > MAX_EVENT_BYTES:
            raise HTTPException(413)
    body = bytearray()
    async for chunk in request.stream():
        if len(chunk) > MAX_EVENT_BYTES - len(body):
            raise HTTPException(413)
        body.extend(chunk)
    if declared_length is not None and len(body) != int(declared_length):
        raise HTTPException(400)
    return bytes(body)


async def _json_body(request: Request) -> bytes:
    try:
        return await asyncio.wait_for(_read_json_body(request), timeout=5)
    except asyncio.TimeoutError:
        raise HTTPException(408) from None


def _cursor(request: Request, page: PageQuery) -> int:
    keys = request.query_params.keys()
    if any(len(request.query_params.getlist(key)) != 1 for key in keys) or int(page.cursor) > MAX_NS:
        raise HTTPException(422)
    return int(page.cursor)


def create_app(settings: Settings, *, clock_ns: Callable[[], int] = time.time_ns) -> FastAPI:
    """Build the app without opening a socket. ASGI lifespan initializes the store."""
    auth = Authenticator(settings.credentials_path)
    repo = Repository(settings, clock_ns=clock_ns)

    async def sweep() -> None:
        while True:
            await asyncio.sleep(settings.sweep_seconds)
            try:
                await run_in_threadpool(repo.purge_expired)
            except (StorageError, AlertError):
                _LOG.warning("Synthetic retention sweep could not complete")

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        await run_in_threadpool(repo.initialize)
        if not settings.synthetic_maintenance:
            await run_in_threadpool(repo.purge_expired)
        task = asyncio.create_task(sweep())
        try:
            yield
        finally:
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task

    app = _SanvicAPI(
        title="Sanvic · Synthetic review API", version="1.0.0", lifespan=lifespan,
        openapi_url=f"{_PREFIX}/openapi.json", docs_url=None, redoc_url=None,
        redirect_slashes=False,
    )

    @app.middleware("http")
    async def local_host(request: Request, call_next):
        hosts = request.headers.getlist("host")
        if len(hosts) != 1 or not _HOST.fullmatch(hosts[0]):
            return _error(400, "invalid_host")
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.exception_handler(AlertError)
    async def domain_error(_: Request, error: AlertError) -> JSONResponse:
        return _error(
            _DOMAIN_STATUS[error.code], error.code,
            retryable=error.retryable or error.code == "queue_full",
        )

    @app.exception_handler(StorageError)
    async def storage_error(_: Request, error: StorageError) -> JSONResponse:
        status = 507 if error.code == "storage_full" else 503
        return _error(status, error.code, retryable=True)

    @app.exception_handler(HTTPException)
    async def http_error(_: Request, error: HTTPException) -> JSONResponse:
        return _error(error.status_code, _HTTP_CODES.get(error.status_code, "invalid_request"), headers=error.headers)

    @app.exception_handler(RequestValidationError)
    async def validation_error(_: Request, __: RequestValidationError) -> JSONResponse:
        return _error(422, "invalid_request")

    def require(permission: Permission):
        def dependency(
            request: Request,
            bearer: Annotated[HTTPAuthorizationCredentials | None, Depends(_BEARER)],
        ) -> Credential:
            if bearer is None or len(request.headers.getlist("authorization")) != 1:
                raise HTTPException(401, headers={"WWW-Authenticate": "Bearer"})
            credential = auth.authenticate(bearer.credentials)
            if credential is None:
                raise HTTPException(401, headers={"WWW-Authenticate": "Bearer"})
            if permission not in PERMISSIONS[credential.role]:
                raise HTTPException(403)
            return credential
        return dependency

    @app.get(f"{_PREFIX}/health", responses={503: _ERRORS[503]})
    def health() -> Health:
        repo.healthy()
        return Health()

    @app.post(
        f"{_PREFIX}/events", status_code=201, dependencies=[Depends(require("ingest"))],
        responses={200: {"model": AlertResponse, "description": "Equivalent replay"}, **_ERRORS},
    )
    async def submit(request: Request, response: Response) -> AlertResponse:
        event = decode_event(await _json_body(request))
        record, created = await run_in_threadpool(repo.submit, event)
        if not created:
            response.status_code = 200
        return AlertResponse.from_record(record)

    @app.get(f"{_PREFIX}/alerts", dependencies=[Depends(require("read"))], responses=_ERRORS)
    def alerts(request: Request, page: Annotated[AlertQuery, Query()]) -> AlertPage:
        items = repo.list_alerts(_cursor(request, page), page.limit + 1, pending_only=page.state == "pending_review")
        rows = items[:page.limit]
        return AlertPage(
            items=[AlertResponse.from_record(row) for row in rows],
            next_cursor=str(rows[-1].sequence) if len(items) > page.limit else None,
        )

    @app.get(f"{_PREFIX}/alerts/{{alert_id}}", dependencies=[Depends(require("read"))], responses=_ERRORS)
    def alert(alert_id: _ALERT_ID) -> AlertResponse:
        return AlertResponse.from_record(repo.get(alert_id))

    @app.post(
        f"{_PREFIX}/alerts/{{alert_id}}/review", responses=_ERRORS,
        openapi_extra=_request_body(ReviewInput.model_json_schema(), {
            "expected_revision": 0, "decision": "confirmed_observation", "reason_code": "visible_example",
        }),
    )
    async def review(
        alert_id: _ALERT_ID,
        request: Request,
        credential: Annotated[Credential, Depends(require("review"))],
    ) -> AlertResponse:
        try:
            body = ReviewInput.model_validate(decode_message(await _json_body(request)))
        except (ValidationError, AlertError):
            raise AlertError("invalid_review") from None
        command = ReviewRequest(
            alert_id, body.expected_revision, body.decision, credential.principal, body.reason_code,
        )
        return AlertResponse.from_record(await run_in_threadpool(repo.review, command))

    if settings.action_contexts:
        contexts = dict(settings.action_contexts)

        @app.post(
            f"{_PREFIX}/action-events", status_code=201, dependencies=[Depends(require("ingest"))],
            responses={200: {"model": ActionAlertResponse, "description": "Equivalent replay"}, **_ERRORS},
            openapi_extra={"requestBody": {"required": True, "content": {
                "application/json": {"schema": ActionEvent.model_json_schema()},
            }}},
        )
        async def submit_action(request: Request, response: Response) -> ActionAlertResponse:
            event = decode_action_event(await _json_body(request))
            if contexts.get(event.clip_id) != event.context_id:
                raise HTTPException(403)
            record, created = await run_in_threadpool(repo.submit, event)
            if not created:
                response.status_code = 200
            return ActionAlertResponse.from_record(record)

        @app.get(f"{_PREFIX}/action-alerts", dependencies=[Depends(require("read"))], responses=_ERRORS)
        def action_alerts(request: Request, page: Annotated[AlertQuery, Query()]) -> ActionAlertPage:
            items = repo.list_alerts(
                _cursor(request, page), page.limit + 1, pending_only=page.state == "pending_review", actions=True,
            )
            rows = items[:page.limit]
            return ActionAlertPage(
                items=[ActionAlertResponse.from_record(row) for row in rows],
                next_cursor=str(rows[-1].sequence) if len(items) > page.limit else None,
            )

        @app.get(f"{_PREFIX}/action-alerts/{{alert_id}}", dependencies=[Depends(require("read"))], responses=_ERRORS)
        def action_alert(alert_id: _ALERT_ID) -> ActionAlertResponse:
            return ActionAlertResponse.from_record(repo.get(alert_id, actions=True))

        @app.post(
            f"{_PREFIX}/action-alerts/{{alert_id}}/review", responses=_ERRORS,
            openapi_extra=_request_body(ReviewInput.model_json_schema(), {
                "expected_revision": 0, "decision": "confirmed_observation", "reason_code": "visible_example",
            }),
        )
        async def review_action(
            alert_id: _ALERT_ID,
            request: Request,
            credential: Annotated[Credential, Depends(require("review"))],
        ) -> ActionAlertResponse:
            try:
                body = ReviewInput.model_validate(decode_message(await _json_body(request)))
            except (ValidationError, AlertError):
                raise AlertError("invalid_review") from None
            command = ReviewRequest(
                alert_id, body.expected_revision, body.decision, credential.principal, body.reason_code,
            )
            return ActionAlertResponse.from_record(await run_in_threadpool(repo.review, command, actions=True))

    @app.get(f"{_PREFIX}/audit", dependencies=[Depends(require("audit"))], responses=_ERRORS)
    def audit(request: Request, page: Annotated[PageQuery, Query()]) -> AuditPage:
        items = repo.audit(_cursor(request, page), page.limit + 1)
        rows = items[:page.limit]
        return AuditPage(
            items=[AuditEntry.from_record(row) for row in rows],
            next_cursor=str(rows[-1].sequence) if len(items) > page.limit else None,
        )

    @app.post(f"{_PREFIX}/retention/purge", dependencies=[Depends(require("erase"))], responses=_ERRORS)
    def purge() -> DeleteResponse:
        return DeleteResponse.from_record(repo.purge_expired())

    @app.delete(f"{_PREFIX}/alerts/{{alert_id}}", dependencies=[Depends(require("erase"))], responses=_ERRORS)
    def delete(alert_id: _ALERT_ID) -> DeleteResponse:
        return DeleteResponse.from_record(repo.delete(alert_id))

    return app
