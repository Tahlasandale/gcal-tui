"""ICS backend with atomic refresh and recurring event expansion."""

from __future__ import annotations

import os
import time
import urllib.request
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Callable, Protocol
from zoneinfo import ZoneInfo

import icalendar
import recurring_ical_events

from gcal_tui.models import CalendarEvent, CalendarMeta

DEFAULT_CONFIG_DIR = Path.home() / ".config" / "gcal-ics"
DEFAULT_ICS_PATH = DEFAULT_CONFIG_DIR / "calendar.ics"
DEFAULT_URL_PATH = DEFAULT_CONFIG_DIR / "url"
DEFAULT_TZ = ZoneInfo("Europe/Paris")


class CalendarBackend(Protocol):
    def get_events(self, start_date: date, end_date: date) -> list[CalendarEvent]: ...
    def refresh(self, force: bool = False) -> CalendarMeta: ...
    def get_meta(self) -> CalendarMeta: ...


def _to_local(dt: datetime | date, tz: ZoneInfo) -> datetime | date:
    if isinstance(dt, datetime):
        if dt.tzinfo is None:
            return dt.replace(tzinfo=tz)
        return dt.astimezone(tz)
    return dt


def _clean_text(value: object) -> str:
    if value is None:
        return ""
    return str(value).strip()


def parse_ics_events(
    raw_ics: bytes,
    start_date: date,
    end_date: date,
    tz: ZoneInfo = DEFAULT_TZ,
) -> list[CalendarEvent]:
    """Parse raw ICS bytes and expand recurring events in [start_date, end_date)."""
    cal = icalendar.Calendar.from_ical(raw_ics)
    raw_events = recurring_ical_events.of(cal).between(start_date, end_date)
    events: list[CalendarEvent] = []
    for ev in raw_events:
        dtstart_prop = ev.get("DTSTART")
        if dtstart_prop is None:
            continue
        start_val = _to_local(dtstart_prop.dt, tz)
        dtend_prop = ev.get("DTEND")
        end_val = _to_local(dtend_prop.dt, tz) if dtend_prop is not None else None
        all_day = not isinstance(start_val, datetime)

        events.append(
            CalendarEvent(
                uid=_clean_text(ev.get("UID")),
                summary=_clean_text(ev.get("SUMMARY")) or "(Sans titre)",
                start=start_val,
                end=end_val,
                all_day=all_day,
                location=_clean_text(ev.get("LOCATION")),
                description=_clean_text(ev.get("DESCRIPTION")),
                status=_clean_text(ev.get("STATUS")),
                url=_clean_text(ev.get("URL")),
            )
        )
    events.sort(key=lambda e: e.sort_key())
    return events


def extract_calendar_name(raw_ics: bytes) -> str:
    cal = icalendar.Calendar.from_ical(raw_ics)
    name = cal.get("X-WR-CALNAME")
    return _clean_text(name) or "Google Calendar"


def _default_fetcher(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "gcal-tui/0.1"})
    with urllib.request.urlopen(req, timeout=15) as resp:
        return resp.read()


