"""W01-W13 Jinja2 page routes for the local sales loop (T10/T13/T14 frontend slices)."""

import logging
import re
from pathlib import Path
from typing import Any
from uuid import uuid4

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from sqlalchemy import Connection
from sqlalchemy.exc import SQLAlchemyError

from pilot.adapters.artifact_store import ArtifactStore
from pilot.api.identity import Identity
from pilot.application import delivery as delivery_service
from pilot.application import opportunities as opportunity_service
from pilot.application import quoting as quote_service
from pilot.application import requirements as requirement_service
from pilot.application import reviews as review_service
from pilot.application.context import Member
from pilot.application.errors import (
    Problem,
    forbidden,
    invalid_request,
    not_found,
    unavailable,
)
from pilot.config import Settings
from pilot.web import forms, rendering
from pilot.web.security import (
    AuthResult,
    authenticate_request,
    csrf_matches,
    resolve_csrf,
    validate_idempotency_key,
    web_transaction,
)

router = APIRouter(prefix="/web", tags=["页面"])

_STATIC_DIR = Path(__file__).resolve().parent / "static"
_STATIC_TYPES: dict[str, str] = {
    "app.css": "text/css; charset=utf-8",
    "app.js": "application/javascript; charset=utf-8",
}
_LOGGER = logging.getLogger(__name__)


def _internal_error() -> Problem:
    return Problem(500, "internal_error", "请求处理失败，请稍后重试。")


def _log_unexpected(exc: Exception) -> None:
    # Log only the exception type: no request values, SQL, tokens or file paths.
    _LOGGER.error("web failure type=%s", type(exc).__name__)


def _parse_int_query(raw: str | None, field: str, minimum: int, maximum: int, default: int) -> int:
    if raw is None:
        return default
    if not re.fullmatch(r"-?[0-9]+", raw):
        raise invalid_request((field,))
    value = int(raw)
    if value < minimum or value > maximum:
        raise invalid_request((field,))
    return value


def _pagination(request: Request) -> tuple[int, int]:
    limit = _parse_int_query(request.query_params.get("limit"), "limit", 1, 100, 20)
    offset = _parse_int_query(request.query_params.get("offset"), "offset", 0, 1_000_000, 0)
    return limit, offset


def _account_filter(request: Request) -> str | None:
    raw = request.query_params.get("account_id")
    if raw is None:
        return None
    if not re.fullmatch(r"[^\x00-\x1f]{1,128}", raw):
        raise invalid_request(("account_id",))
    return raw


def _minimal_opportunity(row: Any) -> dict[str, Any]:
    return {
        "id": str(row["id"]),
        "title": str(row["title"]),
        "account_id": str(row["account_id"]),
        "status": str(row["status"]),
    }


def _form_state(requirement: dict[str, Any] | None) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    if requirement is None:
        return forms.empty_requirement_fields(), []
    fields_raw = requirement.get("fields")
    fields: dict[str, Any] = {
        key: fields_raw.get(key) if isinstance(fields_raw, dict) else None
        for key in forms.REQUIREMENT_FIELD_KEYS
    }
    refs_raw = requirement.get("source_refs")
    source_refs: list[dict[str, Any]] = []
    if isinstance(refs_raw, list):
        for ref in refs_raw:
            if isinstance(ref, dict):
                source_refs.append({str(key): value for key, value in ref.items()})
    return fields, source_refs


def _requirement_etag(requirement: dict[str, Any] | None) -> str:
    if requirement is None:
        return '"0"'
    return f'"{requirement["revision"]}"'


def _new_context(
    request: Request,
    actor: Member | None,
    csrf_token: str,
    *,
    form: dict[str, str],
    errors: dict[str, Any] | None,
) -> dict[str, Any]:
    return rendering.page_context(
        request,
        actor,
        csrf_token,
        active="opportunity_new",
        errors=errors,
        form=form,
        idempotency_key=uuid4().hex,
    )


def _edit_context(
    request: Request,
    actor: Member | None,
    csrf_token: str,
    *,
    opportunity: dict[str, Any],
    message: dict[str, Any] | None,
    requirement: dict[str, Any] | None,
    fields: dict[str, Any],
    source_refs: list[dict[str, Any]],
    intent: str,
    etag: str,
    errors: dict[str, Any] | None,
) -> dict[str, Any]:
    return rendering.page_context(
        request,
        actor,
        csrf_token,
        active="opportunities",
        errors=errors,
        opportunity=opportunity,
        message=message,
        requirement=requirement,
        form={"fields": fields, "source_refs": source_refs, "intent": intent},
        etag=etag,
        idempotency_key=uuid4().hex,
    )


def _render_edit_page(
    request: Request,
    actor: Member | None,
    csrf_token: str,
    csrf_is_new: bool,
    *,
    opportunity: dict[str, Any],
    message: dict[str, Any] | None,
    requirement: dict[str, Any] | None,
    fields: dict[str, Any],
    source_refs: list[dict[str, Any]],
    intent: str,
    etag: str,
    errors: dict[str, Any] | None,
    status_code: int = 200,
) -> HTMLResponse:
    context = _edit_context(
        request,
        actor,
        csrf_token,
        opportunity=opportunity,
        message=message,
        requirement=requirement,
        fields=fields,
        source_refs=source_refs,
        intent=intent,
        etag=etag,
        errors=errors,
    )
    return rendering.render_page(
        "requirements/edit.html",
        context,
        status_code=status_code,
        csrf_cookie=csrf_token if csrf_is_new else None,
    )


