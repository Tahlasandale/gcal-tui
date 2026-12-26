"""Curses TUI renderer and event loop for gcal-tui."""

from __future__ import annotations

import calendar
import curses
import textwrap
from datetime import date, datetime
from typing import Any

from gcal_tui.models import CalendarEvent, ViewMode
from gcal_tui.service import CalendarService
from gcal_tui.state import FocusPane, ModalKind, StatusLevel, TuiState

MIN_WIDTH = 50
MIN_HEIGHT = 14

MONTHS_FR = [
    "",
    "Janvier",
    "Février",
    "Mars",
    "Avril",
    "Mai",
    "Juin",
    "Juillet",
    "Août",
    "Septembre",
    "Octobre",
    "Novembre",
    "Décembre",
]

DAYS_SHORT_FR = ["Lun", "Mar", "Mer", "Jeu", "Ven", "Sam", "Dim"]


def map_key_to_action(key: int) -> str | None:
    if key in (curses.KEY_UP, ord("k")):
        return "up"
    if key in (curses.KEY_DOWN, ord("j")):
        return "down"
    if key in (curses.KEY_LEFT, ord("h")):
        return "left"
    if key in (curses.KEY_RIGHT, ord("l")):
        return "right"
    if key in (ord("["), ord("p")):
        return "prev_month"
    if key in (ord("]"), ord("n")):
        return "next_month"
    if key in (ord("\n"), ord("\r"), curses.KEY_ENTER):
        return "enter"
    if key == ord("\t"):
        return "tab"
    if key == 27:
        return "escape"
    if key == ord("t"):
        return "today"
    if key == ord("v"):
        return "view_cycle"
    if key == ord("1"):
        return "view_day"
    if key == ord("2"):
        return "view_week"
    if key == ord("3"):
        return "view_agenda"
    if key in (ord("r"), ord("R")):
        return "refresh"
    if key == ord("/"):
        return "search"
    if key == ord("?"):
        return "help"
    if key in (ord("q"), ord("Q")):
        return "quit"
    return None


def _safe_addnstr(win: Any, y: int, x: int, text: str, max_len: int, attr: int = 0) -> None:
    if max_len <= 0:
        return
    try:
        win.addnstr(y, x, text, max_len, attr)
    except curses.error:
        pass


def _draw_box(
    win: Any,
    y: int,
    x: int,
    height: int,
    width: int,
    title: str,
    border_attr: int,
    title_attr: int,
) -> None:
    if height < 2 or width < 4:
        return
    inner_w = width - 2
    _safe_addnstr(win, y, x, "╭" + "─" * inner_w + "╮", width, border_attr)
    for row in range(y + 1, y + height - 1):
        _safe_addnstr(win, row, x, "│", 1, border_attr)
        _safe_addnstr(win, row, x + width - 1, "│", 1, border_attr)
    _safe_addnstr(win, y + height - 1, x, "╰" + "─" * inner_w + "╯", width, border_attr)

    if title:
        label = f" {title} "
        if len(label) > inner_w - 2:
            label = label[: max(0, inner_w - 3)] + "… "
        _safe_addnstr(win, y, x + 2, label, inner_w - 1, title_attr)


def _format_day_heading(d: date, today: date) -> str:
    base = f"{DAYS_SHORT_FR[d.weekday()]} {d.strftime('%d/%m/%Y')}"
    if d == today:
        return f"{base}  • Aujourd'hui"
    if (d - today).days == 1:
        return f"{base}  • Demain"
    return base


