"""Public failures carry only fixed messages, never request or database values."""


class Problem(Exception):
    def __init__(self, status: int, code: str, message: str, *, retryable: bool = False) -> None:
        super().__init__(code)
        self.status = status
        self.code = code
        self.message = message
        self.retryable = retryable


def unavailable() -> Problem:
    return Problem(503, "service_unavailable", "服务暂时不可用，请稍后重试。", retryable=True)


def forbidden() -> Problem:
    return Problem(403, "forbidden", "当前身份无权执行此操作。")


def not_found() -> Problem:
    return Problem(404, "not_found", "资源不存在或不可见。")