def _load_owned_requirement_data(
    request: Request, identity: Identity, opportunity_id: str
) -> tuple[Member, dict[str, Any], dict[str, Any] | None, dict[str, Any] | None]:
    with web_transaction(request, identity) as (conn, actor):
        row = opportunity_service.require_owned_opportunity(conn, actor, opportunity_id)
        opportunity = _minimal_opportunity(row)
        message = opportunity_service.latest_message(conn, actor, opportunity_id)
        requirement = requirement_service.find_latest_requirement(conn, actor, opportunity_id)
        return actor, opportunity, message, requirement


def _review_status_filter(request: Request) -> str:
    raw = request.query_params.get("status")
    if raw is None:
        return "PENDING"
    if raw not in forms.REVIEW_STATUS_FILTERS:
        raise invalid_request(("status",))
    return raw


def _decision_form(
    task: dict[str, Any],
    *,
    decision: str = "",
    reason: str = "",
    idempotency_key: str | None = None,
) -> dict[str, Any]:
    """Hidden-field state for the W10 decision form; a fresh key on every render."""
    round_info = task.get("round")
    round_no = int(round_info["round_no"]) if round_info else 0
    content_hash = str(round_info["content_hash"]) if round_info else ""
    return {
        "idempotency_key": idempotency_key if idempotency_key else uuid4().hex,
        "round_no": round_no,
        "content_hash": content_hash,
        "decision": decision,
        "reason": reason,
    }


def _review_detail_context(
    request: Request,
    actor: Member | None,
    csrf_token: str,
    *,
    task: dict[str, Any],
    decision_form: dict[str, Any],
    errors: dict[str, Any] | None,
) -> dict[str, Any]:
    return rendering.page_context(
        request,
        actor,
        csrf_token,
        active="review_tasks",
        errors=errors,
        task=task,
        snapshot=task.get("snapshot"),
        can_decide=bool(task.get("can_decide")),
        decision_form=decision_form,
    )


def _render_review_detail(
    request: Request,
    actor: Member | None,
    csrf_token: str,
    csrf_is_new: bool,
    *,
    task: dict[str, Any],
    decision_form: dict[str, Any],
    errors: dict[str, Any] | None,
    status_code: int = 200,
) -> HTMLResponse:
    context = _review_detail_context(
        request, actor, csrf_token, task=task, decision_form=decision_form, errors=errors
    )
    return rendering.render_page(
        "reviews/detail.html",
        context,
        status_code=status_code,
        csrf_cookie=csrf_token if csrf_is_new else None,
    )


def _static_response(name: str) -> Response:
    content = (_STATIC_DIR / name).read_text(encoding="utf-8")
    return Response(
        content=content,
        media_type=_STATIC_TYPES[name],
        headers={"Cache-Control": "no-cache", "X-Content-Type-Options": "nosniff"},
    )


@router.get("/static/app.css")
def static_css() -> Response:
    return _static_response("app.css")


@router.get("/static/app.js")
def static_js() -> Response:
    return _static_response("app.js")


@router.get("/opportunities")
def opportunities_page(request: Request) -> Response:
    csrf_token, csrf_is_new = resolve_csrf(request)
    actor: Member | None = None
    try:
        auth: AuthResult = authenticate_request(request)
        limit, offset = _pagination(request)
        account_id = _account_filter(request)
        with web_transaction(request, auth.identity) as (conn, current):
            actor = current
            items = opportunity_service.list_visible(
                conn, current, limit, offset, account_id=account_id
            )
        context = rendering.page_context(
            request,
            actor,
            csrf_token,
            active="opportunities",
            opportunities=items,
            filters={"account_id": account_id},
            pagination={"limit": limit, "offset": offset},
            is_history=False,
        )
        return rendering.render_page(
            "opportunities/list.html",
            context,
            csrf_cookie=csrf_token if csrf_is_new else None,
        )
    except Problem as exc:
        return rendering.render_error(request, exc, actor=actor)
    except SQLAlchemyError:
        return rendering.render_error(request, unavailable(), actor=actor)
    except Exception as exc:
        _log_unexpected(exc)
        return rendering.render_error(request, _internal_error(), actor=actor)


@router.get("/opportunities/new")
def new_opportunity_page(request: Request) -> Response:
    csrf_token, csrf_is_new = resolve_csrf(request)
    actor: Member | None = None
    try:
        auth = authenticate_request(request)
        with web_transaction(request, auth.identity) as (_, current):
            actor = current
            if current.role != "sales":
                raise forbidden()
        context = _new_context(
            request,
            actor,
            csrf_token,
            form=forms.empty_new_form(),
            errors=None,
        )
        return rendering.render_page(
            "opportunities/new.html",
            context,
            csrf_cookie=csrf_token if csrf_is_new else None,
        )
    except Problem as exc:
        return rendering.render_error(request, exc, actor=actor)
    except SQLAlchemyError:
        return rendering.render_error(request, unavailable(), actor=actor)
    except Exception as exc:
        _log_unexpected(exc)
        return rendering.render_error(request, _internal_error(), actor=actor)


