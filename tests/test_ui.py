"""TDD tests for curses UI renderer using a fake window."""

from __future__ import annotations

import unittest
from datetime import date, datetime
from zoneinfo import ZoneInfo

from gcal_tui.ics_backend import FakeCalendarBackend
from gcal_tui.models import CalendarEvent
from gcal_tui.service import CalendarService
from gcal_tui.state import TuiState
from gcal_tui.ui import render_screen

PARIS = ZoneInfo("Europe/Paris")


class FakeWindow:
    def __init__(self, height: int, width: int) -> None:
        self.height = height
        self.width = width
        self.grid = [[" "] * width for _ in range(height)]
        self.refreshed = False

    def erase(self) -> None:
        self.grid = [[" "] * self.width for _ in range(self.height)]

    def getmaxyx(self) -> tuple[int, int]:
        return (self.height, self.width)

    def addnstr(self, y: int, x: int, text: str, n: int, attr: int = 0) -> None:
        if y < 0 or y >= self.height or x < 0 or x >= self.width:
            return
        chunk = text[:n]
        for i, ch in enumerate(chunk):
            if x + i < self.width:
                self.grid[y][x + i] = ch

    def refresh(self) -> None:
        self.refreshed = True

    def as_text(self) -> str:
        return "\n".join("".join(row) for row in self.grid)


class TestUiRenderer(unittest.TestCase):
    def setUp(self) -> None:
        events = [
            CalendarEvent(
                uid="1",
                summary="Confession Rambouillet",
                start=datetime(2026, 12, 26, 17, 0, tzinfo=PARIS),
                end=datetime(2026, 12, 26, 18, 15, tzinfo=PARIS),
                all_day=False,
                location="Eglise Saint-Lubin",
                description="Penser à arriver 10 min avant.",
            ),
            CalendarEvent(
                uid="2",
                summary="Maths : gros bloc",
                start=datetime(2026, 12, 28, 10, 0, tzinfo=PARIS),
                end=datetime(2026, 12, 28, 12, 0, tzinfo=PARIS),
                all_day=False,
            ),
        ]
        self.service = CalendarService(FakeCalendarBackend(events), tz=PARIS)
        self.state = TuiState(self.service, today=date(2026, 12, 26))

    def test_render_standard_80x24_shows_header_calendar_and_events(self) -> None:
        win = FakeWindow(24, 80)
        render_screen(win, self.state, {})
        text = win.as_text()
        self.assertTrue(win.refreshed)
        self.assertIn("gcal-tui", text)
        self.assertIn("Décembre 2026", text)
        self.assertIn("Confession Rambouillet", text)
        self.assertIn("Maths : gros bloc", text)

    def test_render_detail_modal(self) -> None:
        self.state.handle_action("tab")
        self.state.handle_action("enter")
        win = FakeWindow(24, 90)
        render_screen(win, self.state, {})
        text = win.as_text()
        self.assertIn("Détail de l'événement", text)
        self.assertIn("Eglise Saint-Lubin", text)
        self.assertIn("arriver 10 min avant", text)

    def test_render_search_modal(self) -> None:
        self.state.handle_action("search")
        for ch in "Maths":
            self.state.handle_search_char(ch)
        win = FakeWindow(24, 90)
        render_screen(win, self.state, {})
        text = win.as_text()
        self.assertIn("Rechercher", text)
        self.assertIn("Maths : gros bloc", text)

    def test_render_narrow_63x32_tiled_dwm_layout(self) -> None:
        win = FakeWindow(32, 63)
        render_screen(win, self.state, {})
        text = win.as_text()
        self.assertIn("gcal-tui", text)
        self.assertIn("Décembre 2026", text)
        self.assertNotIn("Terminal too small", text)

    def test_render_too_small_terminal_does_not_crash(self) -> None:
        win = FakeWindow(10, 40)
        render_screen(win, self.state, {})
        self.assertIn("Terminal too small", win.as_text())


if __name__ == "__main__":
    unittest.main()
