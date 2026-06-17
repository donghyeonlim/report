from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, time, timedelta
from typing import Iterable

from django.db.models import Max, Q
from django.utils import timezone

from .dl_model import predict_adl_pattern
from .models import (
    AlertStatus,
    DailyStatus,
    Elder,
    PresenceStatus,
    RiskAlert,
    RiskLevel,
    Schedule,
    ScheduleType,
    SensorEvent,
    SensorLocation,
    SensorType,
)


@dataclass(frozen=True)
class EventSummary:
    activity_count: int
    kitchen_activity_count: int
    fridge_opens: int
    bathroom_visits: int
    outing_minutes: int
    longest_inactive_minutes: int
    last_indoor_motion_at: datetime | None
    last_entrance_open_at: datetime | None
    emergency_count: int
    night_activity_count: int
    sequence_steps: list[dict[str, object]]


RISK_PRIORITY = {
    RiskLevel.NORMAL: 0,
    RiskLevel.INTEREST: 1,
    RiskLevel.CAUTION: 2,
    RiskLevel.DANGER: 3,
    RiskLevel.EMERGENCY: 4,
}


def day_range(target_date):
    start = timezone.make_aware(datetime.combine(target_date, time.min))
    end = timezone.make_aware(datetime.combine(target_date, time.max))
    return start, end


def get_active_schedule(elder: Elder, at_time: datetime | None = None) -> Schedule | None:
    at_time = at_time or timezone.now()
    return (
        elder.schedules.filter(start_at__lte=at_time, end_at__gte=at_time)
        .order_by("-start_at")
        .first()
    )


def summarize_events(elder: Elder, start: datetime, end: datetime) -> EventSummary:
    events = list(
        SensorEvent.objects.filter(elder=elder, occurred_at__gte=start, occurred_at__lte=end)
        .select_related("sensor")
        .order_by("occurred_at")
    )

    motion_events = [
        event
        for event in events
        if event.sensor.sensor_type == SensorType.MOTION and event.event_type == "motion"
    ]
    indoor_motion_events = [
        event
        for event in motion_events
        if event.sensor.location != SensorLocation.ENTRANCE
    ]
    kitchen_events = [event for event in motion_events if event.sensor.location == SensorLocation.KITCHEN]
    bathroom_events = [event for event in motion_events if event.sensor.location == SensorLocation.BATHROOM]
    fridge_events = [
        event
        for event in events
        if event.sensor.sensor_type == SensorType.FRIDGE and event.event_type == "door_open"
    ]
    entrance_events = [
        event
        for event in events
        if event.sensor.location == SensorLocation.ENTRANCE and event.event_type == "door_open"
    ]
    emergency_events = [
        event
        for event in events
        if event.sensor.sensor_type == SensorType.EMERGENCY_BUTTON and event.event_type == "pressed"
    ]
    night_motion_events = [
        event
        for event in motion_events
        if timezone.localtime(event.occurred_at).hour >= 23 or timezone.localtime(event.occurred_at).hour < 4
    ]

    outing_minutes = estimate_outing_minutes(entrance_events, indoor_motion_events, end)
    last_indoor_motion_at = indoor_motion_events[-1].occurred_at if indoor_motion_events else None
    last_entrance_open_at = entrance_events[-1].occurred_at if entrance_events else None
    longest_inactive = estimate_longest_inactive_minutes(indoor_motion_events, start, end)

    return EventSummary(
        activity_count=len(motion_events),
        kitchen_activity_count=len(kitchen_events),
        fridge_opens=len(fridge_events),
        bathroom_visits=len(bathroom_events),
        outing_minutes=outing_minutes,
        longest_inactive_minutes=longest_inactive,
        last_indoor_motion_at=last_indoor_motion_at,
        last_entrance_open_at=last_entrance_open_at,
        emergency_count=len(emergency_events),
        night_activity_count=len(night_motion_events),
        sequence_steps=build_attention_sequence(events, start, end),
    )