@router.post("/opportunities")
async def create_opportunity_submit(request: Request) -> Response:
    csrf_token, csrf_is_new = resolve_csrf(request)
    try:
        auth = authenticate_request(request)
    except Problem as exc:
        return rendering.render_error(request, exc, actor=None)
    try:
        params = await forms.read_form(request)
    except Problem as exc:
        return rendering.render_error(request, exc, actor=None)
    if not auth.used_bearer and not csrf_matches(request, forms.first_value(params, "csrf_token")):
        return rendering.render_error(request, forbidden(), actor=None)

    form = forms.parse_new_opportunity_form(params)
    key_text = forms.first_value(params, "idempotency_key")
    actor: Member | None = None
    try:
        with web_transaction(request, auth.identity) as (conn, current):
            actor = current
            if current.role != "sales":
                raise forbidden()
            key = validate_idempotency_key(key_text)
            if key is None:
                raise invalid_request(("idempotency_key",))
            payload = {
                "account_id": form["account_id"],
                "title": form["title"],
                "budget_incl_tax": form["budget_incl_tax"],
                "currency": form["currency"],
                "raw_request": form["raw_request"] if form["raw_request"].strip() else None,
                "message_id": form["message_id"] if form["message_id"].strip() else None,
            }
            created = opportunity_service.create_opportunity(
                conn, current, key, request.state.trace_id, payload=payload
            )
        return RedirectResponse(url=f"/web/opportunities/{created['id']}", status_code=303)
    except Problem as exc:
        if exc.status in {404, 409, 422} and actor is not None:
            context = _new_context(
                request,
                actor,
                csrf_token,
                form=form,
                errors=rendering.error_context(exc),
            )
            return rendering.render_page(
                "opportunities/new.html",
                context,
                status_code=exc.status,
                csrf_cookie=csrf_token if csrf_is_new else None,
            )
        return rendering.render_error(request, exc, actor=actor)
    except SQLAlchemyError:
        return rendering.render_error(request, unavailable(), actor=actor)
    except Exception as exc:
        _log_unexpected(exc)
        return rendering.render_error(request, _internal_error(), actor=actor)


@router.get("/accounts/{account_id}/opportunities")
def account_history_page(request: Request, account_id: str) -> Response:
    csrf_token, csrf_is_new = resolve_csrf(request)
    actor: Member | None = None
    try:
        auth = authenticate_request(request)
        limit, offset = _pagination(request)
        with web_transaction(request, auth.identity) as (conn, current):
            actor = current
            listing = opportunity_service.list_for_account(conn, current, account_id, limit, offset)
            account = opportunity_service.account_if_visible(conn, current, account_id)
        if account is None:
            account = {"id": account_id, "name": ""}
        context = rendering.page_context(
            request,
            actor,
            csrf_token,
            active="opportunities",
            account=account,
            opportunities=listing["items"],
            filters={"account_id": account_id},
            pagination={"limit": listing["limit"], "offset": listing["offset"]},
            is_history=True,
        )
        return rendering.render_page(
            "opportunities/history.html",
            context,
            csrf_cookie=csrf_token if csrf_is_new else None,
        )
    except Problem as exc:
        return rendering.render_error(request, exc, actor=actor)
    except SQLAlchemyError:
        return rendering.render_error(request, unavailable(), actor=actor)
    except Exception as exc:
        _log_unexpected(exc)
        return rendering.render_error(request, _internal_error(), actor=actor)


def _extended_quote_summary(
    conn: Connection, current: Member, request: Request, opportunity_id: str
) -> dict[str, Any] | None:
    """Latest quote summary plus the T13 review entry fields (hash/blockers/progress).

    Built from the frozen ``latest_quote_summary`` plus the ``get_quote`` use case
    so the sales owner sees the same data the /v1 endpoint returns; every rule and
    lazy-expiry trigger stays inside the application layer.
    """
    summary = opportunity_service.latest_quote_summary(conn, current, opportunity_id)
    if summary is None:
        return None
    detail = quote_service.get_quote(
        conn, current, str(summary["quote_id"]), trace_id=request.state.trace_id
    )
    body = detail.body
    return {
        **summary,
        "content_hash": str(body["content_hash"]),
        "blockers": list(body["blockers"]),
        "row_version": int(body["row_version"]),
        "required_roles": list(body["required_roles"]),
        "review_progress": body["review_progress"],
    }


