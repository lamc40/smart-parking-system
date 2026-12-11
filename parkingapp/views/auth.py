import io
import random
import string

from django.contrib import auth
from django.contrib.auth.decorators import login_required
from django.http import HttpResponse, HttpResponseRedirect
from django.shortcuts import render
from django.views.decorators.csrf import csrf_exempt
from PIL import Image, ImageDraw, ImageFont

from ..utils.response import fail, ok


def _gen_captcha(length=4):
    chars = "".join(c for c in (string.ascii_uppercase + string.digits) if c not in "0O1I")
    return "".join(random.choice(chars) for _ in range(length))


def captcha_image(request):
    code = _gen_captcha()
    request.session["captcha"] = code
    request.session.modified = True

    w, h = 110, 40
    img = Image.new("RGB", (w, h), (245, 247, 250))
    draw = ImageDraw.Draw(img)
    try:
        font = ImageFont.truetype("arial.ttf", 26)
    except Exception:
        font = ImageFont.load_default()
    for i, ch in enumerate(code):
        draw.text((10 + i * 24, 5), ch, fill=random.randint(0, 120), font=font)
    for _ in range(6):
        draw.line(
            [(random.randint(0, w), random.randint(0, h)), (random.randint(0, w), random.randint(0, h))],
            fill=(180, 180, 180), width=1,
        )
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return HttpResponse(buf.getvalue(), content_type="image/png")


@csrf_exempt
def login_view(request):
    error = ""
    username = ""
    if request.method == "POST":
        username = request.POST.get("username", "").strip()
        password = request.POST.get("password", "")
        captcha = request.POST.get("captcha", "").strip().upper()
        session_code = request.session.get("captcha", "")
        if not captcha or captcha != session_code:
            error = "验证码错误"
        else:
            user = auth.authenticate(request, username=username, password=password)
            if user is not None and user.is_active:
                auth.login(request, user)
                request.session.pop("captcha", None)
                return HttpResponseRedirect("/entry/")
            error = "用户名或密码错误"
    return render(request, "login.html", {"error": error, "username": username})


@login_required
def logout_view(request):
    auth.logout(request)
    return HttpResponseRedirect("/login/")
