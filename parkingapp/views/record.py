from io import BytesIO

from django.http import HttpResponse
from openpyxl import Workbook

from ..models import ParkingRecord
from ..utils import services
from ..utils.decorators import login_required_json
from ..utils.response import ajax, fail, ok
from ..utils.serializers import record_to_dict


def _filtered_qs(request):
    qs = ParkingRecord.objects.select_related("operator", "vehicle").all()
    q = request.GET.get("q", "").strip()
    if q:
        qs = qs.filter(plate__icontains=q)
    status = request.GET.get("status", "").strip()
    if status:
        qs = qs.filter(status=status)
    start = services.parse_date(request.GET.get("start_date"))
    end = services.parse_date(request.GET.get("end_date"))
    if start:
        qs = qs.filter(entry_time__date__gte=start)
    if end:
        qs = qs.filter(entry_time__date__lte=end)
    return qs.order_by("-id")


@login_required_json
@ajax
def record_list(request):
    qs = _filtered_qs(request)
    page_obj, page_info = services.paginate(qs, request)
    return ok({"items": [record_to_dict(r) for r in page_obj], "pagination": page_info})


@login_required_json
@ajax
def record_export(request):
    qs = _filtered_qs(request)[:5000]
    wb = Workbook()
    ws = wb.active
    ws.title = "停车记录"
    ws.append(["ID", "车牌号", "入场时间", "出场时间", "时长(分钟)", "金额(元)", "状态", "来源", "操作员", "计费明细"])
    for r in qs:
        ws.append([
            r.id, r.plate,
            r.entry_time.strftime("%Y-%m-%d %H:%M:%S") if r.entry_time else "",
            r.exit_time.strftime("%Y-%m-%d %H:%M:%S") if r.exit_time else "",
            r.duration_minutes or 0,
            float(r.amount),
            r.get_status_display(),
            r.get_source_display(),
            r.operator.username if r.operator else "",
            r.billing_detail,
        ])
    buf = BytesIO()
    wb.save(buf)
    resp = HttpResponse(
        buf.getvalue(),
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
    resp["Content-Disposition"] = 'attachment; filename="parking_records.xlsx"'
    return resp
