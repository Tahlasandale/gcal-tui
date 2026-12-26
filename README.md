# gcal-tui

Application TUI & CLI légère en Python (`curses`) pour consulter Google Calendar depuis un flux `.ics` privé (`~/.config/gcal-ics/`).

## Aperçu

| Vue principale (calendrier mensuel + semaine) | Détail d'un événement (`Enter`) | Recherche instantanée (`/`) |
| :---: | :---: | :---: |
| ![Vue principale gcal-tui](docs/screenshots/main.png) | ![Modale détail gcal-tui](docs/screenshots/detail.png) | ![Modale recherche gcal-tui](docs/screenshots/search.png) |

## Fonctionnalités

- **Calendrier mensuel interactif** (panneau gauche) avec repère sur aujourd'hui et les jours occupés (`·`).
- **Liste d'événements** (panneau droit) avec vues **Jour (`1`)**, **Semaine 7j (`2`)** et **Agenda 14j (`3`)**.
- **Modale de détail (`Enter`)** affichant date, horaire, lieu, statut, lien et description complète.
- **Recherche instantanée (`/`)** sur le titre, le lieu et la description.
- **Synchronisation atomique (`r`)** du flux `.ics` avec cache local (`~/.config/gcal-ics/calendar.ics`, permissions `0600`).
- **Modes CLI non-interactifs** : `--today`, `--tomorrow`, `--week`, `--days N`, `--range START END`, `--search QUERY`.

## Utilisation

```bash
# Lancer la TUI
gcal-tui

# Modes CLI rapides
gcal-tui --today
gcal-tui --week
gcal-tui --days 14
gcal-tui --range 2026-12-26 2027-01-05
gcal-tui --search "Maths"
```

## Raccourcis TUI

| Touche | Action |
| :--- | :--- |
| `← →` / `h l` | Jour précédent / suivant |
| `↑ ↓` / `k j` | Semaine (calendrier) ou événement (liste) |
| `[ ]` / `p n` | Mois précédent / suivant |
| `Tab` | Changer de panneau (Calendrier ↔ Événements) |
| `Enter` | Ouvrir le détail de l'événement |
| `1` / `2` / `3` / `v` | Vue Jour / Semaine / Agenda 14j |
| `t` | Revenir à aujourd'hui |
| `/` | Rechercher dans l'agenda |
| `r` | Forcer le rafraîchissement du flux `.ics` |
| `?` | Afficher l'aide |
| `q` | Quitter |

## Tests

```bash
cd ~/Documents/dev/gcal-tui
~/.local/share/gcalcli-venv/bin/python3 -m unittest discover -s tests -v
```
