from django.views.decorators.csrf import csrf_exempt

from ..forms import VehicleForm
from ..models import Vehicle
from ..utils import services
from ..utils.decorators import login_required_json
from ..utils.response import ajax, fail, ok
from ..utils.serializers import vehicle_to_dict


@login_required_json
@ajax
def vehicle_list(request):
    qs = Vehicle.objects.all()
    query = services.build_query_from_request(request, ["plate", "owner", "phone"])
    qs = qs.filter(query).order_by("-id")
    page_obj, page_info = services.paginate(qs, request)
    return ok({
        "items": [vehicle_to_dict(v) for v in page_obj],
        "pagination": page_info,
    })


@csrf_exempt
@login_required_json
@ajax
def vehicle_create(request):
    form = VehicleForm(request.POST, request.FILES)
    if not form.is_valid():
        return fail("校验失败", errors=form.errors)
    obj = form.save()
    services.log_operation(request.user, "新增车辆", obj.plate)
    return ok(vehicle_to_dict(obj))


@csrf_exempt
@login_required_json
@ajax
def vehicle_detail(request, vid):
    obj = Vehicle.objects.filter(id=vid).first()
    if obj is None:
        return fail("车辆不存在")
    if request.method == "POST":
        form = VehicleForm(request.POST, request.FILES, instance=obj)
        if not form.is_valid():
            return fail("校验失败", errors=form.errors)
        obj = form.save()
        services.log_operation(request.user, "编辑车辆", obj.plate)
        return ok(vehicle_to_dict(obj))
    if request.method == "DELETE":
        plate = obj.plate
        obj.delete()
        services.log_operation(request.user, "删除车辆", plate)
        return ok({"id": vid})
    return fail("不支持的方法")