def _opportunity_page_data(
    conn: Connection, current: Member, request: Request, opportunity_id: str
) -> tuple[dict[str, Any], dict[str, Any] | None, dict[str, Any] | None, dict[str, str | None]]:
    """W04 context pieces shared by the detail page and the submit-review error path."""
    opportunity = opportunity_service.fetch_one(conn, current, opportunity_id)
    latest_requirement: dict[str, Any] | None = None
    quote_summary: dict[str, Any] | None = None
    if current.role == "sales" and opportunity["owner_id"] == current.user_id:
        latest_requirement = requirement_service.find_latest_requirement(
            conn, current, opportunity_id
        )
        quote_summary = _extended_quote_summary(conn, current, request, opportunity_id)
    canonical_id = str(opportunity["id"])
    links: dict[str, str | None] = {
        "requirements": f"/web/opportunities/{canonical_id}/requirements",
        "reviews": "/web/review-tasks",
        "delivery": (
            f"/web/quotes/{quote_summary['quote_id']}/delivery" if quote_summary else None
        ),
        "new_opportunity": "/web/opportunities/new",
    }
    return opportunity, latest_requirement, quote_summary, links


@router.get("/opportunities/{opportunity_id}")
def opportunity_detail_page(request: Request, opportunity_id: str) -> Response:
    csrf_token, csrf_is_new = resolve_csrf(request)
    actor: Member | None = None
    try:
        auth = authenticate_request(request)
        with web_transaction(request, auth.identity) as (conn, current):
            actor = current
            opportunity, latest_requirement, quote_summary, links = _opportunity_page_data(
                conn, current, request, opportunity_id
            )
        context = rendering.page_context(
            request,
            actor,
            csrf_token,
            active="opportunities",
            opportunity=opportunity,
            latest_requirement=latest_requirement,
            quote_summary=quote_summary,
            links=links,
            idempotency_key=uuid4().hex,
        )
        return rendering.render_page(
            "opportunities/detail.html",
            context,
            csrf_cookie=csrf_token if csrf_is_new else None,
        )
    except Problem as exc:
        return rendering.render_error(request, exc, actor=actor)
    except SQLAlchemyError:
        return rendering.render_error(request, unavailable(), actor=actor)
    except Exception as exc:
        _log_unexpected(exc)
        return rendering.render_error(request, _internal_error(), actor=actor)


@router.get("/opportunities/{opportunity_id}/requirements")
def requirement_page(request: Request, opportunity_id: str) -> Response:
    csrf_token, csrf_is_new = resolve_csrf(request)
    actor: Member | None = None
    try:
        auth = authenticate_request(request)
        actor, opportunity, message, requirement = _load_owned_requirement_data(
            request, auth.identity, opportunity_id
        )
        fields, source_refs = _form_state(requirement)
        context = _edit_context(
            request,
            actor,
            csrf_token,
            opportunity=opportunity,
            message=message,
            requirement=requirement,
            fields=fields,
            source_refs=source_refs,
            intent="confirm",
            etag=_requirement_etag(requirement),
            errors=None,
        )
        return rendering.render_page(
            "requirements/edit.html",
            context,
            csrf_cookie=csrf_token if csrf_is_new else None,
        )
    except Problem as exc:
        return rendering.render_error(request, exc, actor=actor)
    except SQLAlchemyError:
        return rendering.render_error(request, unavailable(), actor=actor)
    except Exception as exc:
        _log_unexpected(exc)
        return rendering.render_error(request, _internal_error(), actor=actor)


@router.post("/opportunities/{opportunity_id}/requirements")
async def submit_requirement(request: Request, opportunity_id: str) -> Response:
    csrf_token, csrf_is_new = resolve_csrf(request)
    try:
        auth = authenticate_request(request)
    except Problem as exc:
        return rendering.render_error(request, exc, actor=None)
    try:
        params = await forms.read_form(request)
    except Problem as exc:
        return rendering.render_error(request, exc, actor=None)
    if not auth.used_bearer and not csrf_matches(request, forms.first_value(params, "csrf_token")):
        return rendering.render_error(request, forbidden(), actor=None)

    fields, source_refs, intent_raw = forms.parse_requirement_form(params)
    key_text = forms.first_value(params, "idempotency_key")
    if_match = forms.first_value(params, "if_match")
    actor: Member | None = None
    opportunity_ctx: dict[str, Any] = {
        "id": opportunity_id,
        "title": "",
        "account_id": "",
        "status": "",
    }
    message_ctx: dict[str, Any] | None = None
    try:
        with web_transaction(request, auth.identity) as (conn, current):
            actor = current
            row = opportunity_service.require_owned_opportunity(conn, current, opportunity_id)
            opportunity_ctx = _minimal_opportunity(row)
            message_ctx = opportunity_service.latest_message(conn, current, opportunity_id)
            key = validate_idempotency_key(key_text)
            if key is None:
                raise invalid_request(("idempotency_key",))
            if intent_raw not in {"save_draft", "confirm"}:
                raise invalid_request(("intent",))
            payload: dict[str, Any] = {"fields": fields, "source_refs": source_refs}
            if intent_raw == "save_draft":
                result = requirement_service.save_draft(
                    conn,
                    current,
                    opportunity_id,
                    payload=payload,
                    idempotency_key=key,
                    if_match=if_match,
                    trace_id=request.state.trace_id,
                )
            else:
                result = requirement_service.confirm_requirement(
                    conn,
                    current,
                    opportunity_id,
                    payload={**payload, "confirm": True},
                    idempotency_key=key,
                    if_match=if_match,
                    trace_id=request.state.trace_id,
                )
        if intent_raw == "confirm" and result.body["status"] == "CONFIRMED":
            return RedirectResponse(
                url=f"/web/opportunities/{opportunity_id}/requirements?flash=confirmed",
                status_code=303,
            )
        if intent_raw == "save_draft":
            return RedirectResponse(
                url=f"/web/opportunities/{opportunity_id}/requirements?flash=draft_saved",
                status_code=303,
            )
        # E03 missing required fields is a successful 200 DRAFT outcome (C03).
        result_fields, result_refs = _form_state(result.body)
        return _render_edit_page(
            request,
            actor,
            csrf_token,
            csrf_is_new,
            opportunity=opportunity_ctx,
            message=message_ctx,
            requirement=result.body,
            fields=result_fields,
            source_refs=result_refs,
            intent="confirm",
            etag=result.etag,
            errors=None,
        )
    except Problem as exc:
        if exc.status in {409, 412, 422}:
            try:
                _actor, opportunity_ctx, message_ctx, latest = _load_owned_requirement_data(
                    request, auth.identity, opportunity_id
                )
            except Problem as reload_exc:
                return rendering.render_error(request, reload_exc, actor=actor)
            except SQLAlchemyError:
                return rendering.render_error(request, unavailable(), actor=actor)
            return _render_edit_page(
                request,
                actor,
                csrf_token,
                csrf_is_new,
                opportunity=opportunity_ctx,
                message=message_ctx,
                requirement=latest,
                fields=fields,
                source_refs=source_refs,
                intent=intent_raw if intent_raw in {"save_draft", "confirm"} else "confirm",
                etag=_requirement_etag(latest),
                errors=rendering.error_context(exc),
                status_code=exc.status,
            )
        return rendering.render_error(request, exc, actor=actor)
    except SQLAlchemyError:
        return rendering.render_error(request, unavailable(), actor=actor)
    except Exception as exc:
        _log_unexpected(exc)
        return rendering.render_error(request, _internal_error(), actor=actor)


