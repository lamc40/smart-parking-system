"""智慧停车管理系统核心业务测试。

覆盖：计费规则、登录验证码、车辆档案、月卡与导入、进出场、记录导出、
统计看板、异常处理与操作日志。
"""
import datetime
import shutil
import tempfile
from decimal import Decimal
from io import BytesIO
from unittest.mock import patch

from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.utils import timezone
from openpyxl import Workbook, load_workbook
from PIL import Image

from .models import (
    Anomaly,
    BillingRule,
    MonthlyCard,
    OperationLog,
    ParkingLot,
    ParkingRecord,
    Vehicle,
)
from .utils import services
from .utils.billing import calc_fee

TEMP_MEDIA_ROOT = tempfile.mkdtemp()


def tearDownModule():
    shutil.rmtree(TEMP_MEDIA_ROOT, ignore_errors=True)


def make_rule(**overrides):
    data = {
        "free_minutes": 15,
        "unit_minutes": 15,
        "first_hours": 1,
        "first_price": 5,
        "next_price": 2,
        "daily_cap": 30,
    }
    data.update(overrides)
    return BillingRule.objects.create(**data)


def image_upload():
    buf = BytesIO()
    Image.new("RGB", (32, 32), (200, 200, 200)).save(buf, "JPEG")
    return SimpleUploadedFile("car.jpg", buf.getvalue(), content_type="image/jpeg")


def fixed_now():
    """固定到今天的 14:00，避免跨自然日导致计费用例不稳定。"""
    return datetime.datetime.combine(timezone.now().date(), datetime.time(14, 0))


def recognize_result(plate="京A88888", confidence=0.95, error=None):
    return {
        "plate": plate,
        "confidence": confidence,
        "box": [0, 0, 10, 10],
        "elapsed_ms": 12,
        "error": error,
    }


class BillingTests(TestCase):
    """AC-6：计费规则边界值。"""

    def setUp(self):
        self.rule = make_rule()
        self.entry = datetime.datetime(2026, 1, 1, 0, 0)

    def fee(self, minutes, is_monthly=False, rule=None):
        return calc_fee(
            self.entry,
            self.entry + datetime.timedelta(minutes=minutes),
            rule or self.rule,
            is_monthly,
        )

    def test_free_within_15_minutes(self):
        for minutes in (0, 10, 15):
            res = self.fee(minutes)
            self.assertEqual(res["amount"], Decimal("0.00"))
            self.assertTrue(res["free"])

    def test_first_hour(self):
        self.assertEqual(self.fee(16)["amount"], Decimal("5.00"))
        self.assertEqual(self.fee(60)["amount"], Decimal("5.00"))

    def test_next_hour_rounded_up_by_15_minutes(self):
        # 75 分钟 → 90 分钟计费：首小时 5 + 后续 1 小时 2
        self.assertEqual(self.fee(75)["amount"], Decimal("7.00"))
        # 61 分钟 → 75 分钟，仍按后续 1 小时
        self.assertEqual(self.fee(61)["amount"], Decimal("7.00"))

    def test_daily_cap(self):
        self.assertEqual(self.fee(24 * 60)["amount"], Decimal("30.00"))

    def test_cross_day_charged_per_day(self):
        # 第一天满 24 小时封顶 30，第二天 1 小时 5
        days = datetime.timedelta(hours=25)
        res = calc_fee(self.entry, self.entry + days, self.rule)
        self.assertEqual(res["amount"], Decimal("35.00"))
        self.assertEqual(res["minutes"], 25 * 60)
        self.assertIn("2026-01-01", res["detail_text"])
        self.assertIn("2026-01-02", res["detail_text"])

    def test_monthly_is_free(self):
        res = self.fee(300, is_monthly=True)
        self.assertEqual(res["amount"], Decimal("0.00"))
        self.assertTrue(res["monthly"])

    def test_rule_is_configurable(self):
        rule = make_rule(free_minutes=0, first_price=10, next_price=3, daily_cap=100)
        self.assertEqual(self.fee(30, rule=rule)["amount"], Decimal("10.00"))
        self.assertEqual(self.fee(90, rule=rule)["amount"], Decimal("13.00"))


