import logging

from rest_framework.response import Response
from rest_framework.views import exception_handler

logger = logging.getLogger("config.exceptions")


def _route(request) -> str | None:
    """The URL pattern ("/api/alerts/unsubscribe/<str:token>/"), not the URL.

    Logs (and the Sentry reports made from them) name the endpoint without the
    tokens and IDs a path can carry.
    """
    match = getattr(request, "resolver_match", None)
    if match is not None and match.route:
        return "/" + match.route
    return getattr(request, "path", None)


def readable_exception_handler(exc, context):
    response = exception_handler(exc, context)
    request = context.get("request")
    view = context.get("view")

    extra = {
        "path": _route(request),
        "method": getattr(request, "method", None),
        "view": view.__class__.__name__ if view else None,
        "status_code": getattr(response, "status_code", 500),
    }

    if response is None:
        logger.error(
            "Unhandled API exception: %s %s via %s",
            extra["method"],
            extra["path"],
            extra["view"],
            exc_info=(type(exc), exc, exc.__traceback__),
        )
        return Response(
            {
                "detail": "Internal server error.",
                "user_message": (
                    "The server had trouble processing that request. Please try again."
                ),
            },
            status=500,
        )

    if response.status_code >= 500:
        logger.error(
            "API server error: %s %s -> %s via %s",
            extra["method"],
            extra["path"],
            response.status_code,
            extra["view"],
            exc_info=(type(exc), exc, exc.__traceback__),
        )
    elif response.status_code >= 400:
        logger.warning(
            "API client error: %s %s -> %s via %s: %s",
            extra["method"],
            extra["path"],
            response.status_code,
            extra["view"],
            exc,
        )

    response.data = _readable_payload(response.data, response.status_code)
    return response


def _readable_payload(data, status_code):
    if isinstance(data, dict):
        detail = data.get("detail")
        if isinstance(detail, str):
            return {
                "detail": detail,
                "user_message": _user_message(detail, status_code),
            }

        return {
            "detail": data,
            "user_message": _message_for_status(status_code, _validation_message(data)),
        }

    return {
        "detail": data,
        "user_message": _message_for_status(status_code),
    }


def _validation_message(data):
    if isinstance(data, dict) and data:
        first_field = next(iter(data))
        return f"Please check {first_field.replace('_', ' ')} and try again."
    return "Please check your input and try again."


def _user_message(detail, status_code):
    normalized = detail.lower()

    if "not found" in normalized:
        return "We could not find that item."

    return _message_for_status(status_code, detail)


def _message_for_status(status_code, fallback=None):
    if status_code == 400:
        return fallback or "Please check your input and try again."

    if status_code == 401:
        return "Please sign in again to continue."

    if status_code == 403:
        return "You do not have permission to do that."

    if status_code == 404:
        return "We could not find that item."

    if status_code == 409:
        return fallback or "That request conflicts with the current state."

    if status_code == 429:
        return "Too many requests. Please wait a moment and try again."

    if status_code >= 500:
        return "The server had trouble processing that request. Please try again."

    return fallback or "We could not process that request. Please try again."
