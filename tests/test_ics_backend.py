"""TDD tests for CalendarEvent models and IcsBackend."""

from __future__ import annotations

import tempfile
import unittest
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from gcal_tui.ics_backend import FakeCalendarBackend, IcsBackend, parse_ics_events
from gcal_tui.models import CalendarEvent

PARIS = ZoneInfo("Europe/Paris")

SAMPLE_ICS = b"""BEGIN:VCALENDAR
VERSION:2.0
PRODID:-//Test//Test//EN
X-WR-CALNAME:Mon Agenda
BEGIN:VEVENT
UID:ev-1@test
DTSTART;TZID=Europe/Paris:20261226T170000
DTEND;TZID=Europe/Paris:20261226T181500
SUMMARY:Confession Rambouillet
LOCATION:Eglise Saint-Lubin, Rambouillet
DESCRIPTION:Note importante\\nLigne 2
STATUS:CONFIRMED
END:VEVENT
BEGIN:VEVENT
UID:ev-2@test
DTSTART;VALUE=DATE:20261228
DTEND;VALUE=DATE:20261229
SUMMARY:Semaine Entreprise
END:VEVENT
BEGIN:VEVENT
UID:ev-rec@test
DTSTART;TZID=Europe/Paris:20261226T090000
DTEND;TZID=Europe/Paris:20261226T100000
RRULE:FREQ=DAILY;COUNT=3
SUMMARY:Standup quotidien
END:VEVENT
END:VCALENDAR
"""


class TestIcsParsing(unittest.TestCase):
    def test_parse_timed_and_allday_and_recurring_events(self) -> None:
        events = parse_ics_events(SAMPLE_ICS, date(2026, 12, 26), date(2026, 12, 29), PARIS)
        # 26: Standup (09:00), Confession (17:00)
        # 27: Standup (09:00)
        # 28: Semaine Entreprise (all-day), Standup (09:00)
        self.assertEqual(len(events), 5)

        first = events[0]
        self.assertEqual(first.summary, "Standup quotidien")
        self.assertFalse(first.all_day)
        self.assertEqual(first.start_date, date(2026, 12, 26))
        self.assertEqual(first.time_label(), "09:00-10:00")

        confession = events[1]
        self.assertEqual(confession.summary, "Confession Rambouillet")
        self.assertEqual(confession.location, "Eglise Saint-Lubin, Rambouillet")
        self.assertIn("Ligne 2", confession.description)
        self.assertEqual(confession.status, "CONFIRMED")

        # On Dec 28, all-day event sorts before timed event
        dec28 = [e for e in events if e.start_date == date(2026, 12, 28)]
        self.assertEqual(len(dec28), 2)
        self.assertTrue(dec28[0].all_day)
        self.assertEqual(dec28[0].summary, "Semaine Entreprise")
        self.assertEqual(dec28[0].time_label(), "Journée")
        self.assertFalse(dec28[1].all_day)

    def test_ics_backend_reads_local_file_and_refreshes_atomically(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            cfg = Path(tmpdir)
            ics_path = cfg / "calendar.ics"
            url_path = cfg / "url"
            ics_path.write_bytes(SAMPLE_ICS)
            url_path.write_text("https://example.invalid/basic.ics\n", encoding="utf-8")

            fetched_urls: list[str] = []

            def fake_fetcher(url: str) -> bytes:
                fetched_urls.append(url)
                return SAMPLE_ICS

            backend = IcsBackend(
                ics_path=ics_path,
                url_path=url_path,
                tz=PARIS,
                fetcher=fake_fetcher,
            )
            events = backend.get_events(date(2026, 12, 26), date(2026, 12, 27))
            self.assertEqual(len(events), 2)
            self.assertEqual(fetched_urls, [])

            meta = backend.refresh(force=True)
            self.assertEqual(fetched_urls, ["https://example.invalid/basic.ics"])
            self.assertIsNotNone(meta.last_synced)
            self.assertEqual(meta.calendar_name, "Mon Agenda")

    def test_fake_backend_filters_by_range(self) -> None:
        ev1 = CalendarEvent(
            uid="1",
            summary="A",
            start=datetime(2026, 12, 26, 10, 0, tzinfo=PARIS),
            end=datetime(2026, 12, 26, 11, 0, tzinfo=PARIS),
            all_day=False,
        )
        ev2 = CalendarEvent(
            uid="2",
            summary="B",
            start=date(2026, 12, 30),
            end=date(2026, 12, 31),
            all_day=True,
        )
        backend = FakeCalendarBackend([ev1, ev2])
        got = backend.get_events(date(2026, 12, 26), date(2026, 12, 28))
        self.assertEqual([e.summary for e in got], ["A"])


if __name__ == "__main__":
    unittest.main()
