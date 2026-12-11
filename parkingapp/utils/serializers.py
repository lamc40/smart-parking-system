"""模型 → 可序列化 dict（前端 Ajax 用）。"""
import datetime


def _url(field):
    if not field:
        return ""
    try:
        return field.url
    except Exception:
        return ""


def vehicle_to_dict(v):
    return {
        "id": v.id,
        "plate": v.plate,
        "owner": v.owner,
        "phone": v.phone,
        "vehicle_type": v.vehicle_type,
        "photo_url": _url(v.photo),
        "status": v.status,
        "status_text": v.get_status_display(),
        "has_monthly": v.cards.filter(
            status="active", start_date__lte=datetime.date.today(),
            end_date__gte=datetime.date.today(),
        ).exists(),
    }


def monthly_to_dict(c):
    return {
        "id": c.id,
        "plate": c.vehicle.plate,
        "owner": c.vehicle.owner,
        "start_date": c.start_date.isoformat(),
        "end_date": c.end_date.isoformat(),
        "amount": str(c.amount),
        "status": c.status,
        "status_text": c.get_status_display(),
    }


def record_to_dict(r):
    return {
        "id": r.id,
        "plate": r.plate,
        "entry_time": r.entry_time.strftime("%Y-%m-%d %H:%M:%S") if r.entry_time else "",
        "exit_time": r.exit_time.strftime("%Y-%m-%d %H:%M:%S") if r.exit_time else "",
        "duration_minutes": r.duration_minutes or 0,
        "amount": str(r.amount),
        "billing_detail": r.billing_detail,
        "status": r.status,
        "status_text": r.get_status_display(),
        "entry_image_url": _url(r.entry_image),
        "exit_image_url": _url(r.exit_image),
        "entry_confidence": r.entry_confidence,
        "exit_confidence": r.exit_confidence,
        "source": r.source,
        "source_text": r.get_source_display(),
        "operator": r.operator.username if r.operator else "",
    }


def anomaly_to_dict(a):
    return {
        "id": a.id,
        "plate": a.plate,
        "type": a.type,
        "type_text": a.get_type_display(),
        "description": a.description,
        "status": a.status,
        "status_text": a.get_status_display(),
        "handler": a.handler.username if a.handler else "",
        "handled_at": a.handled_at.strftime("%Y-%m-%d %H:%M:%S") if a.handled_at else "",
        "created_at": a.created_at.strftime("%Y-%m-%d %H:%M:%S"),
        "record_id": a.record_id,
    }


def log_to_dict(l):
    return {
        "id": l.id,
        "operator": l.operator.username if l.operator else "",
        "action": l.action,
        "target": l.target,
        "detail": l.detail,
        "created_at": l.created_at.strftime("%Y-%m-%d %H:%M:%S"),
    }