def _render_calendar_pane(
    win: Any,
    state: TuiState,
    y: int,
    x: int,
    height: int,
    width: int,
    palette: dict[str, int],
) -> None:
    focused = state.focus == FocusPane.CALENDAR
    c_accent = palette.get("accent", 0)
    c_border = palette.get("border", 0)
    c_selected = palette.get("selected", 0)
    c_today = palette.get("today", 0)
    c_event = palette.get("event_day", 0)
    c_dim = palette.get("dim", 0)

    month_title = f"{MONTHS_FR[state.selected_date.month]} {state.selected_date.year}"
    _draw_box(
        win,
        y,
        x,
        height,
        width,
        month_title,
        c_accent if focused else c_border,
        c_accent if focused else c_dim,
    )

    inner_x = x + 2
    inner_w = width - 4
    cur_y = y + 1

    # Weekday header
    header = "Lu Ma Me Je Ve Sa Di"
    _safe_addnstr(win, cur_y, inner_x, header, inner_w, c_dim)
    cur_y += 1

    cal = calendar.Calendar(firstweekday=0)
    weeks = cal.monthdatescalendar(state.selected_date.year, state.selected_date.month)
    for week in weeks:
        if cur_y >= y + height - 1:
            break
        col_x = inner_x
        for d in week:
            in_month = d.month == state.selected_date.month
            has_ev = d in state.month_event_dates
            is_sel = d == state.selected_date
            is_today = d == state.today

            day_txt = f"{d.day:2d}"
            marker = "·" if (has_ev and in_month) else " "

            if is_sel:
                attr = c_selected
            elif is_today:
                attr = c_today
            elif not in_month:
                attr = c_dim
            elif has_ev:
                attr = c_event
            else:
                attr = 0

            _safe_addnstr(win, cur_y, col_x, day_txt, 2, attr)
            _safe_addnstr(win, cur_y, col_x + 2, marker, 1, c_accent if (has_ev and in_month) else c_dim)
            col_x += 3
        cur_y += 1

    # Mode indicator + summary below calendar grid
    cur_y += 1
    if cur_y < y + height - 2:
        _safe_addnstr(win, cur_y, inner_x, "─" * min(inner_w, 20), inner_w, c_border)
        cur_y += 1

    modes = [
        (ViewMode.DAY, "1:Jour"),
        (ViewMode.WEEK, "2:Sem"),
        (ViewMode.AGENDA, "3:14j"),
    ]
    if cur_y < y + height - 1:
        mx = inner_x
        for m, label in modes:
            attr = c_selected if state.view_mode == m else c_dim
            _safe_addnstr(win, cur_y, mx, f" {label} ", max(0, inner_x + inner_w - mx), attr)
            mx += len(label) + 2
        cur_y += 2

    if cur_y < y + height - 1:
        m_full = MONTHS_FR[state.selected_date.month]
        month_abbr = m_full if len(m_full) <= 4 else f"{m_full[:3]}."
        sel_label = f"{DAYS_SHORT_FR[state.selected_date.weekday()]} {state.selected_date.day:02d} {month_abbr} {state.selected_date.year}"
        _safe_addnstr(win, cur_y, inner_x, sel_label, inner_w, c_accent)
        cur_y += 1

    if cur_y < y + height - 1:
        count_txt = f"{len(state.events)} événement(s)"
        _safe_addnstr(win, cur_y, inner_x, count_txt, inner_w, c_dim)
        cur_y += 1

    if cur_y < y + height - 1:
        _safe_addnstr(win, cur_y, inner_x, "· = jour occupé", inner_w, c_dim)


