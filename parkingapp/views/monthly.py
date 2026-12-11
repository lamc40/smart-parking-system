import datetime
from io import BytesIO

from django.views.decorators.csrf import csrf_exempt
from openpyxl import Workbook, load_workbook

from ..forms import MonthlyCardForm
from ..models import MonthlyCard, Vehicle
from ..utils import services
from ..utils.decorators import login_required_json
from ..utils.response import ajax, fail, ok
from ..utils.serializers import monthly_to_dict


@login_required_json
@ajax
def monthly_list(request):
    qs = MonthlyCard.objects.select_related("vehicle").all()
    q = request.GET.get("q", "").strip()
    if q:
        qs = qs.filter(vehicle__plate__icontains=q)
    qs = qs.order_by("-id")
    page_obj, page_info = services.paginate(qs, request)
    return ok({"items": [monthly_to_dict(c) for c in page_obj], "pagination": page_info})


@csrf_exempt
@login_required_json
@ajax
def monthly_create(request):
    form = MonthlyCardForm(request.POST)
    if not form.is_valid():
        return fail("校验失败", errors=form.errors)
    obj = form.save()
    services.log_operation(request.user, "新增月卡", obj.vehicle.plate)
    return ok(monthly_to_dict(obj))


@csrf_exempt
@login_required_json
@ajax
def monthly_detail(request, cid):
    obj = MonthlyCard.objects.filter(id=cid).first()
    if obj is None:
        return fail("月卡不存在")
    if request.method == "POST":
        form = MonthlyCardForm(request.POST, instance=obj)
        if not form.is_valid():
            return fail("校验失败", errors=form.errors)
        obj = form.save()
        services.log_operation(request.user, "编辑月卡", obj.vehicle.plate)
        return ok(monthly_to_dict(obj))
    if request.method == "DELETE":
        plate = obj.vehicle.plate
        obj.delete()
        services.log_operation(request.user, "删除月卡", plate)
        return ok({"id": cid})
    return fail("不支持的方法")


def _cell_date(value, default=None):
    """兼容 Excel 中的日期单元格、日期字符串与 datetime。"""
    if value in (None, ""):
        return default
    if isinstance(value, datetime.datetime):
        return value.date()
    if isinstance(value, datetime.date):
        return value
    text = str(value).strip()
    if not text:
        return default
    try:
        return datetime.date.fromisoformat(text[:10])
    except ValueError:
        return None


@csrf_exempt
@login_required_json
@ajax
def monthly_import(request):
    """Excel 批量导入月卡。表头：车牌号,生效日期,到期日期,金额。"""
    f = request.FILES.get("file")
    if not f:
        return fail("请上传 Excel 文件")
    try:
        wb = load_workbook(filename=BytesIO(f.read()), data_only=True)
        ws = wb.active
    except Exception as exc:
        return fail(f"解析 Excel 失败：{exc}")

    today = datetime.date.today()
    success, skipped, errors = 0, 0, []
    for idx, row in enumerate(ws.iter_rows(min_row=2, values_only=True), start=2):
        if not row or not row[0]:
            continue
        plate = str(row[0]).strip().upper()
        start = _cell_date(row[1], today)
        end = _cell_date(row[2], today)
        if start is None or end is None:
            errors.append(f"第{idx}行日期格式错误")
            continue
        try:
            amount = float(row[3]) if len(row) > 3 and row[3] is not None else 0
        except (TypeError, ValueError):
            errors.append(f"第{idx}行金额格式错误")
            continue
        if end < start:
            errors.append(f"第{idx}行到期早于生效")
            continue
        vehicle = Vehicle.objects.filter(plate=plate).first()
        if vehicle is None:
            errors.append(f"第{idx}行车辆 {plate} 不存在")
            continue
        if MonthlyCard.objects.filter(
            vehicle=vehicle, status=MonthlyCard.STATUS_ACTIVE,
            start_date__lte=today, end_date__gte=today,
        ).exists():
            skipped += 1
            continue
        MonthlyCard.objects.create(
            vehicle=vehicle, start_date=start, end_date=end, amount=amount,
            status=MonthlyCard.STATUS_ACTIVE,
        )
        success += 1
    services.log_operation(
        request.user, "导入月卡", "", f"成功{success} 跳过{skipped} 错误{len(errors)}"
    )
    return ok({"success": success, "skipped": skipped, "errors": errors})
