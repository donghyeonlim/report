from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, time

from django.test import TestCase
from django.utils import timezone

from .dl_model import FEATURE_NAMES, predict_adl_pattern
from .models import (
    Elder,
    PresenceStatus,
    RiskLevel,
    Schedule,
    ScheduleType,
    Sensor,
    SensorLocation,
    SensorType,
)
from .services import assess_elder_for_date


def at_day(day, hour: int, minute: int = 0):
    return timezone.make_aware(datetime.combine(day, time(hour, minute)))


def create_elder(name: str = "테스트대상자") -> Elder:
    return Elder.objects.create(
        name=name,
        birth_year=1942,
        address_area="테스트 권역",
        baseline_activity_count=8,
        baseline_fridge_opens=4,
        baseline_bathroom_visits=6,
        baseline_outing_minutes=120,
    )


@dataclass(frozen=True)
class DemoSummary:
    sequence_steps: list[dict[str, object]]


class EvaluationClockTests(TestCase):
    def test_short_no_event_window_defaults_to_home(self):
        elder = create_elder()
        target_date = timezone.localdate()

        status = assess_elder_for_date(elder, target_date, as_of=at_day(target_date, 1))

        self.assertEqual(status.presence_status, PresenceStatus.HOME)

    def test_schedule_presence_uses_evaluation_time(self):
        elder = create_elder()
        target_date = timezone.localdate()
        Schedule.objects.create(
            elder=elder,
            schedule_type=ScheduleType.TRAVEL,
            title="사전 등록 여행",
            start_at=at_day(target_date, 10),
            end_at=at_day(target_date, 12),
            confirmed_by="보호자",
        )

        during_trip = assess_elder_for_date(elder, target_date, as_of=at_day(target_date, 11))
        after_trip = assess_elder_for_date(elder, target_date, as_of=at_day(target_date, 13))

        self.assertEqual(during_trip.presence_status, PresenceStatus.LONG_ABSENCE)
        self.assertNotEqual(after_trip.presence_status, PresenceStatus.LONG_ABSENCE)

    def test_sensor_issue_uses_evaluation_time(self):
        elder = create_elder()
        target_date = timezone.localdate()
        Sensor.objects.create(
            elder=elder,
            name="거실 활동",
            sensor_type=SensorType.MOTION,
            location=SensorLocation.LIVING_ROOM,
            external_id="test-living",
            battery_level=90,
            is_online=True,
            last_seen_at=at_day(target_date, 1),
        )

        status = assess_elder_for_date(elder, target_date, as_of=at_day(target_date, 10))

        self.assertEqual(status.presence_status, PresenceStatus.SENSOR_ISSUE)
        self.assertEqual(status.risk_level, RiskLevel.CAUTION)


class AttentionRNNInputTests(TestCase):
    def test_away_presence_suppresses_meal_gap_features(self):
        features = {name: 0.0 for name in FEATURE_NAMES}
        features.update(
            {
                "quiet_daytime": 1.0,
                "meal_window_no_food": 1.0,
                "long_inactive": 1.0,
            }
        )
        summary = DemoSummary(
            sequence_steps=[
                {"label": "12:00", "signal": "식사 시간 활동 없음", "features": features},
                {"label": "13:00", "signal": "식사 시간 활동 없음", "features": features},
            ]
        )

        prediction = predict_adl_pattern(None, PresenceStatus.AWAY, summary)

        self.assertEqual(prediction.label, "away_absence")
        self.assertEqual(prediction.risk_level, RiskLevel.NORMAL)
        self.assertTrue(all(row["signal"] == "외출 상태 지속" for row in prediction.attention))
