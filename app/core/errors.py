class AppError(Exception):
    code = "internal_error"
    status_code = 500

    def __init__(self, message: str = "An unexpected error occurred") -> None:
        super().__init__(message)
        self.message = message


class InvalidInputError(AppError):
    code = "invalid_input"
    status_code = 400


class ResourceLimitError(AppError):
    code = "resource_limit"
    status_code = 413


class UnsupportedMediaError(AppError):
    code = "unsupported_media"
    status_code = 415


class JobNotFoundError(AppError):
    code = "job_not_found"
    status_code = 404


class EngineUnavailableError(AppError):
    code = "engine_unavailable"
    status_code = 503


class JobCancelledError(AppError):
    code = "cancelled"
    status_code = 409


class JobTimeoutError(AppError):
    code = "timeout"
    status_code = 408


class JobBusyError(AppError):
    code = "job_active"
    status_code = 409
