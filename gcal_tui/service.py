"""Business service layer for gcal-tui."""

from __future__ import annotations

import calendar
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from gcal_tui.ics_backend import CalendarBackend, DEFAULT_TZ
from gcal_tui.models import CalendarEvent, CalendarMeta, ViewMode


class CalendarService:
    """High-level calendar queries, month indicators, search, and sync."""

    def __init__(self, backend: CalendarBackend, tz: ZoneInfo = DEFAULT_TZ) -> None:
        self.backend = backend
        self.tz = tz

    def today(self) -> date:
        return datetime.now(self.tz).date()

    def get_meta(self) -> CalendarMeta:
        return self.backend.get_meta()

    def refresh(self, force: bool = False) -> CalendarMeta:
        return self.backend.refresh(force=force)

    def events_between(self, start_date: date, end_date: date) -> list[CalendarEvent]:
        return self.backend.get_events(start_date, end_date)

    def view_window(self, anchor: date, mode: ViewMode) -> tuple[date, date]:
        if mode == ViewMode.DAY:
            return anchor, anchor + timedelta(days=1)
        if mode == ViewMode.WEEK:
            return anchor, anchor + timedelta(days=7)
        return anchor, anchor + timedelta(days=14)

    def events_for_view(self, anchor: date, mode: ViewMode) -> list[CalendarEvent]:
        start_d, end_d = self.view_window(anchor, mode)
        return self.backend.get_events(start_d, end_d)

    def event_dates_in_month(self, year: int, month: int) -> set[date]:
        _, last_day = calendar.monthrange(year, month)
        month_start = date(year, month, 1)
        month_end = date(year, month, last_day) + timedelta(days=1)
        events = self.backend.get_events(month_start, month_end)
        marked: set[date] = set()
        for ev in events:
            if not ev.all_day:
                if month_start <= ev.start_date < month_end:
                    marked.add(ev.start_date)
            else:
                ev_start = max(ev.start_date, month_start)
                ev_end = ev.end_date or (ev.start_date + timedelta(days=1))
                ev_end = min(ev_end, month_end)
                cur = ev_start
                while cur < ev_end:
                    marked.add(cur)
                    cur += timedelta(days=1)
        return marked

    def search(
        self,
        query: str,
        anchor: date | None = None,
        days_back: int = 90,
        days_forward: int = 365,
    ) -> list[CalendarEvent]:
        needle = query.strip().lower()
        if not needle:
            return []
        base = anchor or self.today()
        events = self.backend.get_events(
            base - timedelta(days=days_back),
            base + timedelta(days=days_forward),
        )
        matches: list[CalendarEvent] = []
        for ev in events:
            haystack = f"{ev.summary}\n{ev.location}\n{ev.description}".lower()
            if needle in haystack:
                matches.append(ev)
        return matches
