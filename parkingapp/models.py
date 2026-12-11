from django.conf import settings
from django.db import models


class UserProfile(models.Model):
    """扩展用户角色。"""

    ROLE_ADMIN = "admin"
    ROLE_COLLECTOR = "collector"
    ROLE_CHOICES = [
        (ROLE_ADMIN, "管理员"),
        (ROLE_COLLECTOR, "收费员"),
    ]

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="profile"
    )
    role = models.CharField("角色", max_length=20, choices=ROLE_CHOICES, default=ROLE_COLLECTOR)
    phone = models.CharField("手机号", max_length=20, blank=True, default="")

    class Meta:
        db_table = "user_profile"
        verbose_name = "用户档案"

    def __str__(self):
        return f"{self.user.username}({self.get_role_display()})"


class Vehicle(models.Model):
    """车辆档案。"""

    STATUS_ACTIVE = "active"
    STATUS_DISABLED = "disabled"
    STATUS_CHOICES = [
        (STATUS_ACTIVE, "在册"),
        (STATUS_DISABLED, "停用"),
    ]

    plate = models.CharField("车牌号", max_length=20, unique=True)
    owner = models.CharField("车主", max_length=30)
    phone = models.CharField("手机号", max_length=20, blank=True, default="")
    vehicle_type = models.CharField("车型", max_length=20, blank=True, default="小型车")
    photo = models.ImageField("车辆照片", upload_to="vehicles/", blank=True, null=True)
    status = models.CharField("状态", max_length=10, choices=STATUS_CHOICES, default=STATUS_ACTIVE)
    created_at = models.DateTimeField("创建时间", auto_now_add=True)

    class Meta:
        db_table = "vehicle"
        ordering = ["-id"]

    def __str__(self):
        return self.plate


class MonthlyCard(models.Model):
    """月卡。"""

    STATUS_ACTIVE = "active"
    STATUS_EXPIRED = "expired"
    STATUS_CHOICES = [
        (STATUS_ACTIVE, "有效"),
        (STATUS_EXPIRED, "已过期"),
    ]

    vehicle = models.ForeignKey(
        Vehicle, on_delete=models.CASCADE, related_name="cards", verbose_name="车辆"
    )
    start_date = models.DateField("生效日期")
    end_date = models.DateField("到期日期")
    amount = models.DecimalField("金额", max_digits=10, decimal_places=2, default=0)
    status = models.CharField("状态", max_length=10, choices=STATUS_CHOICES, default=STATUS_ACTIVE)
    created_at = models.DateTimeField("创建时间", auto_now_add=True)

    class Meta:
        db_table = "monthly_card"
        ordering = ["-id"]

    def __str__(self):
        return f"{self.vehicle.plate} 月卡"


class BillingRule(models.Model):
    """计费规则（单车场单条配置）。"""

    free_minutes = models.IntegerField("免费时长(分钟)", default=15)
    unit_minutes = models.IntegerField("计费单位(分钟)", default=15)
    first_hours = models.IntegerField("首段时长(小时)", default=1)
    first_price = models.DecimalField("首段单价(元)", max_digits=10, decimal_places=2, default=5)
    next_price = models.DecimalField("后续单价(元/小时)", max_digits=10, decimal_places=2, default=2)
    daily_cap = models.DecimalField("单日封顶(元)", max_digits=10, decimal_places=2, default=30)
    updated_at = models.DateTimeField("更新时间", auto_now=True)

    class Meta:
        db_table = "billing_rule"
        verbose_name = "计费规则"

    def __str__(self):
        return "计费规则"


class ParkingLot(models.Model):
    """车场。"""

    name = models.CharField("车场名称", max_length=50)
    total_spots = models.IntegerField("总车位", default=100)
    address = models.CharField("地址", max_length=200, blank=True, default="")
    created_at = models.DateTimeField("创建时间", auto_now_add=True)

    class Meta:
        db_table = "parking_lot"

    def __str__(self):
        return self.name


