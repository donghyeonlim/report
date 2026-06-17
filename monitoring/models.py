from django.db import models
from django.utils import timezone


class RiskLevel(models.TextChoices):
    NORMAL = "normal", "정상"
    INTEREST = "interest", "관심"
    CAUTION = "caution", "주의"
    DANGER = "danger", "위험"
    EMERGENCY = "emergency", "긴급"


class PresenceStatus(models.TextChoices):
    HOME = "home", "재실"
    AWAY = "away", "외출"
    LONG_ABSENCE = "long_absence", "장기부재"
    UNKNOWN_ABSENCE = "unknown_absence", "확인필요"
    SENSOR_ISSUE = "sensor_issue", "센서이상"


class AlertStatus(models.TextChoices):
    OPEN = "open", "미확인"
    ACKNOWLEDGING = "acknowledging", "확인중"
    RESOLVED = "resolved", "해결"
    ESCALATED = "escalated", "기관연계"
    FALSE_POSITIVE = "false_positive", "오탐"


class SensorType(models.TextChoices):
    MOTION = "motion", "활동센서"
    DOOR = "door", "문센서"
    FRIDGE = "fridge", "냉장고센서"
    EMERGENCY_BUTTON = "emergency_button", "응급버튼"
    GATEWAY = "gateway", "게이트웨이"


class SensorLocation(models.TextChoices):
    BEDROOM = "bedroom", "침실"
    LIVING_ROOM = "living_room", "거실"
    KITCHEN = "kitchen", "주방"
    BATHROOM = "bathroom", "화장실"
    ENTRANCE = "entrance", "현관"
    FRIDGE = "fridge", "냉장고"
    SYSTEM = "system", "시스템"


class ScheduleType(models.TextChoices):
    OUTING = "outing", "외출"
    TRAVEL = "travel", "여행"
    HOSPITAL = "hospital", "병원/입원"
    FAMILY_VISIT = "family_visit", "가족방문"
    ETC = "etc", "기타"


class Elder(models.Model):
    name = models.CharField("이름", max_length=40)
    birth_year = models.PositiveIntegerField("출생연도")
    gender = models.CharField("성별", max_length=10, blank=True)
    address_area = models.CharField("주소 권역", max_length=120)
    phone = models.CharField("연락처", max_length=30, blank=True)
    memo = models.TextField("특이사항", blank=True)
    baseline_activity_count = models.PositiveIntegerField("평소 활동량", default=45)
    baseline_fridge_opens = models.PositiveIntegerField("평소 냉장고 사용", default=4)
    baseline_bathroom_visits = models.PositiveIntegerField("평소 화장실 이용", default=5)
    baseline_outing_minutes = models.PositiveIntegerField("평소 외출 시간(분)", default=120)
    is_active = models.BooleanField("모니터링 활성", default=True)
    created_at = models.DateTimeField("등록일", auto_now_add=True)

    class Meta:
        ordering = ["name"]
        verbose_name = "대상자"
        verbose_name_plural = "대상자"

    def __str__(self) -> str:
        return self.name

    @property
    def age(self) -> int:
        return timezone.localdate().year - self.birth_year


class Guardian(models.Model):
    elder = models.ForeignKey(Elder, on_delete=models.CASCADE, related_name="guardians")
    name = models.CharField("보호자명", max_length=40)
    relation = models.CharField("관계", max_length=30)
    phone = models.CharField("연락처", max_length=30)
    is_primary = models.BooleanField("주 보호자", default=False)

    class Meta:
        verbose_name = "보호자"
        verbose_name_plural = "보호자"

    def __str__(self) -> str:
        return f"{self.elder.name} - {self.name}"


class CareWorker(models.Model):
    name = models.CharField("담당자명", max_length=40)
    organization = models.CharField("소속기관", max_length=120)
    phone = models.CharField("연락처", max_length=30)
    elders = models.ManyToManyField(Elder, related_name="care_workers", blank=True)

    class Meta:
        verbose_name = "생활지원사"
        verbose_name_plural = "생활지원사"

    def __str__(self) -> str:
        return f"{self.organization} / {self.name}"


class Sensor(models.Model):
    elder = models.ForeignKey(Elder, on_delete=models.CASCADE, related_name="sensors")
    name = models.CharField("센서명", max_length=80)
    sensor_type = models.CharField("센서 유형", max_length=30, choices=SensorType.choices)
    location = models.CharField("설치 위치", max_length=30, choices=SensorLocation.choices)
    external_id = models.CharField("외부 센서 ID", max_length=80, unique=True)
    battery_level = models.PositiveIntegerField("배터리(%)", default=100)
    is_online = models.BooleanField("온라인", default=True)
    last_seen_at = models.DateTimeField("마지막 수신", null=True, blank=True)

    class Meta:
        ordering = ["elder__name", "location", "name"]
        verbose_name = "센서"
        verbose_name_plural = "센서"

    def __str__(self) -> str:
        return f"{self.elder.name} / {self.get_location_display()} / {self.name}"


