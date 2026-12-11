"""共享业务服务函数：让视图保持轻薄，规则集中。"""
from datetime import date, datetime, timedelta

from django.conf import settings
from django.core.paginator import Paginator
from django.db.models import Q

from ..models import (
    Anomaly,
    BillingRule,
    MonthlyCard,
    OperationLog,
    ParkingLot,
    ParkingRecord,
    Vehicle,
)


def get_billing_rule():
    rule = BillingRule.objects.first()
    if rule is None:
        rule = BillingRule.objects.create()
    return rule


def get_default_lot():
    lot = ParkingLot.objects.first()
    if lot is None:
        lot = ParkingLot.objects.create(name="默认车场", total_spots=100)
    return lot


def count_in_parking():
    return ParkingRecord.objects.filter(status=ParkingRecord.STATUS_IN).count()


def is_lot_full():
    lot = get_default_lot()
    return count_in_parking() >= lot.total_spots


def has_active_monthly(plate):
    today = date.today()
    vehicle = Vehicle.objects.filter(plate=plate).first()
    if vehicle is None:
        return False
    return MonthlyCard.objects.filter(
        vehicle=vehicle,
        status=MonthlyCard.STATUS_ACTIVE,
        start_date__lte=today,
        end_date__gte=today,
    ).exists()


def create_anomaly(atype, plate="", description="", record=None):
    return Anomaly.objects.create(
        type=atype, plate=plate, description=description, record=record
    )


def log_operation(user, action, target="", detail=""):
    return OperationLog.objects.create(
        operator=user if user and user.is_authenticated else None,
        action=action, target=target, detail=detail,
    )


def paginate(qs, request, default_size=None):
    size = int(request.GET.get("page_size", default_size or settings.PAGE_SIZE))
    page = int(request.GET.get("page", 1))
    p = Paginator(qs, size)
    page_obj = p.get_page(page)
    return page_obj, {
        "page": page_obj.number,
        "page_size": size,
        "total": p.count,
        "total_pages": p.num_pages,
        "has_next": page_obj.has_next(),
    }


def build_query_from_request(request, fields):
    """根据 GET 的 q 关键字在指定字段做 OR 模糊匹配。"""
    q = request.GET.get("q", "").strip()
    if not q:
        return Q()
    query = Q()
    for f in fields:
        query |= Q(**{f"{f}__icontains": q})
    return query


def parse_date(value):
    if not value:
        return None
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError:
        return None