@router.get("/review-tasks")
def review_tasks_page(request: Request) -> Response:
    """W08: the assigned reviewer's local todo list (technical/finance only)."""
    csrf_token, csrf_is_new = resolve_csrf(request)
    actor: Member | None = None
    try:
        auth = authenticate_request(request)
        limit, offset = _pagination(request)
        status = _review_status_filter(request)
        with web_transaction(request, auth.identity) as (conn, current):
            actor = current
            listing = review_service.list_review_tasks(
                conn,
                current,
                status=status,
                limit=limit,
                offset=offset,
                trace_id=request.state.trace_id,
            )
        context = rendering.page_context(
            request,
            actor,
            csrf_token,
            active="review_tasks",
            tasks=listing["items"],
            filters={"status": status},
            pagination={"limit": int(listing["limit"]), "offset": int(listing["offset"])},
            is_technical_or_finance=True,
        )
        return rendering.render_page(
            "reviews/list.html",
            context,
            csrf_cookie=csrf_token if csrf_is_new else None,
        )
    except Problem as exc:
        return rendering.render_error(request, exc, actor=actor, back_url="/web/review-tasks")
    except SQLAlchemyError:
        return rendering.render_error(
            request, unavailable(), actor=actor, back_url="/web/review-tasks"
        )
    except Exception as exc:
        _log_unexpected(exc)
        return rendering.render_error(
            request, _internal_error(), actor=actor, back_url="/web/review-tasks"
        )


@router.get("/review-tasks/{task_id}")
def review_task_page(request: Request, task_id: str) -> Response:
    """W09: assignee-only detail with the role-cropped snapshot and decision form."""
    csrf_token, csrf_is_new = resolve_csrf(request)
    actor: Member | None = None
    try:
        auth = authenticate_request(request)
        with web_transaction(request, auth.identity) as (conn, current):
            actor = current
            task = review_service.read_review_task(
                conn, current, task_id, trace_id=request.state.trace_id
            )
        return _render_review_detail(
            request,
            actor,
            csrf_token,
            csrf_is_new,
            task=task,
            decision_form=_decision_form(task),
            errors=None,
        )
    except Problem as exc:
        return rendering.render_error(request, exc, actor=actor, back_url="/web/review-tasks")
    except SQLAlchemyError:
        return rendering.render_error(
            request, unavailable(), actor=actor, back_url="/web/review-tasks"
        )
    except Exception as exc:
        _log_unexpected(exc)
        return rendering.render_error(
            request, _internal_error(), actor=actor, back_url="/web/review-tasks"
        )


def _rerender_decision_page(
    request: Request,
    auth: AuthResult,
    csrf_token: str,
    csrf_is_new: bool,
    task_id: str,
    *,
    decision: str,
    reason: str,
    errors: dict[str, Any],
    status_code: int,
) -> Response:
    """Reload the task and re-render W09 with the error, echoed input and a fresh key."""
    actor: Member | None = None
    try:
        with web_transaction(request, auth.identity) as (conn, current):
            actor = current
            task = review_service.read_review_task(
                conn, current, task_id, trace_id=request.state.trace_id
            )
    except Problem as reload_exc:
        return rendering.render_error(
            request, reload_exc, actor=actor, back_url="/web/review-tasks"
        )
    except SQLAlchemyError:
        return rendering.render_error(
            request, unavailable(), actor=actor, back_url="/web/review-tasks"
        )
    return _render_review_detail(
        request,
        actor,
        csrf_token,
        csrf_is_new,
        task=task,
        decision_form=_decision_form(task, decision=decision, reason=reason),
        errors=errors,
        status_code=status_code,
    )