def _render_events_pane(
    win: Any,
    state: TuiState,
    y: int,
    x: int,
    height: int,
    width: int,
    palette: dict[str, int],
) -> None:
    focused = state.focus == FocusPane.EVENTS
    c_accent = palette.get("accent", 0)
    c_border = palette.get("border", 0)
    c_selected = palette.get("selected", 0)
    c_today = palette.get("today", 0)
    c_dim = palette.get("dim", 0)

    mode_titles = {
        ViewMode.DAY: f"Jour — {state.selected_date.strftime('%d/%m/%Y')}",
        ViewMode.WEEK: f"Semaine dès le {state.selected_date.strftime('%d/%m/%Y')}",
        ViewMode.AGENDA: f"Agenda 14j dès le {state.selected_date.strftime('%d/%m/%Y')}",
    }
    _draw_box(
        win,
        y,
        x,
        height,
        width,
        f"{mode_titles[state.view_mode]} ({len(state.events)})",
        c_accent if focused else c_border,
        c_accent if focused else c_dim,
    )

    inner_x = x + 2
    inner_w = width - 4
    inner_h = height - 2
    if inner_h <= 0 or inner_w <= 0:
        return

    if not state.events:
        msg = "Aucun événement sur cette période."
        _safe_addnstr(win, y + 2, inner_x, msg, inner_w, c_dim)
        return

    # Build display rows: ("day", date) or ("event", idx, CalendarEvent)
    rows: list[tuple[str, Any]] = []
    last_day: date | None = None
    selected_row = 0
    for idx, ev in enumerate(state.events):
        d = ev.start_date
        if d != last_day:
            if last_day is not None:
                rows.append(("blank", None))
            rows.append(("day", d))
            last_day = d
        if idx == state.selected_event_idx:
            selected_row = len(rows)
        rows.append(("event", (idx, ev)))

    # Scroll viewport to keep selected_row visible
    offset = 0
    if selected_row >= inner_h:
        offset = selected_row - inner_h + 2
    offset = max(0, min(offset, max(0, len(rows) - inner_h)))

    for line_no, item in enumerate(rows[offset : offset + inner_h]):
        row_y = y + 1 + line_no
        kind, payload = item
        if kind == "blank":
            continue
        if kind == "day":
            heading = _format_day_heading(payload, state.today)
            attr = c_today if payload == state.today else c_accent
            _safe_addnstr(win, row_y, inner_x, heading, inner_w, attr)
        elif kind == "event":
            idx, ev = payload
            is_sel = idx == state.selected_event_idx
            prefix = "▸ " if (is_sel and focused) else "  "
            time_col = f"{ev.time_label():11s}"
            loc_suffix = f"  @ {ev.location}" if ev.location else ""
            line = f"{prefix}{time_col}  {ev.summary}{loc_suffix}"
            if len(line) > inner_w and inner_w > 1:
                line = line[: inner_w - 1] + "…"
            if is_sel and focused:
                attr = c_selected
                line = line.ljust(inner_w)
            elif is_sel:
                attr = c_accent
            else:
                attr = 0
            _safe_addnstr(win, row_y, inner_x, line, inner_w, attr)


def _clear_modal_bg(win: Any, y: int, x: int, height: int, width: int) -> None:
    blank = " " * width
    for row in range(y, y + height):
        _safe_addnstr(win, row, x, blank, width, 0)


