import functools
import logging

from django.http import JsonResponse

logger = logging.getLogger(__name__)


def ok(data=None):
    return JsonResponse({"status": True, "data": data, "error": None})


def fail(error, errors=None, data=None):
    payload = {"status": False, "data": data, "error": error}
    if errors is not None:
        payload["errors"] = errors
    return JsonResponse(payload)


def ajax(view):
    """把视图异常统一捕获，返回 HTTP 200 + status=false，避免前端拿到 500。"""

    @functools.wraps(view)
    def wrapper(request, *args, **kwargs):
        try:
            return view(request, *args, **kwargs)
        except Exception as exc:  # noqa: BLE001 - 业务兜底
            logger.exception("ajax view error: %s", exc)
            return fail(f"服务器内部错误：{exc}")

    return wrapper
