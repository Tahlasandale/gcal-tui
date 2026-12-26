"""CLI entrypoint for gcal-tui."""

from __future__ import annotations

import argparse
from datetime import date, timedelta
from pathlib import Path
from typing import Sequence

from gcal_tui.ics_backend import DEFAULT_ICS_PATH, DEFAULT_URL_PATH, IcsBackend
from gcal_tui.models import CalendarEvent, ViewMode
from gcal_tui.service import CalendarService
from gcal_tui.ui import DAYS_SHORT_FR, run_tui


def _print_events(events: list[CalendarEvent], today: date) -> None:
    if not events:
        print("Aucun événement.")
        return
    current_day: date | None = None
    for ev in events:
        d = ev.start_date
        if d != current_day:
            current_day = d
            tag = (
                " (Aujourd'hui)"
                if d == today
                else (" (Demain)" if (d - today).days == 1 else "")
            )
            print(f"\n{DAYS_SHORT_FR[d.weekday()]} {d.strftime('%d/%m/%Y')}{tag}")
        loc = f" @ {ev.location}" if ev.location else ""
        print(f"  {ev.time_label():11s}  {ev.summary}{loc}")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="gcal-tui",
        description="TUI et CLI légère en Python pour consulter Google Calendar (.ics)",
    )
    parser.add_argument("--ics", type=Path, default=DEFAULT_ICS_PATH, help="Chemin du fichier .ics local")
    parser.add_argument("--url-file", type=Path, default=DEFAULT_URL_PATH, help="Chemin du fichier contenant l'URL .ics")
    parser.add_argument("--refresh", "-r", action="store_true", help="Forcer le téléchargement de l'ICS avant affichage")
    parser.add_argument("--no-refresh", action="store_true", help="Utiliser uniquement le cache .ics local")
    parser.add_argument("--today", action="store_true", help="Afficher les événements d'aujourd'hui (CLI)")
    parser.add_argument("--tomorrow", action="store_true", help="Afficher les événements de demain (CLI)")
    parser.add_argument("--week", action="store_true", help="Afficher les 7 prochains jours (CLI)")
    parser.add_argument("--days", type=int, metavar="N", help="Afficher les N prochains jours (CLI)")
    parser.add_argument("--range", nargs=2, metavar=("START", "END"), help="Afficher une plage YYYY-MM-DD YYYY-MM-DD (CLI)")
    parser.add_argument("--search", metavar="QUERY", help="Rechercher un mot-clé dans l'agenda (CLI)")
    parser.add_argument("--anchor", metavar="YYYY-MM-DD", help="Date de référence pour --search (tests/scripts)")
    parser.add_argument(
        "--view",
        choices=["day", "week", "agenda"],
        default="week",
        help="Vue initiale de la TUI (défaut: week)",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    backend = IcsBackend(ics_path=args.ics, url_path=args.url_file)
    service = CalendarService(backend)

    if not args.no_refresh:
        try:
            service.refresh(force=args.refresh)
        except Exception as exc:
            if not args.ics.exists():
                parser.error(str(exc))

    today = date.fromisoformat(args.anchor) if args.anchor else service.today()

    if args.search:
        _print_events(service.search(args.search, anchor=today), today)
        return 0
    if args.today:
        _print_events(service.events_between(today, today + timedelta(days=1)), today)
        return 0
    if args.tomorrow:
        t = today + timedelta(days=1)
        _print_events(service.events_between(t, t + timedelta(days=1)), today)
        return 0
    if args.week:
        _print_events(service.events_between(today, today + timedelta(days=7)), today)
        return 0
    if args.days is not None:
        _print_events(service.events_between(today, today + timedelta(days=args.days)), today)
        return 0
    if args.range:
        start_d = date.fromisoformat(args.range[0])
        end_d = date.fromisoformat(args.range[1]) + timedelta(days=1)
        _print_events(service.events_between(start_d, end_d), today)
        return 0

    return run_tui(service, initial_mode=ViewMode(args.view))
