import re

from django import forms
from .models import Vehicle, MonthlyCard

# 中国车牌：省份简称 + 字母 + 5~6 位字母数字（兼容新能源 8 位）
PLATE_PATTERN = re.compile(
    r"^[京津沪渝冀豫云辽黑湘皖鲁新苏浙赣鄂桂甘晋蒙陕吉闽贵粤青藏川宁琼使领]"
    r"[A-Z][A-Z0-9]{5,6}$"
)


class VehicleForm(forms.ModelForm):
    class Meta:
        model = Vehicle
        fields = ["plate", "owner", "phone", "vehicle_type", "photo", "status"]

    def clean_plate(self):
        plate = self.cleaned_data.get("plate", "").strip().upper()
        if not PLATE_PATTERN.match(plate):
            raise forms.ValidationError("车牌格式不正确，请输入有效中国车牌号")
        return plate


class MonthlyCardForm(forms.ModelForm):
    class Meta:
        model = MonthlyCard
        fields = ["vehicle", "start_date", "end_date", "amount", "status"]

    def clean(self):
        cleaned = super().clean()
        start = cleaned.get("start_date")
        end = cleaned.get("end_date")
        if start and end and end < start:
            self.add_error("end_date", "到期日期不能早于生效日期")
        return cleaned