@router.post("/review-tasks/{task_id}/decisions")
async def review_decision_submit(request: Request, task_id: str) -> Response:
    """W10: record the assignee's approve/reject decision through the E08 use case."""
    csrf_token, csrf_is_new = resolve_csrf(request)
    try:
        auth = authenticate_request(request)
    except Problem as exc:
        return rendering.render_error(request, exc, actor=None, back_url="/web/review-tasks")
    try:
        params = await forms.read_form(request)
    except Problem as exc:
        return rendering.render_error(request, exc, actor=None, back_url="/web/review-tasks")
    if not auth.used_bearer and not csrf_matches(request, forms.first_value(params, "csrf_token")):
        return rendering.render_error(
            request, forbidden(), actor=None, back_url="/web/review-tasks"
        )

    decision = ""
    reason = ""
    actor: Member | None = None
    try:
        form = forms.parse_decision_form(params)
        decision = str(form["decision"])
        reason = str(form["reason"])
        key_text = forms.first_value(params, "idempotency_key")
        with web_transaction(request, auth.identity) as (conn, current):
            actor = current
            key = validate_idempotency_key(key_text)
            if key is None:
                raise invalid_request(("idempotency_key",))
            result = review_service.record_decision(
                conn,
                current,
                task_id,
                payload={
                    "round_no": form["round_no"],
                    "content_hash": form["content_hash"],
                    "decision": decision,
                    "reason": reason.strip() or None,
                },
                idempotency_key=key,
                trace_id=request.state.trace_id,
            )
        verdict = str(result.body.get("decision", {}).get("verdict", ""))
        token = "decision_approved" if verdict == "APPROVE" else "decision_rejected"
        return RedirectResponse(
            url=f"/web/review-tasks?status=PENDING&flash={token}",
            status_code=303,
        )
    except Problem as exc:
        if exc.status in {403, 409, 412, 422}:
            return _rerender_decision_page(
                request,
                auth,
                csrf_token,
                csrf_is_new,
                task_id,
                decision=decision,
                reason=reason,
                errors=rendering.error_context(exc),
                status_code=exc.status,
            )
        return rendering.render_error(request, exc, actor=actor, back_url="/web/review-tasks")
    except SQLAlchemyError:
        return rendering.render_error(
            request, unavailable(), actor=actor, back_url="/web/review-tasks"
        )
    except Exception as exc:
        _log_unexpected(exc)
        return rendering.render_error(
            request, _internal_error(), actor=actor, back_url="/web/review-tasks"
        )


def _rerender_opportunity_submit_error(
    request: Request,
    auth: AuthResult,
    csrf_token: str,
    csrf_is_new: bool,
    quote_id: str,
    *,
    errors: dict[str, Any],
    status_code: int,
) -> Response:
    """Reload the sales owner's opportunity page and show the submit error inline."""
    actor: Member | None = None
    try:
        with web_transaction(request, auth.identity) as (conn, current):
            actor = current
            detail = quote_service.get_quote(
                conn, current, quote_id, trace_id=request.state.trace_id
            )
            opportunity_id = str(detail.body["opportunity_id"])
            opportunity, latest_requirement, quote_summary, links = _opportunity_page_data(
                conn, current, request, opportunity_id
            )
    except (Problem, SQLAlchemyError) as reload_exc:
        problem = reload_exc if isinstance(reload_exc, Problem) else unavailable()
        return rendering.render_error(request, problem, actor=actor)
    context = rendering.page_context(
        request,
        actor,
        csrf_token,
        active="opportunities",
        errors=errors,
        opportunity=opportunity,
        latest_requirement=latest_requirement,
        quote_summary=quote_summary,
        links=links,
        idempotency_key=uuid4().hex,
    )
    return rendering.render_page(
        "opportunities/detail.html",
        context,
        status_code=status_code,
        csrf_cookie=csrf_token if csrf_is_new else None,
    )