class AuthTests(TestCase):
    """AC-1：登录、验证码与未登录跳转。"""

    def setUp(self):
        self.user = User.objects.create_user(username="tester", password="pass123456")

    def test_anonymous_page_redirects_to_login(self):
        resp = self.client.get("/records/")
        self.assertEqual(resp.status_code, 302)
        self.assertIn("/login/", resp.url)

    def test_anonymous_api_returns_json_401(self):
        resp = self.client.get("/api/vehicles/")
        self.assertEqual(resp.status_code, 401)
        self.assertFalse(resp.json()["status"])

    def test_captcha_sets_session(self):
        resp = self.client.get("/captcha/")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp["Content-Type"], "image/png")
        self.assertEqual(len(self.client.session["captcha"]), 4)

    def test_login_success(self):
        self.client.get("/captcha/")
        code = self.client.session["captcha"]
        resp = self.client.post(
            "/login/",
            {"username": "tester", "password": "pass123456", "captcha": code},
        )
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(resp.url, "/entry/")
        self.assertEqual(self.client.get("/records/").status_code, 200)

    def test_login_wrong_captcha(self):
        self.client.get("/captcha/")
        resp = self.client.post(
            "/login/",
            {"username": "tester", "password": "pass123456", "captcha": "XXXX"},
        )
        self.assertEqual(resp.status_code, 200)
        self.assertIn("验证码错误", resp.content.decode())
        self.assertEqual(self.client.get("/records/").status_code, 302)


class VehicleApiTests(TestCase):
    """AC-3：车辆档案 CRUD、校验、搜索分页。"""

    def setUp(self):
        self.user = User.objects.create_user(username="admin", password="pass123456")
        self.client.force_login(self.user)

    def test_create_invalid_plate_returns_field_errors(self):
        resp = self.client.post("/api/vehicles/create/", {"plate": "123", "owner": "张三"})
        body = resp.json()
        self.assertFalse(body["status"])
        self.assertIn("plate", body["errors"])

    def test_create_and_update_and_delete(self):
        resp = self.client.post(
            "/api/vehicles/create/",
            {"plate": "京A12345", "owner": "张三", "phone": "13800000000",
             "vehicle_type": "小型车", "status": "active"},
        )
        body = resp.json()
        self.assertTrue(body["status"])
        vid = body["data"]["id"]
        self.assertTrue(Vehicle.objects.filter(id=vid).exists())

        resp = self.client.post(
            f"/api/vehicles/{vid}/",
            {"plate": "京A12345", "owner": "李四", "status": "active"},
        )
        self.assertTrue(resp.json()["status"])
        self.assertEqual(Vehicle.objects.get(id=vid).owner, "李四")

        resp = self.client.delete(f"/api/vehicles/{vid}/")
        self.assertTrue(resp.json()["status"])
        self.assertFalse(Vehicle.objects.filter(id=vid).exists())

    def test_search_and_pagination_keep_conditions(self):
        for i in range(6):
            Vehicle.objects.create(plate=f"京A1000{i}", owner="张三")
        Vehicle.objects.create(plate="沪B10000", owner="李四")

        resp = self.client.get("/api/vehicles/", {"q": "京A", "page": 2, "page_size": 2})
        body = resp.json()
        self.assertTrue(body["status"])
        self.assertEqual(len(body["data"]["items"]), 2)
        self.assertEqual(body["data"]["pagination"]["total"], 6)
        self.assertEqual(body["data"]["pagination"]["page"], 2)
        self.assertTrue(all("京A" in v["plate"] for v in body["data"]["items"]))


