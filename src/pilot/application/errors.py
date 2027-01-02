"""Public failures carry only fixed messages, never request or database values."""

from collections.abc import Iterable


class Problem(Exception):
    def __init__(
        self,
        status: int,
        code: str,
        message: str,
        *,
        retryable: bool = False,
        field_errors: Iterable[str] = (),
    ) -> None:
        super().__init__(code)
        self.status = status
        self.code = code
        self.message = message
        self.retryable = retryable
        self.field_errors = tuple(sorted(set(field_errors)))


def unavailable() -> Problem:
    return Problem(503, "service_unavailable", "服务暂时不可用，请稍后重试。", retryable=True)


def forbidden() -> Problem:
    return Problem(403, "forbidden", "当前身份无权执行此操作。")


def not_found() -> Problem:
    return Problem(404, "not_found", "资源不存在或不可见。")


def invalid_request(fields: Iterable[str] = ()) -> Problem:
    return Problem(422, "invalid_request", "请检查请求字段。", field_errors=fields)


def idempotency_conflict() -> Problem:
    return Problem(409, "idempotency_conflict", "该请求编号已用于其他内容。")


def version_mismatch() -> Problem:
    return Problem(412, "version_mismatch", "数据版本已变化，请刷新后重试。")


def discount_out_of_range() -> Problem:
    return Problem(
        422,
        "discount_out_of_range",
        "折扣超出允许范围，仅支持 0% 至 10%（含）。",
        field_errors=("discount_requested",),
    )


def site_total_mismatch() -> Problem:
    return Problem(
        422,
        "site_total_mismatch",
        "各园区读头合计与总读头数不一致。",
        field_errors=("readers_total", "site_readers"),
    )


def requirement_not_confirmed() -> Problem:
    return Problem(409, "requirement_not_confirmed", "最新需求尚未确认，无法继续。")


def price_expired() -> Problem:
    return Problem(409, "price_expired", "价表不在有效期内，无法报价。")


def quote_exists() -> Problem:
    return Problem(409, "quote_exists", "该商机已存在报价，请通过修订接口创建新版本。")


def state_conflict() -> Problem:
    return Problem(409, "state_conflict", "当前状态不允许该操作。")


def version_superseded() -> Problem:
    return Problem(409, "version_superseded", "该版本已被替代，请使用最新版本。")


def quote_rejected() -> Problem:
    return Problem(409, "quote_rejected", "报价已被驳回，请创建新版本。")


def quote_expired() -> Problem:
    return Problem(409, "quote_expired", "报价已过期，请创建新版本。")


def quote_blocked() -> Problem:
    return Problem(409, "quote_blocked", "报价超出预算，禁止送审。")


def round_expired() -> Problem:
    return Problem(409, "round_expired", "审批轮次已过期。")


def not_approved() -> Problem:
    return Problem(409, "not_approved", "报价尚未全审通过，无法交付或下载。")


def content_hash_mismatch() -> Problem:
    return Problem(412, "content_hash_mismatch", "报价内容摘要不一致，请刷新后重试。")


_ERROR_FACTORIES = {
    "state_conflict": state_conflict,
    "version_superseded": version_superseded,
    "quote_rejected": quote_rejected,
    "quote_expired": quote_expired,
    "quote_blocked": quote_blocked,
    "price_expired": price_expired,
    "round_expired": round_expired,
    "not_approved": not_approved,
}


def for_code(code: str) -> Problem:
    """Map a frozen domain guard error code to its public Problem."""
    factory = _ERROR_FACTORIES.get(code)
    if factory is None:
        return state_conflict()
    return factory()
