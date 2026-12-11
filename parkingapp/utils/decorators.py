from functools import wraps

from django.contrib.auth.decorators import login_required
from django.http import JsonResponse


def login_required_json(view):
    """API 专用：未登录返回 JSON 失败而非 302 重定向。"""

    @wraps(view)
    def wrapper(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return JsonResponse(
                {"status": False, "data": None, "error": "请先登录"}, status=401
            )
        return view(request, *args, **kwargs)

    return wrapper


def staff_required(view):
    """页面：未登录跳登录。"""
    return login_required(view)