class SensorEvent(models.Model):
    sensor = models.ForeignKey(Sensor, on_delete=models.CASCADE, related_name="events")
    elder = models.ForeignKey(Elder, on_delete=models.CASCADE, related_name="sensor_events")
    event_type = models.CharField("이벤트 유형", max_length=40)
    value = models.CharField("값", max_length=80, blank=True)
    occurred_at = models.DateTimeField("발생 시각", db_index=True)
    metadata = models.JSONField("메타데이터", default=dict, blank=True)

    class Meta:
        ordering = ["-occurred_at"]
        indexes = [
            models.Index(fields=["elder", "occurred_at"]),
            models.Index(fields=["event_type", "occurred_at"]),
        ]
        verbose_name = "센서 이벤트"
        verbose_name_plural = "센서 이벤트"

    def __str__(self) -> str:
        return f"{self.elder.name} / {self.event_type} / {self.occurred_at:%Y-%m-%d %H:%M}"


class Schedule(models.Model):
    elder = models.ForeignKey(Elder, on_delete=models.CASCADE, related_name="schedules")
    schedule_type = models.CharField("일정 유형", max_length=30, choices=ScheduleType.choices)
    title = models.CharField("제목", max_length=120)
    start_at = models.DateTimeField("시작")
    end_at = models.DateTimeField("종료")
    note = models.TextField("메모", blank=True)
    confirmed_by = models.CharField("등록/확인자", max_length=60, blank=True)
    created_at = models.DateTimeField("등록일", auto_now_add=True)

    class Meta:
        ordering = ["-start_at"]
        verbose_name = "외출/부재 일정"
        verbose_name_plural = "외출/부재 일정"

    def __str__(self) -> str:
        return f"{self.elder.name} / {self.get_schedule_type_display()} / {self.title}"


class DailyStatus(models.Model):
    elder = models.ForeignKey(Elder, on_delete=models.CASCADE, related_name="daily_statuses")
    date = models.DateField("일자")
    presence_status = models.CharField("상태", max_length=30, choices=PresenceStatus.choices)
    risk_level = models.CharField("위험도", max_length=30, choices=RiskLevel.choices, default=RiskLevel.NORMAL)
    activity_count = models.PositiveIntegerField("활동 이벤트 수", default=0)
    fridge_opens = models.PositiveIntegerField("냉장고 사용", default=0)
    bathroom_visits = models.PositiveIntegerField("화장실 이용", default=0)
    outing_minutes = models.PositiveIntegerField("외출 시간(분)", default=0)
    longest_inactive_minutes = models.PositiveIntegerField("최장 무활동(분)", default=0)
    summary = models.JSONField("요약", default=dict, blank=True)
    updated_at = models.DateTimeField("갱신일", auto_now=True)

    class Meta:
        unique_together = [("elder", "date")]
        ordering = ["-date", "elder__name"]
        verbose_name = "일일 상태"
        verbose_name_plural = "일일 상태"

    def __str__(self) -> str:
        return f"{self.elder.name} / {self.date} / {self.get_risk_level_display()}"


class RiskAlert(models.Model):
    elder = models.ForeignKey(Elder, on_delete=models.CASCADE, related_name="risk_alerts")
    level = models.CharField("위험도", max_length=30, choices=RiskLevel.choices)
    presence_status = models.CharField("판단 상태", max_length=30, choices=PresenceStatus.choices)
    title = models.CharField("제목", max_length=160)
    message = models.TextField("내용")
    trigger_code = models.CharField("발생 코드", max_length=60)
    recommendation = models.TextField("권장 조치", blank=True)
    linked_agency = models.CharField("연계 기관", max_length=120, blank=True)
    status = models.CharField("처리 상태", max_length=30, choices=AlertStatus.choices, default=AlertStatus.OPEN)
    detected_at = models.DateTimeField("감지 시각", default=timezone.now)
    resolved_at = models.DateTimeField("해결 시각", null=True, blank=True)

    class Meta:
        ordering = ["-detected_at"]
        indexes = [
            models.Index(fields=["status", "level"]),
            models.Index(fields=["elder", "detected_at"]),
        ]
        verbose_name = "위험 알림"
        verbose_name_plural = "위험 알림"

    def __str__(self) -> str:
        return f"{self.get_level_display()} / {self.elder.name} / {self.title}"


class ResponseLog(models.Model):
    alert = models.ForeignKey(RiskAlert, on_delete=models.CASCADE, related_name="response_logs")
    actor_name = models.CharField("처리자", max_length=60)
    action_type = models.CharField("조치 유형", max_length=60)
    note = models.TextField("조치 내용", blank=True)
    created_at = models.DateTimeField("처리 시각", auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "대응 기록"
        verbose_name_plural = "대응 기록"

    def __str__(self) -> str:
        return f"{self.alert.elder.name} / {self.action_type}"
