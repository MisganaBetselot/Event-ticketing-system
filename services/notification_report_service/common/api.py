"""One JSON envelope for every response."""
from rest_framework import exceptions
from rest_framework.response import Response
from rest_framework.views import exception_handler as drf_exception_handler


class ApiError(exceptions.APIException):
    def __init__(self, code, message, status=400, details=None):
        self.status_code, self.code, self.message, self.details = status, code, message, details
        super().__init__(message)


def ok(data, status=200):
    return Response({"success": True, "data": data}, status=status)


def fail(code, message, status=400, details=None, data=None):
    body = {"success": False, "error": {"code": code, "message": message, "details": details}}
    if data is not None:
        body["data"] = data
    return Response(body, status=status)


def exception_handler(exc, context):
    response = drf_exception_handler(exc, context)
    if response is None:
        return None
    if isinstance(exc, ApiError):
        code, message, details = exc.code, exc.message, exc.details
    elif isinstance(exc, exceptions.ValidationError):
        code, message, details = "validation_error", "Invalid request data.", response.data
    else:
        code = getattr(exc, "default_code", "error")
        message, details = str(getattr(exc, "detail", "Request failed.")), None
    response.data = {"success": False, "error": {"code": code, "message": message, "details": details}}
    return response
