class DomainError(Exception):
    """所有预期业务失败的基类。"""


class NotFound(DomainError):
    pass


class Forbidden(DomainError):
    pass


class Conflict(DomainError):
    pass


class ValidationError(DomainError):
    pass
