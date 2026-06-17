from __future__ import annotations

from datetime import datetime, time, timedelta

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from monitoring.models import (
    CareWorker,
    DailyStatus,
    Elder,
    Guardian,
    ResponseLog,
    RiskAlert,
    Schedule,
    ScheduleType,
    Sensor,
    SensorEvent,
    SensorLocation,
    SensorType,
)
from monitoring.services import evaluate_all


class Command(BaseCommand):
    help = "Create demo elders, sensors, ADL events, schedules, and risk alerts."

    def add_arguments(self, parser):
        parser.add_argument("--reset", action="store_true", help="Delete existing monitoring data first.")
        parser.add_argument(
            "--demo-now",
            help="Demo clock in YYYY-MM-DDTHH:MM format. Defaults to the current local time.",
        )

    @transaction.atomic
    def handle(self, *args, **options):
        demo_now = parse_local_datetime(options.get("demo_now")) or timezone.now()
        if options["reset"]:
            self.stdout.write("Resetting monitoring data...")
            ResponseLog.objects.all().delete()
            RiskAlert.objects.all().delete()
            DailyStatus.objects.all().delete()
            SensorEvent.objects.all().delete()
            Schedule.objects.all().delete()
            Sensor.objects.all().delete()
            Guardian.objects.all().delete()
            CareWorker.objects.all().delete()
            Elder.objects.all().delete()

        workers = [
            CareWorker.objects.create(name="강민정", organization="동행노인맞춤돌봄센터", phone="010-1000-2001"),
            CareWorker.objects.create(name="윤태호", organization="서로돌봄복지관", phone="010-1000-2002"),
        ]

        scenarios = [
            ("김영자", 1943, "정상 생활", "normal"),
            ("박순자", 1940, "활동량 감소", "low_activity"),
            ("이만수", 1938, "식사 패턴 주의", "no_fridge"),
            ("최복동", 1945, "장시간 무활동", "danger_inactive"),
            ("정옥희", 1942, "외출 중", "away"),
            ("한길수", 1939, "여행 등록", "travel"),
            ("오기순", 1941, "센서 점검", "sensor_issue"),
            ("문정례", 1944, "응급버튼 호출", "emergency"),
            ("서대식", 1937, "부재 확인 필요", "unknown_absence"),
            ("강옥분", 1946, "야간 활동 증가", "night_activity"),
            ("배춘자", 1942, "병원 입원 일정", "hospital"),
            ("노성호", 1936, "가벼운 활동 감소", "mild_decline"),
            ("임말숙", 1948, "정상 외출 후 귀가", "returned_outing"),
            ("조기태", 1935, "냉장고 사용 급감", "meal_gap"),
        ]

        today = timezone.localdate(demo_now)
        for index, (name, birth_year, memo, scenario) in enumerate(scenarios):
            elder = Elder.objects.create(
                name=name,
                birth_year=birth_year,
                gender="여" if index != 2 and index != 5 else "남",
                address_area=f"서울시 돌봄구 {index + 1}권역",
                phone=f"010-9000-10{index:02d}",
                memo=memo,
                baseline_activity_count=8,
                baseline_fridge_opens=4,
                baseline_bathroom_visits=6,
                baseline_outing_minutes=120,
            )
            workers[index % len(workers)].elders.add(elder)
            Guardian.objects.create(
                elder=elder,
                name=f"{name[0]}보호자",
                relation="자녀",
                phone=f"010-3000-20{index:02d}",
                is_primary=True,
            )
            sensors = create_sensors(elder, demo_now)
            create_past_week_events(elder, sensors, today, demo_now)
            create_today_scenario(elder, sensors, scenario, today, demo_now)

        evaluate_all(today, as_of=demo_now)
        self.stdout.write(
            self.style.SUCCESS(
                f"Demo data created for {timezone.localtime(demo_now):%Y-%m-%d %H:%M}. "
                "Run `python3 manage.py runserver`."
            )
        )


def at_day(day, hour: int, minute: int = 0):
    return timezone.make_aware(datetime.combine(day, time(hour, minute)))


def parse_local_datetime(value: str | None):
    if not value:
        return None
    parsed = datetime.fromisoformat(value)
    if timezone.is_naive(parsed):
        return timezone.make_aware(parsed)
    return parsed


