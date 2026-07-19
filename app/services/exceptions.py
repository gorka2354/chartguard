class AccessDenied(Exception):
    """Отказ по результату проверки политик.

    Несёт человекочитаемую причину: она уходит и в ответ клиенту,
    и в журнал аудита.
    """

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


class NotFound(Exception):
    def __init__(self, what: str) -> None:
        super().__init__(what)
        self.what = what
