from django.contrib import admin

from .models import (
    CareWorker,
    DailyStatus,
    Elder,
    Guardian,
    ResponseLog,
    RiskAlert,
    Schedule,
    Sensor,
    SensorEvent,
)


@admin.register(Elder)
class ElderAdmin(admin.ModelAdmin):
    list_display = ("name", "age", "address_area", "is_active")
    search_fields = ("name", "address_area", "phone")


admin.site.register(Guardian)
admin.site.register(CareWorker)
admin.site.register(Sensor)
admin.site.register(SensorEvent)
admin.site.register(Schedule)
admin.site.register(DailyStatus)
admin.site.register(RiskAlert)
admin.site.register(ResponseLog)
