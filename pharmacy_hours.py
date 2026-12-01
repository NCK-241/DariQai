from datetime import datetime, timedelta, timezone
from typing import NamedTuple

LOCAL_TIME = timezone(timedelta(hours=5))


class HoursStatus(NamedTuple):
    is_open: bool
    detail: str


def hours_status(schedule, now=None):
    if schedule == "Тәулік бойы":
        return HoursStatus(True, schedule)
    local = datetime.now(LOCAL_TIME) if now is None else now.astimezone(LOCAL_TIME)
    try:
        start_text, end_text = schedule.replace("-", "–").split("–")
        start = datetime.strptime(start_text.strip(), "%H:%M").time()
        end = datetime.strptime(end_text.strip(), "%H:%M").time()
    except ValueError:
        return HoursStatus(False, schedule)
    current = local.time()
    opened = start <= current < end if start <= end else current >= start or current < end
    return HoursStatus(opened, f"{end:%H:%M} дейін" if opened else f"{start:%H:%M} ашылады")