class IcsBackend:
    """Reads and atomically refreshes a Google Calendar private .ics feed."""

    def __init__(
        self,
        ics_path: Path = DEFAULT_ICS_PATH,
        url_path: Path = DEFAULT_URL_PATH,
        tz: ZoneInfo = DEFAULT_TZ,
        max_age_sec: int = 300,
        fetcher: Callable[[str], bytes] | None = None,
    ) -> None:
        self.ics_path = Path(ics_path)
        self.url_path = Path(url_path)
        self.tz = tz
        self.max_age_sec = max_age_sec
        self._fetcher = fetcher or _default_fetcher
        self._cached_raw: bytes | None = None
        self._cached_mtime: float | None = None
        self._cached_cal: icalendar.Calendar | None = None

    def _load_raw(self) -> bytes:
        if not self.ics_path.exists():
            self.refresh(force=True)
        mtime = self.ics_path.stat().st_mtime
        if self._cached_raw is not None and self._cached_mtime == mtime:
            return self._cached_raw
        raw = self.ics_path.read_bytes()
        self._cached_raw = raw
        self._cached_mtime = mtime
        self._cached_cal = icalendar.Calendar.from_ical(raw)
        return raw

    def refresh(self, force: bool = False) -> CalendarMeta:
        if not force and self.ics_path.exists():
            age = time.time() - self.ics_path.stat().st_mtime
            if age < self.max_age_sec:
                return self.get_meta()

        if not self.url_path.exists():
            raise FileNotFoundError(
                f"URL file not found: {self.url_path}. Configure ~/.config/gcal-ics/url first."
            )

        url = self.url_path.read_text(encoding="utf-8").strip()
        if not url:
            raise ValueError(f"Empty ICS URL in {self.url_path}")

        data = self._fetcher(url)
        self.ics_path.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = self.ics_path.with_suffix(".ics.tmp")
        tmp_path.write_bytes(data)
        os.chmod(tmp_path, 0o600)
        os.replace(tmp_path, self.ics_path)

        self._cached_raw = data
        self._cached_mtime = self.ics_path.stat().st_mtime
        self._cached_cal = icalendar.Calendar.from_ical(data)
        return self.get_meta()

    def get_events(self, start_date: date, end_date: date) -> list[CalendarEvent]:
        self._load_raw()
        assert self._cached_cal is not None
        raw_events = recurring_ical_events.of(self._cached_cal).between(start_date, end_date)
        events: list[CalendarEvent] = []
        for ev in raw_events:
            dtstart_prop = ev.get("DTSTART")
            if dtstart_prop is None:
                continue
            start_val = _to_local(dtstart_prop.dt, self.tz)
            dtend_prop = ev.get("DTEND")
            end_val = _to_local(dtend_prop.dt, self.tz) if dtend_prop is not None else None
            all_day = not isinstance(start_val, datetime)
            events.append(
                CalendarEvent(
                    uid=_clean_text(ev.get("UID")),
                    summary=_clean_text(ev.get("SUMMARY")) or "(Sans titre)",
                    start=start_val,
                    end=end_val,
                    all_day=all_day,
                    location=_clean_text(ev.get("LOCATION")),
                    description=_clean_text(ev.get("DESCRIPTION")),
                    status=_clean_text(ev.get("STATUS")),
                    url=_clean_text(ev.get("URL")),
                )
            )
        events.sort(key=lambda e: e.sort_key())
        return events

    def get_meta(self) -> CalendarMeta:
        last_synced: datetime | None = None
        cal_name = "Google Calendar"
        if self.ics_path.exists():
            stat = self.ics_path.stat()
            last_synced = datetime.fromtimestamp(stat.st_mtime, tz=self.tz)
            self._load_raw()
            if self._cached_cal is not None:
                cal_name = _clean_text(self._cached_cal.get("X-WR-CALNAME")) or "Google Calendar"
        return CalendarMeta(
            ics_path=self.ics_path,
            calendar_name=cal_name,
            last_synced=last_synced,
        )


class FakeCalendarBackend:
    """In-memory backend for deterministic unit tests."""

    def __init__(
        self,
        events: list[CalendarEvent] | None = None,
        calendar_name: str = "Test Calendar",
        fail_refresh: bool = False,
    ) -> None:
        self.events = list(events or [])
        self.calendar_name = calendar_name
        self.fail_refresh = fail_refresh
        self.refresh_calls = 0
        self.last_synced = datetime(2026, 12, 26, 12, 0, tzinfo=DEFAULT_TZ)

    def get_events(self, start_date: date, end_date: date) -> list[CalendarEvent]:
        result: list[CalendarEvent] = []
        for ev in self.events:
            if ev.all_day:
                ev_end = ev.end_date or (ev.start_date + timedelta(days=1))
                if ev.start_date < end_date and ev_end > start_date:
                    result.append(ev)
            else:
                if start_date <= ev.start_date < end_date:
                    result.append(ev)
        result.sort(key=lambda e: e.sort_key())
        return result

    def refresh(self, force: bool = False) -> CalendarMeta:
        self.refresh_calls += 1
        if self.fail_refresh:
            raise RuntimeError("Network unreachable")
        return self.get_meta()

    def get_meta(self) -> CalendarMeta:
        return CalendarMeta(
            ics_path=Path("/tmp/fake.ics"),
            calendar_name=self.calendar_name,
            last_synced=self.last_synced,
            event_count=len(self.events),
        )
