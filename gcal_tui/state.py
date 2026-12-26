"""Pure TUI state machine for gcal-tui (no curses dependency)."""

from __future__ import annotations

import calendar
from datetime import date, timedelta
from enum import Enum

from gcal_tui.models import CalendarEvent, CalendarMeta, ViewMode
from gcal_tui.service import CalendarService


class FocusPane(str, Enum):
    CALENDAR = "calendar"
    EVENTS = "events"


class ModalKind(str, Enum):
    NONE = "none"
    DETAIL = "detail"
    SEARCH = "search"
    HELP = "help"


class StatusLevel(str, Enum):
    INFO = "info"
    OK = "ok"
    ERROR = "error"


def _shift_month(d: date, delta: int) -> date:
    total = (d.year * 12 + (d.month - 1)) + delta
    year, month_zero = divmod(total, 12)
    month = month_zero + 1
    _, last_day = calendar.monthrange(year, month)
    return date(year, month, min(d.day, last_day))


class TuiState:
    """Deterministic state machine driving the calendar TUI."""

    def __init__(
        self,
        service: CalendarService,
        today: date | None = None,
        initial_mode: ViewMode = ViewMode.WEEK,
    ) -> None:
        self.service = service
        self.today = today or service.today()
        self.selected_date: date = self.today
        self.view_mode: ViewMode = initial_mode
        self.focus: FocusPane = FocusPane.CALENDAR
        self.modal: ModalKind = ModalKind.NONE
        self.running: bool = True

        self.events: list[CalendarEvent] = []
        self.selected_event_idx: int = 0
        self.month_event_dates: set[date] = set()
        self._loaded_month: tuple[int, int] | None = None
        self.meta: CalendarMeta = service.get_meta()

        self.search_query: str = ""
        self.search_results: list[CalendarEvent] = []
        self.search_idx: int = 0

        self.status_message: str = "Prêt — [r] synchroniser · [/] chercher · [?] aide"
        self.status_level: StatusLevel = StatusLevel.INFO

        self.reload(force_month=True)

    @property
    def selected_event(self) -> CalendarEvent | None:
        if not self.events:
            return None
        idx = max(0, min(self.selected_event_idx, len(self.events) - 1))
        return self.events[idx]

    def reload(self, force_month: bool = False) -> None:
        self.events = self.service.events_for_view(self.selected_date, self.view_mode)
        if not self.events:
            self.selected_event_idx = 0
        else:
            self.selected_event_idx = max(0, min(self.selected_event_idx, len(self.events) - 1))

        ym = (self.selected_date.year, self.selected_date.month)
        if force_month or self._loaded_month != ym:
            self.month_event_dates = self.service.event_dates_in_month(*ym)
            self._loaded_month = ym

        self.meta = self.service.get_meta()

    def set_status(self, message: str, level: StatusLevel = StatusLevel.INFO) -> None:
        self.status_message = message
        self.status_level = level

    def _move_date(self, new_date: date) -> None:
        self.selected_date = new_date
        self.selected_event_idx = 0
        self.reload()

    def _cycle_view_mode(self) -> None:
        order = [ViewMode.DAY, ViewMode.WEEK, ViewMode.AGENDA]
        idx = (order.index(self.view_mode) + 1) % len(order)
        self.view_mode = order[idx]
        self.selected_event_idx = 0
        self.reload()
        self.set_status(f"Vue : {self.view_mode.value}", StatusLevel.INFO)

    def _set_view_mode(self, mode: ViewMode) -> None:
        self.view_mode = mode
        self.selected_event_idx = 0
        self.reload()
        self.set_status(f"Vue : {mode.value}", StatusLevel.INFO)

    def _run_refresh(self) -> None:
        try:
            self.meta = self.service.refresh(force=True)
            self.reload(force_month=True)
            ts = self.meta.last_synced.strftime("%H:%M") if self.meta.last_synced else ""
            self.set_status(f"Synced ✓ ({ts}) — {len(self.events)} événement(s)", StatusLevel.OK)
        except Exception as exc:
            self.set_status(f"Erreur sync : {exc}", StatusLevel.ERROR)

    def _update_search(self) -> None:
        self.search_results = self.service.search(self.search_query, anchor=self.today)
        self.search_idx = 0

    def handle_search_char(self, ch: str) -> None:
        if self.modal != ModalKind.SEARCH:
            return
        if ch.isprintable():
            self.search_query += ch
            self._update_search()

    def handle_search_backspace(self) -> None:
        if self.modal != ModalKind.SEARCH:
            return
        if self.search_query:
            self.search_query = self.search_query[:-1]
            self._update_search()

    def handle_action(self, action: str) -> None:
        if self.modal == ModalKind.SEARCH:
            if action == "escape":
                self.modal = ModalKind.NONE
            elif action == "up" and self.search_results:
                self.search_idx = max(0, self.search_idx - 1)
            elif action == "down" and self.search_results:
                self.search_idx = min(len(self.search_results) - 1, self.search_idx + 1)
            elif action == "enter" and self.search_results:
                chosen = self.search_results[self.search_idx]
                self.modal = ModalKind.NONE
                self.selected_date = chosen.start_date
                self.focus = FocusPane.EVENTS
                self.reload()
                for i, ev in enumerate(self.events):
                    if ev.uid == chosen.uid and ev.start == chosen.start:
                        self.selected_event_idx = i
                        break
                self.set_status(f"Aller à : {chosen.summary}", StatusLevel.INFO)
            return

        if self.modal in (ModalKind.DETAIL, ModalKind.HELP):
            if action in ("escape", "enter", "quit", "help"):
                self.modal = ModalKind.NONE
            return

        if action == "quit":
            self.running = False
            return
        if action == "tab":
            self.focus = (
                FocusPane.EVENTS if self.focus == FocusPane.CALENDAR else FocusPane.CALENDAR
            )
            return
        if action == "today":
            self._move_date(self.today)
            self.set_status("Retour à aujourd'hui", StatusLevel.INFO)
            return
        if action == "prev_month":
            self._move_date(_shift_month(self.selected_date, -1))
            return
        if action == "next_month":
            self._move_date(_shift_month(self.selected_date, 1))
            return
        if action == "view_cycle":
            self._cycle_view_mode()
            return
        if action == "view_day":
            self._set_view_mode(ViewMode.DAY)
            return
        if action == "view_week":
            self._set_view_mode(ViewMode.WEEK)
            return
        if action == "view_agenda":
            self._set_view_mode(ViewMode.AGENDA)
            return
        if action == "refresh":
            self._run_refresh()
            return
        if action == "search":
            self.modal = ModalKind.SEARCH
            self.search_query = ""
            self.search_results = []
            self.search_idx = 0
            return
        if action == "help":
            self.modal = ModalKind.HELP
            return

        if self.focus == FocusPane.CALENDAR:
            if action == "left":
                self._move_date(self.selected_date - timedelta(days=1))
            elif action == "right":
                self._move_date(self.selected_date + timedelta(days=1))
            elif action == "up":
                self._move_date(self.selected_date - timedelta(days=7))
            elif action == "down":
                self._move_date(self.selected_date + timedelta(days=7))
            elif action == "enter":
                self.focus = FocusPane.EVENTS
        else:
            if action == "up" and self.events:
                self.selected_event_idx = max(0, self.selected_event_idx - 1)
            elif action == "down" and self.events:
                self.selected_event_idx = min(len(self.events) - 1, self.selected_event_idx + 1)
            elif action == "left":
                self._move_date(self.selected_date - timedelta(days=1))
            elif action == "right":
                self._move_date(self.selected_date + timedelta(days=1))
            elif action == "enter" and self.selected_event is not None:
                self.modal = ModalKind.DETAIL
