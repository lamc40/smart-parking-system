import io
from datetime import datetime

from django.conf import settings
from django.core.files.base import ContentFile
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt

from ..forms import PLATE_PATTERN
from ..models import Anomaly, ParkingRecord, Vehicle
from ..utils import plate as plate_util
from ..utils import services
from ..utils.billing import calc_fee
from ..utils.decorators import login_required_json
from ..utils.response import ajax, fail, ok
from ..utils.serializers import record_to_dict

THRESHOLD = settings.PLATE_CONFIDENCE_THRESHOLD
WINDOW = settings.IDEMPOTENT_WINDOW_SECONDS
# 出场后允许撤销误结算并重新结算的时间窗口（秒）
CORRECTION_WINDOW = 600


def _read_image(request):
    uploaded = request.FILES.get("image")
    if not uploaded:
        return None, None
    return uploaded, uploaded.read()


def _save_capture(record, field_name, raw, plate):
    name = f"{plate}_{datetime.now().strftime('%Y%m%d%H%M%S%f')}.jpg"
    getattr(record, field_name).save(name, ContentFile(raw), save=False)


@csrf_exempt
@login_required_json
@ajax
def entry_recognize(request):
    uploaded, raw = _read_image(request)
    if raw is None:
        return fail("未接收到图片")

    res = plate_util.recognize(io.BytesIO(raw))
    plate = res.get("plate")
    confidence = res.get("confidence") or 0.0
    elapsed = res.get("elapsed_ms")

    if not plate:
        return fail(res.get("error") or "未识别到车牌", data={"elapsed_ms": elapsed})

    now = timezone.now()
    existing = (
        ParkingRecord.objects.filter(plate=plate, status=ParkingRecord.STATUS_IN)
        .order_by("-entry_time").first()
    )

    base = {
        "plate": plate,
        "confidence": confidence,
        "box": res.get("box"),
        "elapsed_ms": elapsed,
        "low_confidence": confidence < THRESHOLD,
    }

    if existing:
        # 60 秒内重复请求 → 幂等，不重复建单
        if (now - existing.entry_time).total_seconds() < WINDOW:
            return ok({**base, "record": record_to_dict(existing), "idempotent": True,
                       "message": "短时间内重复识别，已忽略"})
        # 已在场再次进场 → 记异常
        services.create_anomaly(
            Anomaly.TYPE_DUPLICATE_ENTRY, plate,
            f"车辆 {plate} 已在场（入场 {existing.entry_time:%Y-%m-%d %H:%M:%S}），再次识别进场",
            existing,
        )
        return ok({**base, "record": record_to_dict(existing), "duplicate": True,
                   "correctable": False,
                   "message": "该车辆已在场，已记录异常"})

    if services.is_lot_full():
        services.create_anomaly(Anomaly.TYPE_FULL, plate, "车位已满，拒绝入场")
        return fail("车位已满，无法入场", data={**base, "full": True})

    record = ParkingRecord(
        plate=plate,
        entry_time=now,
        status=ParkingRecord.STATUS_IN,
        entry_confidence=confidence,
        source=ParkingRecord.SOURCE_AUTO if confidence >= THRESHOLD else ParkingRecord.SOURCE_MANUAL,
        operator=request.user,
    )
    record.vehicle = Vehicle.objects.filter(plate=plate).first()
    _save_capture(record, "entry_image", raw, plate)
    record.save()
    services.log_operation(request.user, "车辆入场", plate)
    return ok({**base, "record": record_to_dict(record), "idempotent": False,
               "image_url": record.entry_image.url if record.entry_image else ""})


