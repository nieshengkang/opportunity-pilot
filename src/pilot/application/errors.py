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