class MonthlyCardTests(TestCase):
    """AC-4：月卡日期校验、有效期判断与 Excel 导入。"""

    def setUp(self):
        self.user = User.objects.create_user(username="admin", password="pass123456")
        self.client.force_login(self.user)
        self.vehicle = Vehicle.objects.create(plate="京A12345", owner="张三")

    def test_end_before_start_returns_field_error(self):
        resp = self.client.post(
            "/api/monthly/create/",
            {"vehicle": self.vehicle.id, "start_date": "2026-05-01",
             "end_date": "2026-04-01", "amount": "300", "status": "active"},
        )
        body = resp.json()
        self.assertFalse(body["status"])
        self.assertIn("end_date", body["errors"])

    def test_active_monthly_detection(self):
        today = datetime.date.today()
        card = MonthlyCard.objects.create(
            vehicle=self.vehicle, start_date=today - datetime.timedelta(days=1),
            end_date=today + datetime.timedelta(days=29), amount=300,
        )
        self.assertTrue(services.has_active_monthly("京A12345"))
        card.end_date = today - datetime.timedelta(days=1)
        card.save()
        self.assertFalse(services.has_active_monthly("京A12345"))

    def test_excel_import_statistics(self):
        today = datetime.date.today()
        MonthlyCard.objects.create(
            vehicle=self.vehicle, start_date=today, end_date=today + datetime.timedelta(days=30),
            amount=300,
        )
        new_vehicle = Vehicle.objects.create(plate="京B12345", owner="李四")

        wb = Workbook()
        ws = wb.active
        ws.append(["车牌号", "生效日期", "到期日期", "金额"])
        ws.append(["京A12345", today, today + datetime.timedelta(days=30), 300])
        ws.append(["京B12345", today, today + datetime.timedelta(days=30), 300])
        ws.append(["京C99999", today, today + datetime.timedelta(days=30), 300])
        ws.append(["京B12345", "2026-05-01", "2026-04-01", 300])
        buf = BytesIO()
        wb.save(buf)

        resp = self.client.post(
            "/api/monthly/import/",
            {"file": SimpleUploadedFile("cards.xlsx", buf.getvalue())},
        )
        body = resp.json()["data"]
        self.assertEqual(body["success"], 1)
        self.assertEqual(body["skipped"], 1)
        self.assertEqual(len(body["errors"]), 2)
        self.assertTrue(MonthlyCard.objects.filter(vehicle=new_vehicle).exists())
        self.assertTrue(OperationLog.objects.filter(action="导入月卡").exists())


