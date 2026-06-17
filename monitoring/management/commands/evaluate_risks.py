from __future__ import annotations

from datetime import datetime

from django.core.management.base import BaseCommand
from django.utils import timezone

from monitoring.services import evaluate_all


class Command(BaseCommand):
    help = "Recalculate daily statuses and risk alerts for active elders."

    def add_arguments(self, parser):
        parser.add_argument("--date", help="Target date in YYYY-MM-DD format. Defaults to today.")
        parser.add_argument(
            "--as-of",
            help="Evaluation timestamp in YYYY-MM-DDTHH:MM format. Defaults to now.",
        )

    def handle(self, *args, **options):
        target_date = timezone.localdate()
        if options.get("date"):
            target_date = datetime.fromisoformat(options["date"]).date()
        as_of = parse_local_datetime(options.get("as_of"))
        statuses = evaluate_all(target_date, as_of=as_of)
        self.stdout.write(self.style.SUCCESS(f"Evaluated {len(statuses)} elders for {target_date}."))


def parse_local_datetime(value: str | None):
    if not value:
        return None
    parsed = datetime.fromisoformat(value)
    if timezone.is_naive(parsed):
        return timezone.make_aware(parsed)
    return parsed
