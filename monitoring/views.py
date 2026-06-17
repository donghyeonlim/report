from datetime import datetime

from django.contrib import messages
from django.db.models import Count
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from .models import AlertStatus, DailyStatus, Elder, ResponseLog, RiskAlert, Schedule, ScheduleType
from .services import assess_elder_for_date, evaluate_all


def dashboard(request):
    today = timezone.localdate()
    evaluate_all(today)

    statuses = DailyStatus.objects.filter(date=today).select_related("elder")
    open_alerts = RiskAlert.objects.filter(status__in=[AlertStatus.OPEN, AlertStatus.ACKNOWLEDGING])
    recent_alerts = open_alerts.select_related("elder")[:8]
    level_counts = {item["level"]: item["count"] for item in open_alerts.values("level").annotate(count=Count("id"))}
    status_counts = {item["presence_status"]: item["count"] for item in statuses.values("presence_status").annotate(count=Count("id"))}
    critical_alert_count = level_counts.get("danger", 0) + level_counts.get("emergency", 0)

    context = {
        "today": today,
        "elder_count": Elder.objects.filter(is_active=True).count(),
        "statuses": statuses,
        "recent_alerts": recent_alerts,
        "level_counts": level_counts,
        "status_counts": status_counts,
        "critical_alert_count": critical_alert_count,
        "open_alert_count": open_alerts.count(),
    }
    return render(request, "monitoring/dashboard.html", context)


def elder_list(request):
    today = timezone.localdate()
    statuses = {
        status.elder_id: status
        for status in DailyStatus.objects.filter(date=today).select_related("elder")
    }
    elders = Elder.objects.prefetch_related("guardians", "care_workers").all()
    return render(request, "monitoring/elder_list.html", {"elders": elders, "statuses": statuses, "today": today})


def elder_detail(request, elder_id):
    elder = get_object_or_404(
        Elder.objects.prefetch_related("guardians", "care_workers", "schedules", "sensors"),
        id=elder_id,
    )
    daily_status = assess_elder_for_date(elder, timezone.localdate())
    recent_events = elder.sensor_events.filter(occurred_at__lte=timezone.now()).select_related("sensor")[:80]
    recent_alerts = elder.risk_alerts.all()[:10]
    daily_history = elder.daily_statuses.all()[:14]
    active_schedules = elder.schedules.filter(end_at__gte=timezone.now()).order_by("start_at")[:5]

    return render(
        request,
        "monitoring/elder_detail.html",
        {
            "elder": elder,
            "daily_status": daily_status,
            "daily_history": daily_history,
            "recent_events": recent_events,
            "recent_alerts": recent_alerts,
            "active_schedules": active_schedules,
            "schedule_types": ScheduleType.choices,
        },
    )


def alert_list(request):
    alerts = RiskAlert.objects.select_related("elder").all()
    status = request.GET.get("status")
    level = request.GET.get("level")
    if status:
        alerts = alerts.filter(status=status)
    if level:
        alerts = alerts.filter(level=level)
    return render(
        request,
        "monitoring/alert_list.html",
        {
            "alerts": alerts[:100],
            "selected_status": status,
            "selected_level": level,
            "status_choices": AlertStatus.choices,
            "level_choices": RiskAlert._meta.get_field("level").choices,
        },
    )


@require_POST
def update_alert(request, alert_id):
    alert = get_object_or_404(RiskAlert, id=alert_id)
    next_status = request.POST.get("status")
    actor_name = request.POST.get("actor_name") or "관리자"
    note = request.POST.get("note", "").strip()

    if next_status not in AlertStatus.values:
        messages.error(request, "알 수 없는 알림 상태입니다.")
        return redirect("monitoring:alert_list")

    alert.status = next_status
    if next_status in {AlertStatus.RESOLVED, AlertStatus.ESCALATED, AlertStatus.FALSE_POSITIVE}:
        alert.resolved_at = timezone.now()
    alert.save(update_fields=["status", "resolved_at"])

    ResponseLog.objects.create(
        alert=alert,
        actor_name=actor_name,
        action_type=dict(AlertStatus.choices).get(next_status, next_status),
        note=note or alert.recommendation,
    )
    messages.success(request, f"{alert.elder.name}님의 알림 상태를 변경했습니다.")
    return redirect(request.META.get("HTTP_REFERER", "monitoring:alert_list"))


@require_POST
def add_schedule(request, elder_id):
    elder = get_object_or_404(Elder, id=elder_id)
    try:
        start_at = timezone.make_aware(datetime.fromisoformat(request.POST["start_at"]))
        end_at = timezone.make_aware(datetime.fromisoformat(request.POST["end_at"]))
    except (KeyError, ValueError):
        messages.error(request, "일정 시작/종료 시간을 확인해주세요.")
        return redirect("monitoring:elder_detail", elder_id=elder.id)

    if end_at <= start_at:
        messages.error(request, "일정 종료 시간은 시작 시간보다 뒤여야 합니다.")
        return redirect("monitoring:elder_detail", elder_id=elder.id)

    schedule_type = request.POST.get("schedule_type", ScheduleType.ETC)
    if schedule_type not in ScheduleType.values:
        schedule_type = ScheduleType.ETC

    Schedule.objects.create(
        elder=elder,
        schedule_type=schedule_type,
        title=request.POST.get("title") or dict(ScheduleType.choices).get(schedule_type, "일정"),
        start_at=start_at,
        end_at=end_at,
        note=request.POST.get("note", ""),
        confirmed_by=request.POST.get("confirmed_by", "관리자"),
    )
    assess_elder_for_date(elder, timezone.localdate())
    messages.success(request, "외출/부재 일정을 등록했습니다.")
    return redirect("monitoring:elder_detail", elder_id=elder.id)