@override_settings(MEDIA_ROOT=TEMP_MEDIA_ROOT)
class AccessFlowTests(TestCase):
    """AC-5 / AC-6 / AC-7：入场识别、幂等、异常、出场计费与人工结算。"""

    def setUp(self):
        self.user = User.objects.create_user(username="collector", password="pass123456")
        self.client.force_login(self.user)
        self.rule = make_rule()
        self.lot = services.get_default_lot()
        self.lot.total_spots = 100
        self.lot.save()

    def mock_recognize(self, **kwargs):
        return patch(
            "parkingapp.views.access.plate_util.recognize",
            return_value=recognize_result(**kwargs),
        )

    def test_entry_creates_record_and_capture(self):
        with self.mock_recognize():
            resp = self.client.post("/api/entry/recognize/", {"image": image_upload()})
        body = resp.json()
        self.assertTrue(body["status"])
        record = ParkingRecord.objects.get()
        self.assertEqual(record.plate, "京A88888")
        self.assertEqual(record.status, ParkingRecord.STATUS_IN)
        self.assertTrue(record.entry_image)
        self.assertTrue(body["data"]["record"]["entry_image_url"])
        self.assertTrue(OperationLog.objects.filter(action="车辆入场").exists())

    def test_entry_is_idempotent_within_window(self):
        with self.mock_recognize():
            self.client.post("/api/entry/recognize/", {"image": image_upload()})
            resp = self.client.post("/api/entry/recognize/", {"image": image_upload()})
        body = resp.json()
        self.assertTrue(body["status"])
        self.assertTrue(body["data"]["idempotent"])
        self.assertEqual(ParkingRecord.objects.count(), 1)

    def test_duplicate_entry_creates_anomaly(self):
        ParkingRecord.objects.create(
            plate="京A88888",
            entry_time=timezone.now() - datetime.timedelta(minutes=5),
            status=ParkingRecord.STATUS_IN,
        )
        with self.mock_recognize():
            resp = self.client.post("/api/entry/recognize/", {"image": image_upload()})
        body = resp.json()
        self.assertTrue(body["data"]["duplicate"])
        self.assertFalse(body["data"]["correctable"])
        self.assertEqual(ParkingRecord.objects.count(), 1)
        self.assertTrue(
            Anomaly.objects.filter(type=Anomaly.TYPE_DUPLICATE_ENTRY).exists()
        )

    def test_full_lot_rejects_entry(self):
        self.lot.total_spots = 0
        self.lot.save()
        with self.mock_recognize():
            resp = self.client.post("/api/entry/recognize/", {"image": image_upload()})
        body = resp.json()
        self.assertFalse(body["status"])
        self.assertTrue(body["data"]["full"])
        self.assertFalse(ParkingRecord.objects.exists())
        self.assertTrue(Anomaly.objects.filter(type=Anomaly.TYPE_FULL).exists())

    def test_exit_settles_with_billing(self):
        now = fixed_now()
        record = ParkingRecord.objects.create(
            plate="京A88888",
            entry_time=now - datetime.timedelta(minutes=75),
            status=ParkingRecord.STATUS_IN,
        )
        with self.mock_recognize(), patch(
            "parkingapp.views.access.timezone.now", return_value=now
        ):
            resp = self.client.post("/api/exit/recognize/", {"image": image_upload()})
        body = resp.json()
        self.assertTrue(body["status"])
        self.assertTrue(body["data"]["settled"])
        record.refresh_from_db()
        self.assertEqual(record.status, ParkingRecord.STATUS_PAID)
        self.assertEqual(record.amount, Decimal("7.00"))
        self.assertEqual(record.duration_minutes, 75)
        self.assertIsNotNone(record.exit_time)
        self.assertTrue(record.billing_detail)

    def test_monthly_exit_is_free(self):
        today = datetime.date.today()
        vehicle = Vehicle.objects.create(plate="京A88888", owner="张三")
        MonthlyCard.objects.create(
            vehicle=vehicle, start_date=today - datetime.timedelta(days=1),
            end_date=today + datetime.timedelta(days=30), amount=300,
        )
        now = fixed_now()
        record = ParkingRecord.objects.create(
            plate="京A88888",
            entry_time=now - datetime.timedelta(hours=2),
            status=ParkingRecord.STATUS_IN,
        )
        with self.mock_recognize(), patch(
            "parkingapp.views.access.timezone.now", return_value=now
        ):
            resp = self.client.post("/api/exit/recognize/", {"image": image_upload()})
        self.assertTrue(resp.json()["status"])
        record.refresh_from_db()
        self.assertEqual(record.status, ParkingRecord.STATUS_MONTHLY)
        self.assertEqual(record.amount, Decimal("0.00"))

    def test_exit_without_entry_creates_anomaly(self):
        with self.mock_recognize(plate="京A00000"):
            resp = self.client.post("/api/exit/recognize/", {"image": image_upload()})
        body = resp.json()
        self.assertTrue(body["status"])
        self.assertTrue(body["data"]["no_entry"])
        self.assertTrue(Anomaly.objects.filter(type=Anomaly.TYPE_NO_ENTRY).exists())

    def test_low_confidence_exit_requires_confirmation(self):
        record = ParkingRecord.objects.create(
            plate="京A88888",
            entry_time=timezone.now() - datetime.timedelta(minutes=30),
            status=ParkingRecord.STATUS_IN,
        )
        with self.mock_recognize(confidence=0.5):
            resp = self.client.post("/api/exit/recognize/", {"image": image_upload()})
        self.assertFalse(resp.json()["data"]["settled"])
        record.refresh_from_db()
        self.assertEqual(record.status, ParkingRecord.STATUS_IN)

    def test_manual_settle_backfills_entry_time(self):
        now = fixed_now()
        entry = now - datetime.timedelta(hours=2)
        with patch("parkingapp.views.access.timezone.now", return_value=now):
            resp = self.client.post(
                "/api/exit/settle/",
                {"plate": "京B99999", "entry_time": entry.strftime("%Y-%m-%dT%H:%M:%S")},
            )
        body = resp.json()
        self.assertTrue(body["status"])
        self.assertTrue(body["data"]["backfilled"])
        record = ParkingRecord.objects.get(plate="京B99999")
        self.assertEqual(record.source, ParkingRecord.SOURCE_MANUAL)
        self.assertEqual(record.status, ParkingRecord.STATUS_PAID)
        self.assertEqual(record.amount, Decimal("7.00"))
        self.assertTrue(OperationLog.objects.filter(action="人工结算").exists())

    def test_view_exception_returns_status_false_with_http_200(self):
        ParkingRecord.objects.create(
            plate="京A88888",
            entry_time=timezone.now() - datetime.timedelta(minutes=30),
            status=ParkingRecord.STATUS_IN,
        )
        with self.mock_recognize(), patch(
            "parkingapp.views.access.services.get_billing_rule",
            side_effect=RuntimeError("boom"),
        ):
            resp = self.client.post("/api/exit/recognize/", {"image": image_upload()})
        self.assertEqual(resp.status_code, 200)
        self.assertFalse(resp.json()["status"])

    def test_entry_manual_corrects_wrong_plate(self):
        with self.mock_recognize():
            self.client.post("/api/entry/recognize/", {"image": image_upload()})
        record = ParkingRecord.objects.get()

        resp = self.client.post(
            "/api/entry/manual/",
            {"plate": "京B88888", "record_id": record.id, "image": image_upload()},
        )
        body = resp.json()
        self.assertTrue(body["status"])
        self.assertTrue(body["data"]["corrected"])
        record.refresh_from_db()
        self.assertEqual(record.plate, "京B88888")
        self.assertEqual(record.source, ParkingRecord.SOURCE_MANUAL)
        self.assertEqual(ParkingRecord.objects.count(), 1)
        self.assertTrue(OperationLog.objects.filter(action="人工纠正入场车牌").exists())

    def test_entry_manual_creates_record_when_recognition_failed(self):
        resp = self.client.post("/api/entry/manual/", {"plate": "京B88888"})
        body = resp.json()
        self.assertTrue(body["status"])
        self.assertFalse(body["data"]["corrected"])
        record = ParkingRecord.objects.get()
        self.assertEqual(record.plate, "京B88888")
        self.assertEqual(record.source, ParkingRecord.SOURCE_MANUAL)
        self.assertTrue(OperationLog.objects.filter(action="人工录入入场").exists())

    def test_entry_manual_rejects_invalid_plate(self):
        resp = self.client.post("/api/entry/manual/", {"plate": "123"})
        body = resp.json()
        self.assertFalse(body["status"])
        self.assertIn("plate", body["errors"])
        self.assertFalse(ParkingRecord.objects.exists())

    def test_exit_correction_reopens_wrongly_settled_record(self):
        now = fixed_now()
        wrong = ParkingRecord.objects.create(
            plate="京A88888", entry_time=now - datetime.timedelta(minutes=75),
            status=ParkingRecord.STATUS_IN,
        )
        right = ParkingRecord.objects.create(
            plate="京B88888", entry_time=now - datetime.timedelta(minutes=150),
            status=ParkingRecord.STATUS_IN,
        )
        with self.mock_recognize(), patch(
            "parkingapp.views.access.timezone.now", return_value=now
        ):
            resp = self.client.post("/api/exit/recognize/", {"image": image_upload()})
        self.assertTrue(resp.json()["data"]["settled"])
        wrong.refresh_from_db()
        self.assertEqual(wrong.status, ParkingRecord.STATUS_PAID)

        with patch("parkingapp.views.access.timezone.now", return_value=now):
            resp = self.client.post(
                "/api/exit/settle/",
                {"plate": "京B88888", "record_id": wrong.id},
            )
        body = resp.json()
        self.assertTrue(body["status"])
        self.assertEqual(body["data"]["corrected_from"], "京A88888")

        wrong.refresh_from_db()
        right.refresh_from_db()
        self.assertEqual(wrong.status, ParkingRecord.STATUS_IN)
        self.assertIsNone(wrong.exit_time)
        self.assertEqual(wrong.amount, Decimal("0.00"))
        self.assertEqual(right.status, ParkingRecord.STATUS_PAID)
        self.assertEqual(right.amount, Decimal("9.00"))
        self.assertTrue(OperationLog.objects.filter(action="撤销误结算").exists())

    def test_exit_settle_requires_entry_time_when_no_record(self):
        resp = self.client.post("/api/exit/settle/", {"plate": "京C55555"})
        self.assertFalse(resp.json()["status"])
        self.assertFalse(ParkingRecord.objects.exists())

        now = fixed_now()
        entry = now - datetime.timedelta(minutes=30)
        with patch("parkingapp.views.access.timezone.now", return_value=now):
            resp = self.client.post(
                "/api/exit/settle/",
                {"plate": "京C55555", "entry_time": entry.strftime("%Y-%m-%dT%H:%M:%S")},
            )
        body = resp.json()
        self.assertTrue(body["status"])
        self.assertTrue(body["data"]["backfilled"])
        self.assertEqual(ParkingRecord.objects.get().plate, "京C55555")

    def test_exit_settle_rejects_invalid_plate(self):
        resp = self.client.post("/api/exit/settle/", {"plate": "123"})
        body = resp.json()
        self.assertFalse(body["status"])
        self.assertIn("plate", body["errors"])


