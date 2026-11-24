class DomainError(Exception):
    """所有预期业务失败的基类。"""


class NotFound(DomainError):
    pass


class Forbidden(DomainError):
    pass


class Conflict(DomainError):
    def __init__(self, field_errors: dict[str, str]):
        self.field_errors = dict(field_errors)
        super().__init__(next(iter(self.field_errors.values()), "数据冲突"))


class ValidationError(DomainError):
    def __init__(self, field_errors: dict[str, str]):
        self.field_errors = dict(field_errors)
        super().__init__(next(iter(self.field_errors.values()), "输入无效"))