def create_sensors(elder: Elder, demo_now) -> dict[str, Sensor]:
    specs = [
        ("bedroom", "침실 활동", SensorType.MOTION, SensorLocation.BEDROOM),
        ("living", "거실 활동", SensorType.MOTION, SensorLocation.LIVING_ROOM),
        ("kitchen", "주방 활동", SensorType.MOTION, SensorLocation.KITCHEN),
        ("bathroom", "화장실 활동", SensorType.MOTION, SensorLocation.BATHROOM),
        ("entrance", "현관문", SensorType.DOOR, SensorLocation.ENTRANCE),
        ("fridge", "냉장고 문", SensorType.FRIDGE, SensorLocation.FRIDGE),
        ("button", "응급버튼", SensorType.EMERGENCY_BUTTON, SensorLocation.BEDROOM),
        ("gateway", "게이트웨이", SensorType.GATEWAY, SensorLocation.SYSTEM),
    ]
    sensors = {}
    for key, name, sensor_type, location in specs:
        sensors[key] = Sensor.objects.create(
            elder=elder,
            name=name,
            sensor_type=sensor_type,
            location=location,
            external_id=f"{elder.name}-{key}",
            battery_level=92,
            is_online=True,
            last_seen_at=demo_now,
        )
    return sensors


def create_event(elder: Elder, sensor: Sensor, event_type: str, occurred_at, value: str = "1", *, now=None):
    now = now or timezone.now()
    if occurred_at > now:
        return

    SensorEvent.objects.create(
        elder=elder,
        sensor=sensor,
        event_type=event_type,
        value=value,
        occurred_at=occurred_at,
        metadata={"source": "demo"},
    )
    sensor.last_seen_at = occurred_at
    sensor.save(update_fields=["last_seen_at"])


def create_past_week_events(elder: Elder, sensors: dict[str, Sensor], today, demo_now):
    for offset in range(7, 1, -1):
        day = today - timedelta(days=offset)
        create_normal_day(elder, sensors, day, demo_now)


def create_normal_day(elder: Elder, sensors: dict[str, Sensor], day, demo_now):
    schedule = [
        ("bedroom", 6, 40),
        ("bathroom", 6, 55),
        ("kitchen", 7, 20),
        ("fridge", 7, 25),
        ("living", 8, 10),
        ("living", 9, 15),
        ("entrance", 10, 0),
        ("living", 11, 35),
        ("kitchen", 12, 10),
        ("fridge", 12, 15),
        ("living", 13, 10),
        ("bathroom", 14, 20),
        ("living", 15, 0),
        ("living", 16, 10),
        ("kitchen", 18, 10),
        ("fridge", 18, 15),
        ("living", 19, 30),
        ("bathroom", 21, 15),
        ("bedroom", 22, 0),
    ]
    for key, hour, minute in schedule:
        event_type = "door_open" if key in {"fridge", "entrance"} else "motion"
        create_event(elder, sensors[key], event_type, at_day(day, hour, minute), now=demo_now)