class ParkingRecord(models.Model):
    """停车记录。"""

    STATUS_IN = "in_parking"
    STATUS_PAID = "paid"
    STATUS_FREE = "free"
    STATUS_MONTHLY = "monthly"
    STATUS_ANOMALY = "anomaly"
    STATUS_CHOICES = [
        (STATUS_IN, "在场"),
        (STATUS_PAID, "已收费"),
        (STATUS_FREE, "免费"),
        (STATUS_MONTHLY, "月卡"),
        (STATUS_ANOMALY, "异常"),
    ]

    SOURCE_AUTO = "auto"
    SOURCE_MANUAL = "manual"
    SOURCE_CHOICES = [
        (SOURCE_AUTO, "自动识别"),
        (SOURCE_MANUAL, "人工录入"),
    ]

    plate = models.CharField("车牌号", max_length=20, db_index=True)
    vehicle = models.ForeignKey(
        Vehicle, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="records", verbose_name="关联车辆",
    )
    entry_time = models.DateTimeField("入场时间", db_index=True)
    exit_time = models.DateTimeField("出场时间", null=True, blank=True)
    duration_minutes = models.IntegerField("停车时长(分钟)", null=True, blank=True)
    amount = models.DecimalField("应收金额", max_digits=10, decimal_places=2, default=0)
    billing_detail = models.TextField("计费明细", blank=True, default="")
    status = models.CharField("状态", max_length=20, choices=STATUS_CHOICES, default=STATUS_IN)
    entry_image = models.ImageField("入口抓拍图", upload_to="entries/%Y%m%d/", blank=True, null=True)
    exit_image = models.ImageField("出口抓拍图", upload_to="exits/%Y%m%d/", blank=True, null=True)
    entry_confidence = models.FloatField("入场置信度", null=True, blank=True)
    exit_confidence = models.FloatField("出场置信度", null=True, blank=True)
    source = models.CharField("来源", max_length=10, choices=SOURCE_CHOICES, default=SOURCE_AUTO)
    operator = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True,
        on_delete=models.SET_NULL, related_name="operated_records", verbose_name="操作员",
    )
    created_at = models.DateTimeField("创建时间", auto_now_add=True)

    class Meta:
        db_table = "parking_record"
        ordering = ["-id"]

    def __str__(self):
        return f"{self.plate} {self.get_status_display()}"


class Anomaly(models.Model):
    """异常台账。"""

    TYPE_NO_ENTRY = "no_entry"
    TYPE_DUPLICATE_ENTRY = "duplicate_entry"
    TYPE_TIMEOUT = "timeout"
    TYPE_LOW_CONFIDENCE = "low_confidence"
    TYPE_FULL = "full"
    TYPE_CHOICES = [
        (TYPE_NO_ENTRY, "无入场记录"),
        (TYPE_DUPLICATE_ENTRY, "重复入场"),
        (TYPE_TIMEOUT, "超时未出场"),
        (TYPE_LOW_CONFIDENCE, "识别低置信"),
        (TYPE_FULL, "车位已满"),
    ]

    STATUS_PENDING = "pending"
    STATUS_HANDLED = "handled"
    STATUS_CHOICES = [
        (STATUS_PENDING, "待处理"),
        (STATUS_HANDLED, "已处理"),
    ]

    record = models.ForeignKey(
        ParkingRecord, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="anomalies", verbose_name="关联记录",
    )
    plate = models.CharField("车牌号", max_length=20, blank=True, default="")
    type = models.CharField("异常类型", max_length=30, choices=TYPE_CHOICES)
    description = models.TextField("说明", blank=True, default="")
    status = models.CharField("处理状态", max_length=10, choices=STATUS_CHOICES, default=STATUS_PENDING)
    handler = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True,
        on_delete=models.SET_NULL, related_name="handled_anomalies", verbose_name="处理人",
    )
    handled_at = models.DateTimeField("处理时间", null=True, blank=True)
    created_at = models.DateTimeField("创建时间", auto_now_add=True)

    class Meta:
        db_table = "anomaly"
        ordering = ["-id"]

    def __str__(self):
        return f"{self.get_type_display()} {self.plate}"


class OperationLog(models.Model):
    """操作日志。"""

    operator = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True,
        on_delete=models.SET_NULL, related_name="logs", verbose_name="操作人",
    )
    action = models.CharField("动作", max_length=30)
    target = models.CharField("对象", max_length=100, blank=True, default="")
    detail = models.TextField("明细", blank=True, default="")
    created_at = models.DateTimeField("时间", auto_now_add=True)

    class Meta:
        db_table = "operation_log"
        ordering = ["-id"]

    def __str__(self):
        return f"{self.action} {self.target}"
