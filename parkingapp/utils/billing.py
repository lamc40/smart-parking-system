"""计费规则纯函数：所有参数来自 BillingRule，视图不写死规则。"""
import math
from datetime import datetime, time, timedelta
from decimal import Decimal


def _round_up(value, unit):
    if unit <= 0:
        return value
    return int(math.ceil(value / unit)) * unit


def calc_fee(entry_time, exit_time, rule, is_monthly_valid=False):
    """计算停车费用。

    :param entry_time: datetime 入场
    :param exit_time: datetime 出场
    :param rule: BillingRule 实例
    :param is_monthly_valid: 是否有效月卡
    :return: dict(amount Decimal, minutes int, detail_text str, free bool)
    """
    delta = (exit_time - entry_time).total_seconds()
    total_minutes = max(0, int(math.ceil(delta / 60)))

    if is_monthly_valid:
        return {
            "amount": Decimal("0.00"),
            "minutes": total_minutes,
            "detail_text": "月卡有效，免收停车费",
            "free": False,
            "monthly": True,
        }

    if total_minutes <= int(rule.free_minutes):
        return {
            "amount": Decimal("0.00"),
            "minutes": total_minutes,
            "detail_text": f"停车 {total_minutes} 分钟，在免费时长 {rule.free_minutes} 分钟内",
            "free": True,
            "monthly": False,
        }

    unit = int(rule.unit_minutes)
    first_minutes = int(rule.first_hours) * 60
    first_price = Decimal(str(rule.first_price))
    next_price = Decimal(str(rule.next_price))
    daily_cap = Decimal(str(rule.daily_cap))

    # 免费时长是阈值（≤ free 免费）；超过后从入场开始计首小时，不抵扣免费时长。
    # 按自然日拆分，跨天分别计算并各自封顶。
    days = []
    d = entry_time.date()
    end_date = exit_time.date()
    while d <= end_date:
        days.append(d)
        d += timedelta(days=1)

    total_amount = Decimal("0.00")
    detail_parts = []

    for day in days:
        day_start = datetime.combine(day, time.min)
        day_end = datetime.combine(day + timedelta(days=1), time.min)  # 次日零点（排他）
        seg_start = max(entry_time, day_start)
        seg_end = min(exit_time, day_end)
        seg_seconds = (seg_end - seg_start).total_seconds()
        seg_minutes = max(0, int(math.ceil(seg_seconds / 60)))

        if seg_minutes <= 0:
            continue

        rounded = _round_up(seg_minutes, unit)
        if rounded <= first_minutes:
            day_amount = first_price
        else:
            extra = rounded - first_minutes
            extra_hours = int(math.ceil(extra / 60))
            day_amount = first_price + Decimal(extra_hours) * next_price

        if day_amount > daily_cap:
            day_amount = daily_cap

        total_amount += day_amount
        detail_parts.append(f"{day}: {rounded}分钟，应收{day_amount}元")

    return {
        "amount": total_amount.quantize(Decimal("0.01")),
        "minutes": total_minutes,
        "detail_text": "；".join(detail_parts),
        "free": False,
        "monthly": False,
    }