@router.post("/quotes/{quote_id}/reviews")
async def quote_review_submit(request: Request, quote_id: str) -> Response:
    """Sales owner sends a DRAFT quote for approval (W08 entry on the W04 page)."""
    csrf_token, csrf_is_new = resolve_csrf(request)
    try:
        auth = authenticate_request(request)
    except Problem as exc:
        return rendering.render_error(request, exc, actor=None)
    try:
        params = await forms.read_form(request)
    except Problem as exc:
        return rendering.render_error(request, exc, actor=None)
    if not auth.used_bearer and not csrf_matches(request, forms.first_value(params, "csrf_token")):
        return rendering.render_error(request, forbidden(), actor=None)

    actor: Member | None = None
    try:
        form = forms.parse_review_submit_form(params)
        key_text = forms.first_value(params, "idempotency_key")
        with web_transaction(request, auth.identity) as (conn, current):
            actor = current
            key = validate_idempotency_key(key_text)
            if key is None:
                raise invalid_request(("idempotency_key",))
            settings: Settings = request.app.state.settings
            review_service.submit_review(
                conn,
                current,
                quote_id,
                payload={"revision": form["revision"], "content_hash": form["content_hash"]},
                idempotency_key=key,
                if_match=form["if_match"],
                trace_id=request.state.trace_id,
                review_deadline_hours=settings.review_deadline_hours,
            )
            detail = quote_service.get_quote(
                conn, current, quote_id, trace_id=request.state.trace_id
            )
            opportunity_id = str(detail.body["opportunity_id"])
        return RedirectResponse(
            url=f"/web/opportunities/{opportunity_id}?flash=review_submitted",
            status_code=303,
        )
    except Problem as exc:
        if exc.status in {409, 412, 422} and actor is not None and actor.role == "sales":
            return _rerender_opportunity_submit_error(
                request,
                auth,
                csrf_token,
                csrf_is_new,
                quote_id,
                errors=rendering.error_context(exc),
                status_code=exc.status,
            )
        return rendering.render_error(request, exc, actor=actor)
    except SQLAlchemyError:
        return rendering.render_error(request, unavailable(), actor=actor)
    except Exception as exc:
        _log_unexpected(exc)
        return rendering.render_error(request, _internal_error(), actor=actor)


_DELIVERY_STATE_HINTS: dict[str, str] = {
    "DRAFT": "报价尚未送审，暂不可申请交付。",
    "IN_REVIEW": "报价审批进行中，暂不可申请交付。",
    "REJECTED": "报价已被驳回，需创建新版本后重新送审。",
    "EXPIRED": "报价已过期，需创建新版本。",
    "SUPERSEDED": "该版本已被新版本替代，请进入最新版本的交付中心。",
    "CANCELLED": "该版本已取消，不可交付。",
}
_DOWNLOADABLE_QUOTE_STATES = {"APPROVED", "DELIVERED"}


def _delivery_blockers(status: str, package: dict[str, Any] | None) -> list[str]:
    """Server-computed Chinese hints explaining why delivery/download is blocked."""
    blockers: list[str] = []
    hint = _DELIVERY_STATE_HINTS.get(status)
    if hint is not None:
        blockers.append(hint)
    if package is not None and status not in _DOWNLOADABLE_QUOTE_STATES:
        blockers.append("已生成过的历史交付包不再提供下载。")
    return blockers


def _web_artifacts(package: dict[str, Any] | None) -> list[dict[str, Any]]:
    """Package artifacts with the /web download URL (contract §8.6.3)."""
    if package is None:
        return []
    items: list[dict[str, Any]] = []
    for row in package.get("artifacts", []):
        item = dict(row)
        item["download_url"] = f"/web/artifacts/{str(row['id'])}/download"
        items.append(item)
    return items


