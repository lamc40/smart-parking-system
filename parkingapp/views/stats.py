from collections import defaultdict
from datetime import date, timedelta

from django.db.models import Sum
from django.utils import timezone

from ..models import Anomaly, ParkingRecord, Vehicle
from ..utils import services
from ..utils.decorators import login_required_json
from ..utils.response import ajax, ok


@login_required_json
@ajax
def stats_summary(request):
    today = timezone.now().date()
    today_entries = ParkingRecord.objects.filter(entry_time__date=today).count()
    today_exits = ParkingRecord.objects.filter(exit_time__date=today).exclude(status=ParkingRecord.STATUS_IN).count()
    in_parking = services.count_in_parking()
    lot = services.get_default_lot()
    occupancy = round(in_parking / lot.total_spots * 100, 1) if lot.total_spots else 0
    revenue = (
        ParkingRecord.objects.filter(exit_time__date=today)
        .aggregate(s=Sum("amount"))["s"] or 0
    )
    pending = Anomaly.objects.filter(status=Anomaly.STATUS_PENDING).count()

    # 近 7 日收入趋势
    labels, rev = [], []
    for i in range(6, -1, -1):
        d = today - timedelta(days=i)
        labels.append(d.strftime("%m-%d"))
        val = ParkingRecord.objects.filter(exit_time__date=d).aggregate(s=Sum("amount"))["s"] or 0
        rev.append(float(val))

    # 车型分布（按在场车辆的车型，否则全部车辆）
    type_map = defaultdict(int)
    in_plates = list(ParkingRecord.objects.filter(status=ParkingRecord.STATUS_IN).values_list("plate", flat=True))
    vqs = Vehicle.objects.filter(plate__in=in_plates) if in_plates else Vehicle.objects.all()
    for v in vqs:
        type_map[v.vehicle_type or "未知"] += 1
    pie = [{"name": k, "value": v} for k, v in type_map.items()]

    # 24 小时进场分布（今日）
    hours = [0] * 24
    for r in ParkingRecord.objects.filter(entry_time__date=today):
        hours[r.entry_time.hour] += 1

    return ok({
        "today_entry": today_entries,
        "today_exit": today_exits,
        "in_parking": in_parking,
        "total_spots": lot.total_spots,
        "occupancy": occupancy,
        "today_revenue": float(revenue),
        "pending_anomaly": pending,
        "trend": {"labels": labels, "revenue": rev},
        "pie": pie,
        "hourly": hours,
    })
