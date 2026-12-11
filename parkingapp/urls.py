from django.urls import path
from .views import auth, pages, vehicle, monthly, access, record, stats, anomaly, log_view

urlpatterns = [
    path("", pages.root),
    path("login/", auth.login_view, name="login"),
    path("logout/", auth.logout_view, name="logout"),
    path("captcha/", auth.captcha_image, name="captcha"),

    path("entry/", pages.entry_page, name="entry"),
    path("exit/", pages.exit_page, name="exit"),
    path("records/", pages.records_page, name="records"),
    path("vehicles/", pages.vehicles_page, name="vehicles"),
    path("monthly/", pages.monthly_page, name="monthly"),
    path("dashboard/", pages.dashboard_page, name="dashboard"),
    path("anomalies/", pages.anomalies_page, name="anomalies"),
    path("logs/", pages.logs_page, name="logs"),

    path("api/entry/recognize/", access.entry_recognize, name="api_entry_recognize"),
    path("api/entry/manual/", access.entry_manual, name="api_entry_manual"),
    path("api/exit/recognize/", access.exit_recognize, name="api_exit_recognize"),
    path("api/exit/settle/", access.exit_settle, name="api_exit_settle"),

    path("api/vehicles/", vehicle.vehicle_list, name="api_vehicle_list"),
    path("api/vehicles/create/", vehicle.vehicle_create, name="api_vehicle_create"),
    path("api/vehicles/<int:vid>/", vehicle.vehicle_detail, name="api_vehicle_detail"),

    path("api/monthly/", monthly.monthly_list, name="api_monthly_list"),
    path("api/monthly/create/", monthly.monthly_create, name="api_monthly_create"),
    path("api/monthly/<int:cid>/", monthly.monthly_detail, name="api_monthly_detail"),
    path("api/monthly/import/", monthly.monthly_import, name="api_monthly_import"),

    path("api/records/", record.record_list, name="api_record_list"),
    path("api/records/export/", record.record_export, name="api_record_export"),

    path("api/stats/summary/", stats.stats_summary, name="api_stats_summary"),

    path("api/anomalies/", anomaly.anomaly_list, name="api_anomaly_list"),
    path("api/anomalies/<int:aid>/handle/", anomaly.anomaly_handle, name="api_anomaly_handle"),

    path("api/logs/", log_view.log_list, name="api_log_list"),
]