def create_today_scenario(elder: Elder, sensors: dict[str, Sensor], scenario: str, today, demo_now):
    if scenario == "normal":
        create_normal_day(elder, sensors, today, demo_now)
        return

    if scenario == "low_activity":
        for key, hour, minute in [
            ("bedroom", 7, 10),
            ("bathroom", 7, 30),
            ("living", 10, 30),
            ("bathroom", 14, 0),
        ]:
            create_event(elder, sensors[key], "motion", at_day(today, hour, minute), now=demo_now)
        return

    if scenario == "no_fridge":
        for key, hour, minute in [
            ("bedroom", 6, 50),
            ("bathroom", 7, 0),
            ("living", 9, 0),
            ("living", 10, 0),
            ("bathroom", 11, 0),
            ("bathroom", 12, 30),
        ]:
            create_event(elder, sensors[key], "motion", at_day(today, hour, minute), now=demo_now)
        return

    if scenario == "danger_inactive":
        for key, hour, minute in [
            ("bedroom", 4, 0),
            ("bathroom", 4, 10),
            ("kitchen", 4, 20),
            ("fridge", 4, 25),
        ]:
            event_type = "door_open" if key == "fridge" else "motion"
            create_event(elder, sensors[key], event_type, at_day(today, hour, minute), now=demo_now)
        return

    if scenario == "away":
        create_event(elder, sensors["bedroom"], "motion", at_day(today, 7, 0), now=demo_now)
        create_event(elder, sensors["bathroom"], "motion", at_day(today, 7, 20), now=demo_now)
        create_event(elder, sensors["entrance"], "door_open", at_day(today, 9, 0), now=demo_now)
        return

    if scenario == "travel":
        start = at_day(today - timedelta(days=1), 9, 0)
        end = at_day(today + timedelta(days=3), 18, 0)
        Schedule.objects.create(
            elder=elder,
            schedule_type=ScheduleType.TRAVEL,
            title="가족과 여행",
            start_at=start,
            end_at=end,
            note="보호자 사전 등록",
            confirmed_by="보호자",
        )
        create_event(elder, sensors["entrance"], "door_open", start, now=demo_now)
        return

    if scenario == "sensor_issue":
        sensor_issue_time = clean_hours_ago(demo_now, 9)
        for sensor in sensors.values():
            sensor.is_online = False
            sensor.battery_level = 5
            sensor.last_seen_at = sensor_issue_time
            sensor.save(update_fields=["is_online", "battery_level", "last_seen_at"])
        return

    if scenario == "emergency":
        for key, hour, minute in [
            ("bedroom", 7, 0),
            ("bathroom", 7, 20),
            ("kitchen", 8, 0),
            ("fridge", 8, 5),
            ("living", 10, 10),
            ("button", 11, 45),
        ]:
            if key == "fridge":
                event_type = "door_open"
            elif key == "button":
                event_type = "pressed"
            else:
                event_type = "motion"
            create_event(elder, sensors[key], event_type, at_day(today, hour, minute), now=demo_now)
        return

    if scenario == "unknown_absence":
        create_event(
            elder,
            sensors["gateway"],
            "heartbeat",
            demo_now - timedelta(minutes=10),
            value="online",
            now=demo_now,
        )
        return

    if scenario == "night_activity":
        for key, hour, minute in [
            ("bedroom", 0, 20),
            ("bathroom", 0, 45),
            ("living", 1, 20),
            ("bathroom", 2, 10),
            ("living", 3, 5),
            ("bedroom", 3, 40),
            ("bedroom", 7, 20),
            ("kitchen", 8, 10),
            ("fridge", 8, 12),
            ("living", 10, 30),
            ("bathroom", 14, 0),
        ]:
            event_type = "door_open" if key == "fridge" else "motion"
            create_event(elder, sensors[key], event_type, at_day(today, hour, minute), now=demo_now)
        return

    if scenario == "hospital":
        start = at_day(today - timedelta(days=2), 8, 30)
        end = at_day(today + timedelta(days=5), 12, 0)
        Schedule.objects.create(
            elder=elder,
            schedule_type=ScheduleType.HOSPITAL,
            title="정기검사 입원",
            start_at=start,
            end_at=end,
            note="생활지원사 확인",
            confirmed_by="생활지원사",
        )
        create_event(elder, sensors["entrance"], "door_open", start, now=demo_now)
        return

    if scenario == "mild_decline":
        for key, hour, minute in [
            ("bedroom", 6, 50),
            ("bathroom", 7, 10),
            ("kitchen", 8, 0),
            ("fridge", 8, 5),
            ("living", 10, 30),
            ("bathroom", 13, 30),
            ("living", 15, 0),
            ("kitchen", 15, 50),
        ]:
            event_type = "door_open" if key == "fridge" else "motion"
            create_event(elder, sensors[key], event_type, at_day(today, hour, minute), now=demo_now)
        return

    if scenario == "returned_outing":
        for key, hour, minute in [
            ("bedroom", 6, 40),
            ("bathroom", 6, 55),
            ("kitchen", 7, 20),
            ("fridge", 7, 25),
            ("entrance", 9, 0),
            ("living", 11, 0),
            ("kitchen", 12, 20),
            ("fridge", 12, 25),
            ("living", 14, 10),
            ("bathroom", 15, 30),
        ]:
            event_type = "door_open" if key in {"fridge", "entrance"} else "motion"
            create_event(elder, sensors[key], event_type, at_day(today, hour, minute), now=demo_now)
        return

    if scenario == "meal_gap":
        for key, hour, minute in [
            ("bedroom", 6, 40),
            ("bathroom", 7, 0),
            ("living", 8, 40),
            ("living", 10, 20),
            ("bathroom", 12, 20),
            ("living", 14, 30),
            ("living", 15, 40),
        ]:
            create_event(elder, sensors[key], "motion", at_day(today, hour, minute), now=demo_now)


def clean_hours_ago(reference_time, hours: int):
    local_time = timezone.localtime(reference_time - timedelta(hours=hours))
    return local_time.replace(minute=0, second=0, microsecond=0)
