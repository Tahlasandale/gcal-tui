"""TDD tests for CalendarService."""

from __future__ import annotations

import unittest
from datetime import date, datetime
from zoneinfo import ZoneInfo

from gcal_tui.ics_backend import FakeCalendarBackend
from gcal_tui.models import CalendarEvent, ViewMode
from gcal_tui.service import CalendarService

PARIS = ZoneInfo("Europe/Paris")


def _sample_events() -> list[CalendarEvent]:
    return [
        CalendarEvent(
            uid="1",
            summary="Confession Rambouillet",
            start=datetime(2026, 12, 26, 17, 0, tzinfo=PARIS),
            end=datetime(2026, 12, 26, 18, 15, tzinfo=PARIS),
            all_day=False,
            location="Eglise Saint-Lubin",
        ),
        CalendarEvent(
            uid="2",
            summary="Semaine Entreprise",
            start=date(2026, 12, 28),
            end=date(2027, 1, 2),
            all_day=True,
        ),
        CalendarEvent(
            uid="3",
            summary="Maths : gros bloc",
            start=datetime(2026, 12, 28, 10, 0, tzinfo=PARIS),
            end=datetime(2026, 12, 28, 12, 0, tzinfo=PARIS),
            all_day=False,
            description="Révisions analyse",
        ),
        CalendarEvent(
            uid="4",
            summary="Algo : gros bloc",
            start=datetime(2026, 12, 29, 10, 0, tzinfo=PARIS),
            end=datetime(2026, 12, 29, 12, 0, tzinfo=PARIS),
            all_day=False,
        ),
        CalendarEvent(
            uid="5",
            summary="Réunion Janvier",
            start=datetime(2027, 1, 5, 14, 0, tzinfo=PARIS),
            end=datetime(2027, 1, 5, 15, 0, tzinfo=PARIS),
            all_day=False,
        ),
    ]


class TestCalendarService(unittest.TestCase):
    def setUp(self) -> None:
        self.backend = FakeCalendarBackend(_sample_events())
        self.service = CalendarService(self.backend, tz=PARIS)

    def test_events_for_view_modes(self) -> None:
        anchor = date(2026, 12, 26)
        day_ev = self.service.events_for_view(anchor, ViewMode.DAY)
        self.assertEqual([e.summary for e in day_ev], ["Confession Rambouillet"])

        week_ev = self.service.events_for_view(anchor, ViewMode.WEEK)
        self.assertEqual(len(week_ev), 4)

        agenda_ev = self.service.events_for_view(anchor, ViewMode.AGENDA)
        self.assertEqual(len(agenda_ev), 5)

    def test_event_dates_in_month_marks_multiday_events(self) -> None:
        dates = self.service.event_dates_in_month(2026, 12)
        # 26 (Confession), 28, 29, 30, 31 (Semaine Entreprise + Maths + Algo)
        self.assertIn(date(2026, 12, 26), dates)
        self.assertIn(date(2026, 12, 28), dates)
        self.assertIn(date(2026, 12, 31), dates)
        self.assertNotIn(date(2026, 12, 27), dates)
        self.assertNotIn(date(2027, 1, 1), dates)

    def test_search_matches_summary_location_and_description_case_insensitive(self) -> None:
        res1 = self.service.search("gros bloc", anchor=date(2026, 12, 26))
        self.assertEqual([e.summary for e in res1], ["Maths : gros bloc", "Algo : gros bloc"])

        res2 = self.service.search("saint-lubin", anchor=date(2026, 12, 26))
        self.assertEqual([e.summary for e in res2], ["Confession Rambouillet"])

        res3 = self.service.search("analyse", anchor=date(2026, 12, 26))
        self.assertEqual([e.summary for e in res3], ["Maths : gros bloc"])

        self.assertEqual(self.service.search("   ", anchor=date(2026, 12, 26)), [])

    def test_refresh_propagates_error_cleanly(self) -> None:
        self.service.refresh(force=True)
        self.assertEqual(self.backend.refresh_calls, 1)

        self.backend.fail_refresh = True
        with self.assertRaises(RuntimeError):
            self.service.refresh(force=True)


if __name__ == "__main__":
    unittest.main()
