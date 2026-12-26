"""Data models for gcal-tui."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, time
from enum import Enum
from pathlib import Path


class ViewMode(str, Enum):
    DAY = "day"
    WEEK = "week"
    AGENDA = "agenda"


@dataclass(frozen=True)
class CalendarEvent:
    uid: str
    summary: str
    start: datetime | date
    end: datetime | date | None
    all_day: bool
    location: str = ""
    description: str = ""
    status: str = ""
    url: str = ""

    @property
    def start_date(self) -> date:
        if isinstance(self.start, datetime):
            return self.start.date()
        return self.start

    @property
    def end_date(self) -> date | None:
        if self.end is None:
            return None
        if isinstance(self.end, datetime):
            return self.end.date()
        return self.end

    def sort_key(self) -> tuple[date, int, time, str]:
        if isinstance(self.start, datetime):
            return (self.start.date(), 1, self.start.time(), self.summary.lower())
        return (self.start, 0, time.min, self.summary.lower())

    def time_label(self) -> str:
        if self.all_day or not isinstance(self.start, datetime):
            return "Journée"
        start_str = self.start.strftime("%H:%M")
        if isinstance(self.end, datetime):
            return f"{start_str}-{self.end.strftime('%H:%M')}"
        return start_str

    def covers_date(self, target: date) -> bool:
        if not self.all_day:
            return self.start_date == target
        end_d = self.end_date
        if end_d is None or end_d <= self.start_date:
            return self.start_date == target
        # ICS all-day DTEND is exclusive
        return self.start_date <= target < end_d


@dataclass
class CalendarMeta:
    ics_path: Path
    calendar_name: str = "Google Calendar"
    last_synced: datetime | None = None
    event_count: int = 0
    extra: dict[str, str] = field(default_factory=dict)
