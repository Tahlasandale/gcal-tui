"""TDD tests for pure TuiState state machine."""

from __future__ import annotations

import unittest
from datetime import date, datetime
from zoneinfo import ZoneInfo

from gcal_tui.ics_backend import FakeCalendarBackend
from gcal_tui.models import CalendarEvent, ViewMode
from gcal_tui.service import CalendarService
from gcal_tui.state import FocusPane, ModalKind, StatusLevel, TuiState

PARIS = ZoneInfo("Europe/Paris")


def _events() -> list[CalendarEvent]:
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
            summary="Maths : gros bloc",
            start=datetime(2026, 12, 28, 10, 0, tzinfo=PARIS),
            end=datetime(2026, 12, 28, 12, 0, tzinfo=PARIS),
            all_day=False,
        ),
        CalendarEvent(
            uid="3",
            summary="Algo : gros bloc",
            start=datetime(2026, 12, 29, 10, 0, tzinfo=PARIS),
            end=datetime(2026, 12, 29, 12, 0, tzinfo=PARIS),
            all_day=False,
        ),
    ]


class TestTuiState(unittest.TestCase):
    def setUp(self) -> None:
        self.backend = FakeCalendarBackend(_events())
        self.service = CalendarService(self.backend, tz=PARIS)
        self.state = TuiState(self.service, today=date(2026, 12, 26))

    def test_initial_state_loads_week_and_month_markers(self) -> None:
        self.assertEqual(self.state.selected_date, date(2026, 12, 26))
        self.assertEqual(self.state.view_mode, ViewMode.WEEK)
        self.assertEqual(self.state.focus, FocusPane.CALENDAR)
        self.assertEqual(len(self.state.events), 3)
        self.assertIn(date(2026, 12, 26), self.state.month_event_dates)
        self.assertIn(date(2026, 12, 28), self.state.month_event_dates)

    def test_calendar_navigation_and_today_jump(self) -> None:
        self.state.handle_action("right")
        self.assertEqual(self.state.selected_date, date(2026, 12, 27))
        self.state.handle_action("down")
        self.assertEqual(self.state.selected_date, date(2027, 1, 3))
        self.state.handle_action("prev_month")
        self.assertEqual(self.state.selected_date, date(2026, 12, 3))
        self.state.handle_action("today")
        self.assertEqual(self.state.selected_date, date(2026, 12, 26))

    def test_view_mode_cycling_and_direct_shortcuts(self) -> None:
        self.state.handle_action("view_day")
        self.assertEqual(self.state.view_mode, ViewMode.DAY)
        self.assertEqual(len(self.state.events), 1)

        self.state.handle_action("view_cycle")
        self.assertEqual(self.state.view_mode, ViewMode.WEEK)
        self.state.handle_action("view_cycle")
        self.assertEqual(self.state.view_mode, ViewMode.AGENDA)

    def test_focus_events_and_open_detail_modal(self) -> None:
        self.state.handle_action("tab")
        self.assertEqual(self.state.focus, FocusPane.EVENTS)
        self.state.handle_action("down")
        self.assertEqual(self.state.selected_event_idx, 1)
        self.assertEqual(self.state.selected_event.summary, "Maths : gros bloc")

        self.state.handle_action("enter")
        self.assertEqual(self.state.modal, ModalKind.DETAIL)

        self.state.handle_action("escape")
        self.assertEqual(self.state.modal, ModalKind.NONE)

    def test_search_modal_filters_and_jumps_to_event(self) -> None:
        self.state.handle_action("search")
        self.assertEqual(self.state.modal, ModalKind.SEARCH)

        for ch in "Algo":
            self.state.handle_search_char(ch)
        self.assertEqual(self.state.search_query, "Algo")
        self.assertEqual(len(self.state.search_results), 1)
        self.assertEqual(self.state.search_results[0].summary, "Algo : gros bloc")

        self.state.handle_action("enter")
        self.assertEqual(self.state.modal, ModalKind.NONE)
        self.assertEqual(self.state.selected_date, date(2026, 12, 29))
        self.assertEqual(self.state.focus, FocusPane.EVENTS)

    def test_refresh_success_and_error_handling(self) -> None:
        self.state.handle_action("refresh")
        self.assertEqual(self.state.status_level, StatusLevel.OK)
        self.assertIn("Synced", self.state.status_message)

        self.backend.fail_refresh = True
        self.state.handle_action("refresh")
        self.assertEqual(self.state.status_level, StatusLevel.ERROR)
        self.assertIn("Network unreachable", self.state.status_message)

    def test_quit_action_sets_running_false(self) -> None:
        self.assertTrue(self.state.running)
        self.state.handle_action("quit")
        self.assertFalse(self.state.running)


if __name__ == "__main__":
    unittest.main()
