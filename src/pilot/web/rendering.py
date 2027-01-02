"""Jinja2 rendering, safe flash messages and HTML error pages for /web routes."""

from pathlib import Path
from typing import Any

from fastapi import Request
from fastapi.responses import HTMLResponse
from jinja2 import Environment, FileSystemLoader, select_autoescape

from pilot.application.context import Member
from pilot.application.errors import Problem
from pilot.web.security import CSRF_COOKIE, resolve_csrf

_TEMPLATE_DIR = Path(__file__).resolve().parent / "templates"
_ENV = Environment(
    loader=FileSystemLoader(str(_TEMPLATE_DIR)),
    autoescape=select_autoescape(["html", "xml"]),
    trim_blocks=True,
    lstrip_blocks=True,
)
_FLASH_MESSAGES: dict[str, tuple[str, str]] = {
    "created": ("success", "商机已创建。"),
    "draft_saved": ("success", "需求草稿已保存。"),
    "confirmed": ("success", "需求已确认。"),
    "review_submitted": ("success", "报价已提交审批，等待审批人处理。"),
    "decision_approved": ("success", "已同意该报价，决定已记录。"),
    "decision_rejected": ("success", "已驳回该报价，决定已记录。"),
    "delivery_generated": ("success", "正式交付包已生成，共 4 份交付文件，可逐一授权下载。"),
}


def actor_context(actor: Member | None) -> dict[str, str] | None:
    if actor is None:
        return None
    return {"user_id": actor.user_id, "role": actor.role, "tenant_id": actor.tenant_id}


def flash_messages(request: Request) -> list[dict[str, str]]:
    """Map a whitelisted query token to fixed messages; never echo URL input."""
    key = request.query_params.get("flash")
    if key is None or key not in _FLASH_MESSAGES:
        return []
    level, message = _FLASH_MESSAGES[key]
    return [{"level": level, "message": message}]


def error_context(exc: Problem) -> dict[str, Any]:
    return {
        "code": exc.code,
        "message": exc.message,
        "field_errors": list(exc.field_errors),
    }


def page_context(
    request: Request,
    actor: Member | None,
    csrf_token: str,
    *,
    active: str,
    errors: dict[str, Any] | None = None,
    **extra: Any,
) -> dict[str, Any]:
    context: dict[str, Any] = {
        "actor": actor_context(actor),
        "csrf_token": csrf_token,
        "flash": flash_messages(request),
        "errors": errors,
        "nav": {"active": active},
    }
    context.update(extra)
    return context


def render_page(
    template_name: str,
    context: dict[str, Any],
    *,
    status_code: int = 200,
    headers: dict[str, str] | None = None,
    csrf_cookie: str | None = None,
) -> HTMLResponse:
    body = _ENV.get_template(template_name).render(**context)
    response = HTMLResponse(content=body, status_code=status_code, headers=headers)
    response.headers["Cache-Control"] = "no-store"
    if csrf_cookie is not None:
        response.set_cookie(
            CSRF_COOKIE,
            csrf_cookie,
            path="/web",
            httponly=True,
            samesite="lax",
        )
    return response


def render_error(
    request: Request,
    exc: Problem,
    *,
    actor: Member | None = None,
    back_url: str = "/web/opportunities",
) -> HTMLResponse:
    csrf_token, csrf_is_new = resolve_csrf(request)
    context: dict[str, Any] = {
        "actor": actor_context(actor),
        "csrf_token": csrf_token,
        "flash": [],
        "errors": None,
        "nav": {"active": ""},
        "error": {
            "status": exc.status,
            "code": exc.code,
            "message": exc.message,
            "field_errors": list(exc.field_errors),
        },
        "back_url": back_url,
    }
    headers = {"WWW-Authenticate": "Bearer"} if exc.status == 401 else {}
    return render_page(
        "errors/error.html",
        context,
        status_code=exc.status,
        headers=headers,
        csrf_cookie=csrf_token if csrf_is_new else None,
    )
