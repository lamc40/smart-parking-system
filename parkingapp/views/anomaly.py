from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt

from ..models import Anomaly
from ..utils import services
from ..utils.decorators import login_required_json
from ..utils.response import ajax, fail, ok
from ..utils.serializers import anomaly_to_dict


@login_required_json
@ajax
def anomaly_list(request):
    qs = Anomaly.objects.select_related("handler").all()
    status = request.GET.get("status", "").strip()
    if status:
        qs = qs.filter(status=status)
    plate = request.GET.get("plate", "").strip()
    if plate:
        qs = qs.filter(plate__icontains=plate)
    qs = qs.order_by("-id")
    page_obj, page_info = services.paginate(qs, request)
    return ok({"items": [anomaly_to_dict(a) for a in page_obj], "pagination": page_info})


@csrf_exempt
@login_required_json
@ajax
def anomaly_handle(request, aid):
    a = Anomaly.objects.filter(id=aid).first()
    if a is None:
        return fail("异常记录不存在")
    a.status = Anomaly.STATUS_HANDLED
    a.handler = request.user
    a.handled_at = timezone.now()
    a.save()
    services.log_operation(request.user, "处理异常", a.plate)
    return ok(anomaly_to_dict(a))