@csrf_exempt
@login_required_json
@ajax
def entry_manual(request):
    """入场人工干预：纠正识别错误的车牌，或识别失败时人工录入。"""
    plate = (request.POST.get("plate") or "").strip().upper()
    if not plate:
        return fail("请提供车牌号")
    if not PLATE_PATTERN.match(plate):
        return fail("车牌格式不正确", errors={"plate": ["请输入有效中国车牌号"]})

    raw = None
    uploaded = request.FILES.get("image")
    if uploaded:
        raw = uploaded.read()

    confidence = request.POST.get("confidence")
    try:
        confidence = float(confidence) if confidence not in (None, "") else None
    except (TypeError, ValueError):
        confidence = None

    record_id = request.POST.get("record_id")
    record = None
    if record_id:
        record = ParkingRecord.objects.filter(
            id=record_id, status=ParkingRecord.STATUS_IN
        ).first()

    if record is not None:
        # 纠正刚创建的入场记录车牌
        old_plate = record.plate
        conflict = (
            ParkingRecord.objects.filter(plate=plate, status=ParkingRecord.STATUS_IN)
            .exclude(id=record.id).first()
        )
        if conflict is not None:
            return fail(f"车牌 {plate} 已存在在场记录，请先处理原记录")
        record.plate = plate
        record.vehicle = Vehicle.objects.filter(plate=plate).first()
        record.source = ParkingRecord.SOURCE_MANUAL
        if confidence is not None:
            record.entry_confidence = confidence
        if raw:
            _save_capture(record, "entry_image", raw, plate)
        record.save()
        services.log_operation(
            request.user, "人工纠正入场车牌", plate, f"{old_plate} -> {plate}"
        )
        return ok({"record": record_to_dict(record), "corrected": True})

    existing = (
        ParkingRecord.objects.filter(plate=plate, status=ParkingRecord.STATUS_IN)
        .order_by("-entry_time").first()
    )
    if existing is not None:
        services.create_anomaly(
            Anomaly.TYPE_DUPLICATE_ENTRY, plate,
            f"人工录入时车辆 {plate} 已在场，已记录异常", existing,
        )
        return ok({"record": record_to_dict(existing), "duplicate": True,
                   "message": "该车辆已在场，已记录异常"})

    if services.is_lot_full():
        services.create_anomaly(Anomaly.TYPE_FULL, plate, "车位已满，人工入场被拒绝")
        return fail("车位已满，无法入场")

    record = ParkingRecord(
        plate=plate,
        entry_time=timezone.now(),
        status=ParkingRecord.STATUS_IN,
        entry_confidence=confidence,
        source=ParkingRecord.SOURCE_MANUAL,
        operator=request.user,
    )
    record.vehicle = Vehicle.objects.filter(plate=plate).first()
    if raw:
        _save_capture(record, "entry_image", raw, plate)
    record.save()
    services.log_operation(request.user, "人工录入入场", plate)
    return ok({"record": record_to_dict(record), "corrected": False})


@csrf_exempt
@login_required_json
@ajax
def exit_recognize(request):
    uploaded, raw = _read_image(request)
    if raw is None:
        return fail("未接收到图片")

    res = plate_util.recognize(io.BytesIO(raw))
    plate = res.get("plate")
    confidence = res.get("confidence") or 0.0
    elapsed = res.get("elapsed_ms")

    base = {
        "plate": plate,
        "confidence": confidence,
        "elapsed_ms": elapsed,
        "low_confidence": confidence < THRESHOLD,
        "capture": raw[:0] or "",
    }

    if not plate:
        return fail(res.get("error") or "未识别到车牌，请人工确认", data={"elapsed_ms": elapsed})

    existing = (
        ParkingRecord.objects.filter(plate=plate, status=ParkingRecord.STATUS_IN)
        .order_by("-entry_time").first()
    )

    if existing is None:
        services.create_anomaly(Anomaly.TYPE_NO_ENTRY, plate, "出场识别无匹配入场记录")
        return ok({**base, "no_entry": True,
                   "message": "未找到入场记录，请人工补录入场时间后结算"})

    # 预览费用
    now = timezone.now()
    fee = calc_fee(existing.entry_time, now, services.get_billing_rule(),
                   services.has_active_monthly(plate))
    preview = {"amount": str(fee["amount"]), "minutes": fee["minutes"], "detail": fee["detail_text"]}

    if confidence >= THRESHOLD:
        # 自动结算
        _settle_record(existing, now, fee, raw, confidence, ParkingRecord.SOURCE_AUTO, request.user)
        services.log_operation(request.user, "车辆出场结算", plate)
        return ok({**base, "record": record_to_dict(existing), "preview": preview, "settled": True})

    return ok({**base, "record": record_to_dict(existing), "preview": preview, "settled": False,
               "message": "置信度较低，请人工确认车牌后结算"})


