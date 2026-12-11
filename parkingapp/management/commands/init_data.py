from datetime import date, timedelta

from django.contrib.auth.models import User
from django.core.management.base import BaseCommand

from ...models import (
    BillingRule, MonthlyCard, ParkingLot, UserProfile, Vehicle,
)


class Command(BaseCommand):
    help = "初始化默认数据：账号、车场、计费规则、示例车辆与月卡"

    def handle(self, *args, **options):
        # 账号
        admin, _ = User.objects.get_or_create(
            username="admin", defaults={"is_staff": True, "is_superuser": True}
        )
        admin.set_password("admin123456"); admin.save()
        UserProfile.objects.get_or_create(user=admin, defaults={"role": UserProfile.ROLE_ADMIN})

        collector, _ = User.objects.get_or_create(username="collector", defaults={"is_staff": True})
        collector.set_password("collector123456"); collector.save()
        UserProfile.objects.get_or_create(user=collector, defaults={"role": UserProfile.ROLE_COLLECTOR})

        # 车场 & 计费规则
        ParkingLot.objects.get_or_create(
            name="园区停车场", defaults={"total_spots": 100, "address": "园区南门"}
        )
        BillingRule.objects.get_or_create(
            id=1,
            defaults={
                "free_minutes": 15, "unit_minutes": 15, "first_hours": 1,
                "first_price": 5, "next_price": 2, "daily_cap": 30,
            },
        )

        # 示例车辆
        samples = [
            ("京A12345", "张三", "小型车"),
            ("京B88888", "李四", "小型车"),
            ("沪C66666", "王五", "新能源车"),
            ("粤A99999", "赵六", "大型车"),
        ]
        for plate, owner, vtype in samples:
            Vehicle.objects.get_or_create(
                plate=plate, defaults={"owner": owner, "vehicle_type": vtype, "status": Vehicle.STATUS_ACTIVE}
            )

        # 示例月卡（京A12345）
        v = Vehicle.objects.get(plate="京A12345")
        today = date.today()
        MonthlyCard.objects.get_or_create(
            vehicle=v, start_date=today - timedelta(days=10),
            defaults={"end_date": today + timedelta(days=20), "amount": 300, "status": MonthlyCard.STATUS_ACTIVE},
        )

        self.stdout.write(self.style.SUCCESS("初始化完成：admin/admin123456, collector/collector123456"))