def _delivery_center_context(
    conn: Connection,
    current: Member,
    request: Request,
    quote_id: str,
    csrf_token: str,
    *,
    errors: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """W11 context per contract §8.6.3 from the frozen get_quote/package_manifest data.

    ``quoting.get_quote`` runs the §5.4 lazy expiry inside the application layer,
    so the status shown here is always the persisted one; ``package_manifest``
    only ever exposes the latest revision's FORMAL package to the sales owner.
    """
    detail = quote_service.get_quote(conn, current, quote_id, trace_id=request.state.trace_id)
    body = detail.body
    status = str(body["status"])
    package = delivery_service.package_manifest(conn, current, quote_id)
    can_request = package is None and status in _DOWNLOADABLE_QUOTE_STATES
    quote_ctx: dict[str, Any] = {
        "quote_id": str(body["quote_id"]),
        "opportunity_id": str(body["opportunity_id"]),
        "revision": int(body["revision"]),
        "status": status,
        "currency": str(body["currency"]),
        "gross_total": str(body["gross_total"]),
        "discount_rate": str(body["discount_rate"]),
        "content_hash": str(body["content_hash"]),
        "valid_until": body["valid_until"],
        "row_version": int(body["row_version"]),
        "can_request": can_request,
        "price_version": str(body["price_version"]),
        "release_id": str(body["release_id"]),
        "template_version": str(body["template_version"]),
    }
    return rendering.page_context(
        request,
        current,
        csrf_token,
        active="opportunities",
        errors=errors,
        quote=quote_ctx,
        package=package,
        artifacts=_web_artifacts(package),
        request_form={
            "idempotency_key": uuid4().hex,
            "revision": int(body["revision"]),
            "content_hash": str(body["content_hash"]),
        },
        blockers=_delivery_blockers(status, package),
        delivery_count=1 if package is not None else 0,
    )


@router.get("/quotes/{quote_id}/delivery")
def delivery_center_page(request: Request, quote_id: str) -> Response:
    """W11: sales-owner delivery center for the quote's latest revision."""
    csrf_token, csrf_is_new = resolve_csrf(request)
    actor: Member | None = None
    try:
        auth = authenticate_request(request)
        with web_transaction(request, auth.identity) as (conn, current):
            actor = current
            context = _delivery_center_context(conn, current, request, quote_id, csrf_token)
        return rendering.render_page(
            "delivery/center.html",
            context,
            csrf_cookie=csrf_token if csrf_is_new else None,
        )
    except Problem as exc:
        return rendering.render_error(request, exc, actor=actor)
    except SQLAlchemyError:
        return rendering.render_error(request, unavailable(), actor=actor)
    except Exception as exc:
        _log_unexpected(exc)
        return rendering.render_error(request, _internal_error(), actor=actor)


@router.post("/quotes/{quote_id}/artifacts")
async def delivery_request_submit(request: Request, quote_id: str) -> Response:
    """W12: sales owner applies for the formal package via the E09 use case."""
    csrf_token, csrf_is_new = resolve_csrf(request)
    try:
        auth = authenticate_request(request)
    except Problem as exc:
        return rendering.render_error(request, exc, actor=None)
    try:
        params = await forms.read_form(request)
    except Problem as exc:
        return rendering.render_error(request, exc, actor=None)
    if not auth.used_bearer and not csrf_matches(request, forms.first_value(params, "csrf_token")):
        return rendering.render_error(request, forbidden(), actor=None)

    actor: Member | None = None
    try:
        form = forms.parse_delivery_request_form(params)
        key_text = forms.first_value(params, "idempotency_key")
        settings: Settings = request.app.state.settings
        with web_transaction(request, auth.identity) as (conn, current):
            actor = current
            key = validate_idempotency_key(key_text)
            if key is None:
                raise invalid_request(("idempotency_key",))
            delivery_service.generate_package(
                conn,
                current,
                quote_id,
                payload={"revision": form["revision"], "content_hash": form["content_hash"]},
                idempotency_key=key,
                trace_id=request.state.trace_id,
                artifact_store=ArtifactStore(settings.artifact_dir),
            )
        return RedirectResponse(
            url=f"/web/quotes/{quote_id}/delivery?flash=delivery_generated",
            status_code=303,
        )
    except Problem as exc:
        if exc.status in {409, 412, 422, 503}:
            return _rerender_delivery_center(
                request,
                auth,
                csrf_token,
                csrf_is_new,
                quote_id,
                errors=rendering.error_context(exc),
                status_code=exc.status,
            )
        return rendering.render_error(request, exc, actor=actor)
    except SQLAlchemyError:
        return rendering.render_error(request, unavailable(), actor=actor)
    except Exception as exc:
        _log_unexpected(exc)
        return rendering.render_error(request, _internal_error(), actor=actor)


def _rerender_delivery_center(
    request: Request,
    auth: AuthResult,
    csrf_token: str,
    csrf_is_new: bool,
    quote_id: str,
    *,
    errors: dict[str, Any],
    status_code: int,
) -> Response:
    """Reload the latest quote state and re-render W11 with the error and a fresh key."""
    actor: Member | None = None
    try:
        with web_transaction(request, auth.identity) as (conn, current):
            actor = current
            context = _delivery_center_context(
                conn, current, request, quote_id, csrf_token, errors=errors
            )
    except (Problem, SQLAlchemyError) as reload_exc:
        problem = reload_exc if isinstance(reload_exc, Problem) else unavailable()
        return rendering.render_error(request, problem, actor=actor)
    return rendering.render_page(
        "delivery/center.html",
        context,
        status_code=status_code,
        csrf_cookie=csrf_token if csrf_is_new else None,
    )


@router.get("/artifacts/{artifact_id}/download")
def artifact_download(request: Request, artifact_id: str) -> Response:
    """W13: page-side authorized download sharing the /v1 R6 use case and headers."""
    try:
        auth = authenticate_request(request)
    except Problem as exc:
        return rendering.render_error(request, exc, actor=None)
    actor: Member | None = None
    try:
        settings: Settings = request.app.state.settings
        with web_transaction(request, auth.identity) as (conn, current):
            actor = current
            download = delivery_service.read_download(
                conn,
                current,
                artifact_id,
                trace_id=request.state.trace_id,
                artifact_store=ArtifactStore(settings.artifact_dir),
            )
    except Problem as exc:
        return rendering.render_error(request, exc, actor=actor)
    except SQLAlchemyError:
        return rendering.render_error(request, unavailable(), actor=actor)
    except Exception as exc:
        _log_unexpected(exc)
        return rendering.render_error(request, _internal_error(), actor=actor)
    headers = {
        "Content-Disposition": f'attachment; filename="{download.body["filename"]}"',
        "X-Content-SHA256": str(download.body["digest"]),
        "Cache-Control": "no-store",
        "X-Content-Type-Options": "nosniff",
    }
    return Response(
        content=download.data,
        status_code=200,
        media_type=str(download.body["content_type"]),
        headers=headers,
    )


@router.api_route(
    "/{rest:path}",
    methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    include_in_schema=False,
)
def web_not_found(request: Request, rest: str) -> Response:
    """Keep every /web/** response HTML; never fall through to the JSON API handlers."""
    return rendering.render_error(request, not_found(), actor=None)
