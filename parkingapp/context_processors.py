from .models import UserProfile


def user_role(request):
    if not request.user.is_authenticated:
        return {}
    profile, _ = UserProfile.objects.get_or_create(
        user=request.user, defaults={"role": UserProfile.ROLE_COLLECTOR}
    )
    return {"current_role": profile.get_role_display(), "current_role_code": profile.role}