class RecordTests(TestCase):
    """AC-8：停车记录筛选与 Excel 导出。"""

    def setUp(self):
        self.user = User.objects.create_user(username="admin", password="pass123456")
        self.client.force_login(self.user)
        today = timezone.now().date()
        base = datetime.datetime.combine(today, datetime.time(8, 0))
        ParkingRecord.objects.create(
            plate="京A11111", entry_time=base, exit_time=base + datetime.timedelta(hours=1),
            duration_minutes=60, amount=Decimal("5.00"), status=ParkingRecord.STATUS_PAID,
        )
        ParkingRecord.objects.create(
            plate="京B22222", entry_time=base, exit_time=base + datetime.timedelta(minutes=10),
            duration_minutes=10, amount=Decimal("0.00"), status=ParkingRecord.STATUS_FREE,
        )
        ParkingRecord.objects.create(
            plate="京C33333", entry_time=base, status=ParkingRecord.STATUS_IN,
        )

    def test_filter_by_plate_and_status(self):
        resp = self.client.get("/api/records/", {"q": "京A", "status": "paid"})
        items = resp.json()["data"]["items"]
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["plate"], "京A11111")
        self.assertEqual(items[0]["status_text"], "已收费")

    def test_export_matches_filter(self):
        resp = self.client.get("/api/records/export/", {"status": "paid"})
        self.assertEqual(resp.status_code, 200)
        self.assertIn("attachment", resp["Content-Disposition"])
        wb = load_workbook(BytesIO(resp.content))
        ws = wb.active
        self.assertEqual(ws.max_row, 2)  # 表头 + 1 条
        self.assertEqual(ws.cell(row=2, column=2).value, "京A11111")
        self.assertEqual(ws.cell(row=2, column=7).value, "已收费")


