from django.urls import path

from . import views

app_name = "monitoring"

urlpatterns = [
    path("", views.dashboard, name="dashboard"),
    path("elders/", views.elder_list, name="elder_list"),
    path("elders/<int:elder_id>/", views.elder_detail, name="elder_detail"),
    path("elders/<int:elder_id>/schedules/add/", views.add_schedule, name="add_schedule"),
    path("alerts/", views.alert_list, name="alert_list"),
    path("alerts/<int:alert_id>/update/", views.update_alert, name="update_alert"),
]