def _render_detail_modal(
    win: Any, state: TuiState, height: int, width: int, palette: dict[str, int]
) -> None:
    ev = state.selected_event
    if ev is None:
        return
    mw = min(width - 6, 74)
    mh = min(height - 4, 18)
    my = max(1, (height - mh) // 2)
    mx = max(2, (width - mw) // 2)

    _clear_modal_bg(win, my, mx, mh, mw)
    _draw_box(win, my, mx, mh, mw, "Détail de l'événement", palette.get("accent", 0), palette.get("accent", 0))

    inner_x = mx + 2
    inner_w = mw - 4
    cur_y = my + 1

    lines: list[tuple[str, int]] = [
        (ev.summary, palette.get("today", 0)),
        ("─" * min(inner_w, 40), palette.get("border", 0)),
        (f"Date   : {_format_day_heading(ev.start_date, state.today)}", 0),
        (f"Horaire: {ev.time_label()}", 0),
    ]
    if ev.location:
        lines.append((f"Lieu   : {ev.location}", palette.get("accent", 0)))
    if ev.status:
        lines.append((f"Statut : {ev.status}", palette.get("dim", 0)))
    if ev.url:
        lines.append((f"Lien   : {ev.url}", palette.get("dim", 0)))
    if ev.description:
        lines.append(("", 0))
        for para in ev.description.splitlines():
            wrapped = textwrap.wrap(para, width=inner_w) or [""]
            for wline in wrapped:
                lines.append((wline, 0))

    max_rows = mh - 3
    for text, attr in lines[:max_rows]:
        _safe_addnstr(win, cur_y, inner_x, text, inner_w, attr)
        cur_y += 1

    _safe_addnstr(win, my + mh - 2, inner_x, "[Esc / Enter] Fermer", inner_w, palette.get("dim", 0))


def _render_search_modal(
    win: Any, state: TuiState, height: int, width: int, palette: dict[str, int]
) -> None:
    mw = min(width - 6, 76)
    mh = min(height - 4, 18)
    my = max(1, (height - mh) // 2)
    mx = max(2, (width - mw) // 2)

    _clear_modal_bg(win, my, mx, mh, mw)
    _draw_box(win, my, mx, mh, mw, "Rechercher dans l'agenda", palette.get("accent", 0), palette.get("accent", 0))

    inner_x = mx + 2
    inner_w = mw - 4
    _safe_addnstr(win, my + 1, inner_x, f"/ {state.search_query}_", inner_w, palette.get("today", 0))
    _safe_addnstr(win, my + 2, inner_x, "─" * inner_w, inner_w, palette.get("border", 0))

    list_h = mh - 5
    if not state.search_query.strip():
        _safe_addnstr(win, my + 3, inner_x, "Tape un mot-clé (titre, lieu, description)...", inner_w, palette.get("dim", 0))
    elif not state.search_results:
        _safe_addnstr(win, my + 3, inner_x, "Aucun résultat.", inner_w, palette.get("dim", 0))
    else:
        offset = max(0, state.search_idx - list_h + 1)
        for i, ev in enumerate(state.search_results[offset : offset + list_h]):
            abs_i = offset + i
            is_sel = abs_i == state.search_idx
            line = f"{ev.start_date.strftime('%d/%m/%Y')}  {ev.time_label():11s}  {ev.summary}"
            if is_sel:
                _safe_addnstr(win, my + 3 + i, inner_x, line.ljust(inner_w), inner_w, palette.get("selected", 0))
            else:
                _safe_addnstr(win, my + 3 + i, inner_x, line, inner_w, 0)

    hint = f"{len(state.search_results)} résultat(s) · [↑↓] choisir · [Enter] ouvrir · [Esc] fermer"
    _safe_addnstr(win, my + mh - 2, inner_x, hint, inner_w, palette.get("dim", 0))


def _render_help_modal(
    win: Any, height: int, width: int, palette: dict[str, int]
) -> None:
    mw = min(width - 6, 62)
    mh = min(height - 4, 16)
    my = max(1, (height - mh) // 2)
    mx = max(2, (width - mw) // 2)

    _clear_modal_bg(win, my, mx, mh, mw)
    _draw_box(win, my, mx, mh, mw, "Raccourcis clavier", palette.get("accent", 0), palette.get("accent", 0))

    shortcuts = [
        ("← → / h l", "Jour précédent / suivant"),
        ("↑ ↓ / k j", "Semaine (calendrier) ou événement (liste)"),
        ("[ ] / p n", "Mois précédent / suivant"),
        ("Tab", "Basculer Calendrier ↔ Événements"),
        ("Enter", "Ouvrir le détail de l'événement"),
        ("1 / 2 / 3 / v", "Vue Jour / Semaine / Agenda 14j"),
        ("t", "Revenir à aujourd'hui"),
        ("/", "Rechercher un événement"),
        ("r", "Rafraîchir le flux Google Calendar (.ics)"),
        ("q", "Quitter"),
    ]
    inner_x = mx + 2
    inner_w = mw - 4
    for i, (keys, desc) in enumerate(shortcuts[: mh - 3]):
        _safe_addnstr(win, my + 1 + i, inner_x, f"{keys:14s}  {desc}", inner_w, 0)
    _safe_addnstr(win, my + mh - 2, inner_x, "[Esc / ?] Fermer", inner_w, palette.get("dim", 0))


def render_screen(win: Any, state: TuiState, palette: dict[str, int]) -> None:
    win.erase()
    height, width = win.getmaxyx()

    c_header = palette.get("header", 0)
    c_ok = palette.get("ok", 0)
    c_err = palette.get("error", 0)
    c_dim = palette.get("dim", 0)

    if width < MIN_WIDTH or height < MIN_HEIGHT:
        msg = f"Terminal too small ({width}x{height}, min {MIN_WIDTH}x{MIN_HEIGHT})"
        _safe_addnstr(win, height // 2, max(0, (width - len(msg)) // 2), msg, width, c_err)
        win.refresh()
        return

    # 1. Header bar
    sync_txt = (
        f"SYNC {state.meta.last_synced.strftime('%H:%M')} ✓"
        if state.meta.last_synced
        else "LOCAL"
    )
    left_hdr = f" gcal-tui  │  {state.meta.calendar_name}"
    right_hdr = f" {sync_txt} "
    pad = max(1, width - len(left_hdr) - len(right_hdr))
    _safe_addnstr(win, 0, 0, (left_hdr + " " * pad + right_hdr).ljust(width), width, c_header)

    # 2. Main two-pane body
    body_y = 1
    body_h = height - 3
    left_w = 25
    right_x = left_w
    right_w = width - left_w

    _render_calendar_pane(win, state, body_y, 0, body_h, left_w, palette)
    _render_events_pane(win, state, body_y, right_x, body_h, right_w, palette)

    # 3. Status bar
    status_y = height - 2
    if state.status_level == StatusLevel.OK:
        s_attr = c_ok
    elif state.status_level == StatusLevel.ERROR:
        s_attr = c_err
    else:
        s_attr = c_dim
    _safe_addnstr(win, status_y, 1, state.status_message, width - 2, s_attr)

    # 4. Footer shortcut bar
    footer = " ↑↓/hjkl nav · Tab panneau · Enter détail · 1/2/3 vue · t auj · / chercher · r sync · ? aide · q quitter "
    _safe_addnstr(win, height - 1, 0, footer.ljust(width), width, c_header)

    # 5. Active modal overlay
    if state.modal == ModalKind.DETAIL:
        _render_detail_modal(win, state, height, width, palette)
    elif state.modal == ModalKind.SEARCH:
        _render_search_modal(win, state, height, width, palette)
    elif state.modal == ModalKind.HELP:
        _render_help_modal(win, height, width, palette)

    win.refresh()


def _init_palette() -> dict[str, int]:
    curses.start_color()
    curses.use_default_colors()
    curses.init_pair(1, curses.COLOR_BLACK, curses.COLOR_CYAN)    # header
    curses.init_pair(2, curses.COLOR_CYAN, -1)                    # accent
    curses.init_pair(3, curses.COLOR_WHITE, -1)                   # border
    curses.init_pair(4, curses.COLOR_BLACK, curses.COLOR_BLUE)    # selected
    curses.init_pair(5, curses.COLOR_GREEN, -1)                   # ok / today
    curses.init_pair(6, curses.COLOR_RED, -1)                     # error
    curses.init_pair(7, curses.COLOR_YELLOW, -1)                  # event day
    return {
        "header": curses.color_pair(1) | curses.A_BOLD,
        "accent": curses.color_pair(2) | curses.A_BOLD,
        "border": curses.color_pair(3) | curses.A_DIM,
        "selected": curses.color_pair(4) | curses.A_BOLD,
        "ok": curses.color_pair(5) | curses.A_BOLD,
        "today": curses.color_pair(5) | curses.A_BOLD,
        "error": curses.color_pair(6) | curses.A_BOLD,
        "event_day": curses.color_pair(7) | curses.A_BOLD,
        "dim": curses.A_DIM,
    }


def run_tui(service: CalendarService, initial_mode: ViewMode = ViewMode.WEEK) -> int:
    def _main(stdscr: Any) -> int:
        curses.curs_set(0)
        stdscr.keypad(True)
        palette = _init_palette()
        state = TuiState(service, initial_mode=initial_mode)

        while state.running:
            render_screen(stdscr, state, palette)
            key = stdscr.getch()
            if key == curses.KEY_RESIZE:
                continue
            if state.modal == ModalKind.SEARCH:
                if key == 27:
                    state.handle_action("escape")
                elif key in (curses.KEY_UP,):
                    state.handle_action("up")
                elif key in (curses.KEY_DOWN,):
                    state.handle_action("down")
                elif key in (ord("\n"), ord("\r"), curses.KEY_ENTER):
                    state.handle_action("enter")
                elif key in (curses.KEY_BACKSPACE, 127, 8):
                    state.handle_search_backspace()
                elif 32 <= key <= 126:
                    state.handle_search_char(chr(key))
                continue

            action = map_key_to_action(key)
            if action:
                state.handle_action(action)
        return 0

    return curses.wrapper(_main)
