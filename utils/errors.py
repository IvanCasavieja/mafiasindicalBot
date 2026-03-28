class AppError(Exception):
    """Base para errores del modulo."""


class ValidationError(AppError):
    pass


class PlayerNotFoundError(AppError):
    pass


class ActivityNotFoundError(AppError):
    pass


class PlayerNotLinkedError(AppError):
    pass


class PlayerAlreadyLinkedError(AppError):
    pass


class PlayerNameAmbiguousError(AppError):
    pass


class InsufficientBalanceError(AppError):
    pass
