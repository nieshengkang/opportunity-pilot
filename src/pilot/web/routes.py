"""W01-W07 Jinja2 page routes for the local sales loop (T10 frontend slice)."""

import logging
import re
from pathlib import Path
from typing import Any
from uuid import uuid4

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from sqlalchemy.exc import SQLAlchemyError

from pilot.api.identity import Identity
from pilot.application import opportunities as opportunity_service
from pilot.application import requirements as requirement_service
from pilot.application.context import Member
from pilot.application.errors import (
    Problem,
    forbidden,
    invalid_request,
    not_found,
    unavailable,
)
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


@router.get("/opportunities/{opportunity_id}")
def opportunity_detail_page(request: Request, opportunity_id: str) -> Response:
    csrf_token, csrf_is_new = resolve_csrf(request)
    actor: Member | None = None
    try:
        auth = authenticate_request(request)
        with web_transaction(request, auth.identity) as (conn, current):
            actor = current
            opportunity = opportunity_service.fetch_one(conn, current, opportunity_id)
            latest_requirement: dict[str, Any] | None = None
            quote_summary: dict[str, Any] | None = None
            if current.role == "sales" and opportunity["owner_id"] == current.user_id:
                latest_requirement = requirement_service.find_latest_requirement(
                    conn, current, opportunity_id
                )
                quote_summary = opportunity_service.latest_quote_summary(
                    conn, current, opportunity_id
                )
        canonical_id = str(opportunity["id"])
        links = {
            "requirements": f"/web/opportunities/{canonical_id}/requirements",
            "reviews": "/web/review-tasks",
            "delivery": (
                f"/web/quotes/{quote_summary['quote_id']}/delivery" if quote_summary else None
            ),
            "new_opportunity": "/web/opportunities/new",
        }
        context = rendering.page_context(
            request,
            actor,
            csrf_token,
            active="opportunities",
            opportunity=opportunity,
            latest_requirement=latest_requirement,
            quote_summary=quote_summary,
            links=links,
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


@router.api_route(
    "/{rest:path}",
    methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    include_in_schema=False,
)
def web_not_found(request: Request, rest: str) -> Response:
    """Keep every /web/** response HTML; never fall through to the JSON API handlers."""
    return rendering.render_error(request, not_found(), actor=None)