def estimate_outing_minutes(entrance_events: list[SensorEvent], indoor_events: list[SensorEvent], end: datetime) -> int:
    total = 0
    indoor_times = [event.occurred_at for event in indoor_events]
    for entrance_event in entrance_events:
        next_indoor = next((event_time for event_time in indoor_times if event_time > entrance_event.occurred_at), None)
        if next_indoor:
            gap = next_indoor - entrance_event.occurred_at
        else:
            gap = end - entrance_event.occurred_at
        if gap >= timedelta(minutes=20):
            total += max(0, int(gap.total_seconds() // 60))
    return total


def build_attention_sequence(events: list[SensorEvent], start: datetime, end: datetime) -> list[dict[str, object]]:
    local_start = timezone.localtime(start)
    local_end = timezone.localtime(end)
    final_hour = local_end.hour
    indoor_motion_times = [
        event.occurred_at
        for event in events
        if event.sensor.sensor_type == SensorType.MOTION and event.sensor.location != SensorLocation.ENTRANCE
    ]
    first_indoor_motion = indoor_motion_times[0] if indoor_motion_times else None
    sequence = []

    for hour in range(0, final_hour + 1):
        hour_start = timezone.make_aware(datetime.combine(local_start.date(), time(hour, 0)))
        hour_end = min(hour_start + timedelta(hours=1), end)
        if hour_start > end:
            continue

        bucket = [event for event in events if hour_start <= event.occurred_at < hour_end]
        motion = count_events(bucket, sensor_type=SensorType.MOTION, event_type="motion")
        kitchen = count_events(bucket, location=SensorLocation.KITCHEN, event_type="motion")
        fridge = count_events(bucket, sensor_type=SensorType.FRIDGE, event_type="door_open")
        bathroom = count_events(bucket, location=SensorLocation.BATHROOM, event_type="motion")
        entrance = count_events(bucket, location=SensorLocation.ENTRANCE, event_type="door_open")
        emergency = count_events(bucket, sensor_type=SensorType.EMERGENCY_BUTTON, event_type="pressed")
        night_motion = 1.0 if (hour >= 23 or hour < 4) and motion > 0 else 0.0
        quiet_daytime = 1.0 if 6 <= hour <= 21 and motion == 0 and entrance == 0 else 0.0
        meal_window_no_food = 1.0 if hour in {7, 8, 12, 13, 18, 19} and kitchen == 0 and fridge == 0 else 0.0
        long_inactive = 0.0

        if first_indoor_motion and hour_end > first_indoor_motion:
            previous_indoor = [event_time for event_time in indoor_motion_times if event_time < hour_end]
            if previous_indoor:
                gap_minutes = int((hour_end - previous_indoor[-1]).total_seconds() // 60)
                long_inactive = 1.0 if gap_minutes >= 300 else 0.0

        features = {
            "motion": clip01(motion / 3),
            "kitchen": clip01(kitchen / 2),
            "fridge": clip01(fridge / 2),
            "bathroom": clip01(bathroom / 2),
            "entrance": clip01(entrance),
            "emergency": clip01(emergency),
            "quiet_daytime": quiet_daytime,
            "meal_window_no_food": meal_window_no_food,
            "long_inactive": long_inactive,
            "night_motion": night_motion,
            "sensor_issue_flag": 0.0,
            "away_flag": 0.0,
            "long_absence_flag": 0.0,
        }
        sequence.append(
            {
                "label": f"{hour:02d}:00",
                "signal": describe_sequence_signal(features),
                "features": features,
            }
        )

    return sequence


def count_events(
    events: list[SensorEvent],
    *,
    sensor_type: str | None = None,
    location: str | None = None,
    event_type: str | None = None,
) -> int:
    count = 0
    for event in events:
        if sensor_type and event.sensor.sensor_type != sensor_type:
            continue
        if location and event.sensor.location != location:
            continue
        if event_type and event.event_type != event_type:
            continue
        count += 1
    return count


def clip01(value: int | float) -> float:
    return max(0.0, min(1.0, float(value)))


def describe_sequence_signal(features: dict[str, float]) -> str:
    if features["emergency"]:
        return "응급 호출"
    if features["long_inactive"]:
        return "장시간 무활동"
    if features["night_motion"]:
        return "야간 활동"
    if features["meal_window_no_food"]:
        return "식사 시간 활동 없음"
    if features["entrance"]:
        return "현관 이벤트"
    if features["fridge"] or features["kitchen"]:
        return "식사 관련 활동"
    if features["bathroom"]:
        return "화장실 활동"
    if features["motion"]:
        return "실내 활동"
    if features["quiet_daytime"]:
        return "주간 무활동"
    return "이벤트 없음"


def estimate_longest_inactive_minutes(indoor_events: Iterable[SensorEvent], start: datetime, end: datetime) -> int:
    event_times = [event.occurred_at for event in indoor_events]
    if not event_times:
        return int((end - start).total_seconds() // 60)

    # Do not treat normal sleep before the first morning activity as daytime inactivity.
    longest = 0
    previous = event_times[0]
    for event_time in event_times[1:]:
        longest = max(longest, int((event_time - previous).total_seconds() // 60))
        previous = event_time
    longest = max(longest, int((end - previous).total_seconds() // 60))
    return max(0, longest)


def infer_presence(elder: Elder, summary: EventSummary, start: datetime, end: datetime) -> str:
    active_schedule = get_active_schedule(elder, end)
    if active_schedule:
        if active_schedule.schedule_type in {
            ScheduleType.TRAVEL,
            ScheduleType.HOSPITAL,
            ScheduleType.FAMILY_VISIT,
        }:
            return PresenceStatus.LONG_ABSENCE
        return PresenceStatus.AWAY

    sensors = elder.sensors.all()
    if sensors.exists():
        latest_seen = sensors.aggregate(last_seen=Max("last_seen_at"))["last_seen"]
        offline_count = sensors.filter(Q(is_online=False) | Q(battery_level__lte=10)).count()
        if offline_count == sensors.count() or (latest_seen and latest_seen < end - timedelta(hours=8)):
            return PresenceStatus.SENSOR_ISSUE

    if summary.last_entrance_open_at and (
        not summary.last_indoor_motion_at or summary.last_entrance_open_at > summary.last_indoor_motion_at
    ):
        away_duration = end - summary.last_entrance_open_at
        if away_duration >= timedelta(hours=24):
            return PresenceStatus.LONG_ABSENCE
        return PresenceStatus.AWAY

    if summary.activity_count == 0 and summary.longest_inactive_minutes >= 12 * 60:
        return PresenceStatus.UNKNOWN_ABSENCE

    return PresenceStatus.HOME


def resolve_evaluation_end(start: datetime, end: datetime, as_of: datetime | None = None) -> datetime:
    as_of = as_of or timezone.now()
    if as_of < start:
        return start
    return min(end, as_of)


def assess_elder_for_date(elder: Elder, target_date=None, as_of: datetime | None = None) -> DailyStatus:
    reference_time = as_of or timezone.now()
    target_date = target_date or timezone.localdate(reference_time)
    start, end = day_range(target_date)
    evaluation_end = resolve_evaluation_end(start, end, reference_time)
    summary = summarize_events(elder, start, evaluation_end)
    presence = infer_presence(elder, summary, start, evaluation_end)
    risk_level, reasons = classify_risk(elder, presence, summary)
    dl_prediction = predict_adl_pattern(elder, presence, summary)
    risk_level, reasons = combine_rule_and_dl_risk(risk_level, reasons, dl_prediction)

    daily_status, _ = DailyStatus.objects.update_or_create(
        elder=elder,
        date=target_date,
        defaults={
            "presence_status": presence,
            "risk_level": risk_level,
            "activity_count": summary.activity_count,
            "fridge_opens": summary.fridge_opens,
            "bathroom_visits": summary.bathroom_visits,
            "outing_minutes": summary.outing_minutes,
            "longest_inactive_minutes": summary.longest_inactive_minutes,
            "summary": {
                "reasons": reasons,
                "kitchen_activity_count": summary.kitchen_activity_count,
                "night_activity_count": summary.night_activity_count,
                "evaluated_at": timezone.localtime(evaluation_end).isoformat(),
                "dl_prediction": dl_prediction.as_dict(),
            },
        },
    )

    create_alerts(elder, daily_status, summary, reasons, detected_at=evaluation_end)
    return daily_status


def combine_rule_and_dl_risk(rule_level: str, reasons: list[str], dl_prediction) -> tuple[str, list[str]]:
    final_level = max_level(rule_level, dl_prediction.risk_level)
    if dl_prediction.risk_level != RiskLevel.NORMAL and dl_prediction.confidence >= 0.4:
        reasons = [
            *reasons,
            (
                f"딥러닝 모델({dl_prediction.model_version}) 예측 결과: "
                f"'{dl_prediction.display_label}' ({dl_prediction.confidence_pct}%)."
            ),
        ]
    return final_level, reasons


def classify_risk(elder: Elder, presence: str, summary: EventSummary) -> tuple[str, list[str]]:
    if summary.emergency_count > 0:
        return RiskLevel.EMERGENCY, ["응급버튼이 눌렸습니다."]

    if presence == PresenceStatus.SENSOR_ISSUE:
        return RiskLevel.CAUTION, ["센서 배터리 또는 통신 상태 확인이 필요합니다."]

    if presence == PresenceStatus.LONG_ABSENCE:
        return RiskLevel.NORMAL, ["장기부재/여행/입원 일정 또는 외출 지속 상태로 판단했습니다."]

    if presence == PresenceStatus.AWAY:
        if summary.outing_minutes > elder.baseline_outing_minutes * 2:
            return RiskLevel.INTEREST, ["평소보다 외출 시간이 길어 귀가 확인이 필요할 수 있습니다."]
        return RiskLevel.NORMAL, ["외출 중으로 판단되어 실내 무활동 위험을 제외했습니다."]

    if presence == PresenceStatus.UNKNOWN_ABSENCE:
        return RiskLevel.CAUTION, ["외출인지 센서 누락인지 불명확해 확인이 필요합니다."]

    reasons: list[str] = []
    level = RiskLevel.NORMAL

    if summary.longest_inactive_minutes >= 8 * 60:
        level = RiskLevel.DANGER
        reasons.append("재실 추정 상태에서 8시간 이상 실내 활동이 없습니다.")
    elif summary.longest_inactive_minutes >= 5 * 60:
        level = max_level(level, RiskLevel.CAUTION)
        reasons.append("재실 추정 상태에서 5시간 이상 실내 활동이 없습니다.")

    if summary.activity_count <= elder.baseline_activity_count * 0.5:
        level = max_level(level, RiskLevel.CAUTION)
        reasons.append("평소 대비 활동량이 50% 이하로 감소했습니다.")
    elif summary.activity_count <= elder.baseline_activity_count * 0.7:
        level = max_level(level, RiskLevel.INTEREST)
        reasons.append("평소 대비 활동량이 30% 이상 감소했습니다.")

    if summary.fridge_opens == 0 and summary.kitchen_activity_count <= 1:
        level = max_level(level, RiskLevel.CAUTION)
        reasons.append("냉장고 사용이 없고 주방 활동도 낮습니다.")

    if not reasons:
        reasons.append("평소 생활 패턴 범위 안에 있습니다.")
    return level, reasons


def max_level(left: str, right: str) -> str:
    return right if RISK_PRIORITY[right] > RISK_PRIORITY[left] else left


def create_alerts(
    elder: Elder,
    daily_status: DailyStatus,
    summary: EventSummary,
    reasons: list[str],
    *,
    detected_at: datetime | None = None,
) -> None:
    if daily_status.risk_level == RiskLevel.NORMAL:
        return

    trigger_code = build_trigger_code(daily_status)
    already_open = RiskAlert.objects.filter(
        elder=elder,
        trigger_code=trigger_code,
        detected_at__date=daily_status.date,
        status__in=[AlertStatus.OPEN, AlertStatus.ACKNOWLEDGING],
    ).exists()
    if already_open:
        return

    title, recommendation, agency = build_alert_copy(daily_status)
    RiskAlert.objects.create(
        elder=elder,
        level=daily_status.risk_level,
        presence_status=daily_status.presence_status,
        title=title,
        message="\n".join(reasons),
        trigger_code=trigger_code,
        recommendation=recommendation,
        linked_agency=agency,
        detected_at=detected_at or timezone.now(),
    )


def build_trigger_code(daily_status: DailyStatus) -> str:
    return f"{daily_status.presence_status}:{daily_status.risk_level}"


def build_alert_copy(daily_status: DailyStatus) -> tuple[str, str, str]:
    if daily_status.risk_level == RiskLevel.EMERGENCY:
        return (
            "긴급 상황 가능성",
            "즉시 보호자와 통화하고, 응답이 없거나 생명 위험 가능성이 있으면 119 연계가 필요합니다.",
            "119 / 응급안전안심서비스",
        )
    if daily_status.risk_level == RiskLevel.DANGER:
        return (
            "재실 중 장시간 무활동 위험",
            "보호자 앱 알림 후 5-10분 내 미확인 시 생활지원사 전화 확인, 필요 시 방문 확인으로 전환합니다.",
            "노인맞춤돌봄 수행기관",
        )
    if daily_status.presence_status == PresenceStatus.SENSOR_ISSUE:
        return (
            "센서 점검 필요",
            "사람 위험 알림과 분리해 장비 상태를 먼저 확인합니다.",
            "장비 유지보수 업체",
        )
    if daily_status.presence_status == PresenceStatus.UNKNOWN_ABSENCE:
        return (
            "부재 상태 확인 필요",
            "외출/여행/입원 여부를 보호자 또는 담당자에게 확인합니다.",
            "보호자 / 생활지원사",
        )
    if daily_status.risk_level == RiskLevel.CAUTION:
        return (
            "복합 생활패턴 변화 주의",
            "보호자에게 확인 요청을 보내고, 반복되면 생활지원사 전화 확인으로 전환합니다.",
            "보호자 / 노인맞춤돌봄 수행기관",
        )
    return (
        "생활패턴 변화 관심",
        "보호자 앱 알림으로 공유하고 다음 날까지 추이를 관찰합니다.",
        "보호자",
    )


def evaluate_all(target_date=None, as_of: datetime | None = None) -> list[DailyStatus]:
    return [assess_elder_for_date(elder, target_date, as_of=as_of) for elder in Elder.objects.filter(is_active=True)]