class DashboardAndAnomalyTests(TestCase):
    """AC-9 / AC-10：看板聚合与异常处理。"""

    def setUp(self):
        self.user = User.objects.create_user(username="admin", password="pass123456")
        self.client.force_login(self.user)
        self.lot = services.get_default_lot()
        self.lot.total_spots = 10
        self.lot.save()

        today = timezone.now().date()
        base = datetime.datetime.combine(today, datetime.time(8, 0))
        ParkingRecord.objects.create(
            plate="京A11111", entry_time=base, exit_time=base + datetime.timedelta(hours=1),
            duration_minutes=60, amount=Decimal("7.00"), status=ParkingRecord.STATUS_PAID,
        )
        ParkingRecord.objects.create(
            plate="京B22222", entry_time=base, status=ParkingRecord.STATUS_IN,
        )
        self.anomaly = Anomaly.objects.create(
            type=Anomaly.TYPE_TIMEOUT, plate="京B22222", description="超时未出场",
        )

    def test_dashboard_metrics(self):
        data = self.client.get("/api/stats/summary/").json()["data"]
        self.assertEqual(data["today_entry"], 2)
        self.assertEqual(data["today_exit"], 1)
        self.assertEqual(data["in_parking"], 1)
        self.assertEqual(data["total_spots"], 10)
        self.assertEqual(data["occupancy"], 10.0)
        self.assertEqual(data["today_revenue"], 7.0)
        self.assertEqual(data["pending_anomaly"], 1)
        self.assertEqual(len(data["trend"]["labels"]), 7)
        self.assertEqual(sum(data["hourly"]), 2)

    def test_handle_anomaly(self):
        resp = self.client.post(f"/api/anomalies/{self.anomaly.id}/handle/")
        self.assertTrue(resp.json()["status"])
        self.anomaly.refresh_from_db()
        self.assertEqual(self.anomaly.status, Anomaly.STATUS_HANDLED)
        self.assertEqual(self.anomaly.handler, self.user)
        self.assertIsNotNone(self.anomaly.handled_at)
        data = self.client.get("/api/stats/summary/").json()["data"]
        self.assertEqual(data["pending_anomaly"], 0)


class PageAndLogTests(TestCase):
    """AC-2 / AC-11：页面可访问、静态资源与操作日志。"""

    def setUp(self):
        self.user = User.objects.create_user(username="admin", password="pass123456")
        self.client.force_login(self.user)

    def test_pages_render(self):
        for path in (
            "/entry/", "/exit/", "/records/", "/vehicles/",
            "/monthly/", "/dashboard/", "/anomalies/", "/logs/",
        ):
            resp = self.client.get(path)
            self.assertEqual(resp.status_code, 200, path)
            self.assertContains(resp, "智慧停车管理系统")

    def test_root_redirects(self):
        resp = self.client.get("/")
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(resp.url, "/entry/")

    def test_operation_log_written_and_listed(self):
        Vehicle.objects.create(plate="京A12345", owner="张三")
        OperationLog.objects.create(operator=self.user, action="新增车辆", target="京A12345")
        items = self.client.get("/api/logs/").json()["data"]["items"]
        self.assertTrue(items)
        self.assertEqual(items[0]["action"], "新增车辆")
        self.assertEqual(items[0]["operator"], "admin")
