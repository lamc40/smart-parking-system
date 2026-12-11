import random
from datetime import timedelta

from django.contrib.auth.models import User
from django.core.management.base import BaseCommand
from django.utils import timezone

from ...models import ParkingRecord, Vehicle
from ...utils.billing import calc_fee
from ...utils import services


class Command(BaseCommand):
    help = "灌入最近 7 天的示例停车记录，便于看板演示"

    def handle(self, *args, **options):
        plates = list(Vehicle.objects.values_list("plate", flat=True))
        if not plates:
            self.stderr.write("请先初始化车辆（init_data）"); return
        operator = User.objects.first()
        now = timezone.now()
        rule = services.get_billing_rule()
        count = 0
        for _ in range(40):
            plate = random.choice(plates)
            days_ago = random.randint(0, 6)
            entry = now - timedelta(days=days_ago, hours=random.randint(0, 23), minutes=random.randint(0, 59))
            duration_min = random.choice([5, 12, 20, 35, 60, 75, 90, 120, 180, 300])
            exit_ = entry + timedelta(minutes=duration_min)
            if exit_ > now:
                continue
            fee = calc_fee(entry, exit_, rule, services.has_active_monthly(plate))
            rec = ParkingRecord(
                plate=plate, entry_time=entry, exit_time=exit_,
                duration_minutes=fee["minutes"], amount=fee["amount"],
                billing_detail=fee["detail_text"], source=ParkingRecord.SOURCE_AUTO,
                operator=operator,
            )
            if fee.get("monthly"):
                rec.status = ParkingRecord.STATUS_MONTHLY
            elif fee.get("free"):
                rec.status = ParkingRecord.STATUS_FREE
            else:
                rec.status = ParkingRecord.STATUS_PAID
            rec.vehicle = Vehicle.objects.filter(plate=plate).first()
            rec.save()
            count += 1
        # 一条在场记录
        if plates:
            ParkingRecord.objects.get_or_create(
                plate=plates[0], status=ParkingRecord.STATUS_IN,
                defaults={"entry_time": now - timedelta(minutes=30), "operator": operator,
                          "vehicle": Vehicle.objects.filter(plate=plates[0]).first()},
            )
        self.stdout.write(self.style.SUCCESS(f"已生成 {count} 条历史记录"))