def _settle_record(record, exit_time, fee, raw, confidence, source, user):
    from ..models import ParkingRecord as PR
    record.exit_time = exit_time
    record.duration_minutes = fee["minutes"]
    record.amount = fee["amount"]
    record.billing_detail = fee["detail_text"]
    record.exit_confidence = confidence
    if source:
        record.source = source
    if fee.get("monthly"):
        record.status = PR.STATUS_MONTHLY
    elif fee.get("free"):
        record.status = PR.STATUS_FREE
    else:
        record.status = PR.STATUS_PAID
    if raw:
        _save_capture(record, "exit_image", raw, record.plate)
    record.save()


@csrf_exempt
@login_required_json
@ajax
def exit_settle(request):
    """人工干预结算：纠正识错车牌、补录入场时间或确认低置信结果。"""
    plate = (request.POST.get("plate") or "").strip().upper()
    if not plate:
        return fail("请提供车牌号")
    if not PLATE_PATTERN.match(plate):
        return fail("车牌格式不正确", errors={"plate": ["请输入有效中国车牌号"]})

    record_id = request.POST.get("record_id")
    entry_time_str = request.POST.get("entry_time")
    now = timezone.now()

    candidate = None
    if record_id:
        candidate = ParkingRecord.objects.filter(id=record_id).first()

    record = None
    if candidate is not None and candidate.plate == plate:
        record = candidate
    if record is None:
        record = (
            ParkingRecord.objects.filter(plate=plate, status=ParkingRecord.STATUS_IN)
            .order_by("-entry_time").first()
        )

    # 无匹配记录时可直接按实际车牌结算，但必须补齐入场时间
    entry_time = None
    if record is None:
        if not entry_time_str:
            return fail("无入场记录，请补录入场时间")
        try:
            entry_time = datetime.fromisoformat(entry_time_str)
        except ValueError:
            return fail("入场时间格式错误")

    # 识别车牌错误且已误结算：先在时间窗口内撤销错误的结算
    corrected_from = ""
    if (
        candidate is not None
        and candidate.plate != plate
        and candidate.id != (record.id if record else None)
        and candidate.exit_time is not None
        and candidate.status != ParkingRecord.STATUS_IN
        and (now - candidate.exit_time).total_seconds() <= CORRECTION_WINDOW
    ):
        corrected_from = candidate.plate
        candidate.status = ParkingRecord.STATUS_IN
        candidate.exit_time = None
        candidate.duration_minutes = None
        candidate.amount = 0
        candidate.billing_detail = ""
        candidate.exit_confidence = None
        candidate.exit_image = None
        candidate.save()
        services.log_operation(
            request.user, "撤销误结算", corrected_from, f"车牌纠正为 {plate}"
        )

    backfilled = False
    if record is None:
        record = ParkingRecord(
            plate=plate, entry_time=entry_time, status=ParkingRecord.STATUS_IN,
            source=ParkingRecord.SOURCE_MANUAL, operator=request.user,
        )
        record.vehicle = Vehicle.objects.filter(plate=plate).first()
        record.save()
        services.create_anomaly(Anomaly.TYPE_NO_ENTRY, plate, "人工补录入场时间后结算", record)
        backfilled = True

    raw = None
    uploaded = request.FILES.get("image")
    if uploaded:
        raw = uploaded.read()
    confidence = request.POST.get("confidence")
    try:
        confidence = float(confidence) if confidence not in (None, "") else None
    except (TypeError, ValueError):
        confidence = None

    fee = calc_fee(record.entry_time, now, services.get_billing_rule(),
                   services.has_active_monthly(plate))
    _settle_record(record, now, fee, raw, confidence, ParkingRecord.SOURCE_MANUAL, request.user)
    if corrected_from:
        detail = f"车牌纠正 {corrected_from} -> {plate}"
    elif backfilled:
        detail = "补录入场"
    else:
        detail = "低置信确认"
    services.log_operation(request.user, "人工结算", plate, detail)
    return ok({
        "record": record_to_dict(record),
        "backfilled": backfilled,
        "corrected_from": corrected_from,
    })
