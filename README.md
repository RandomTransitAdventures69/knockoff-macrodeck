# RoomDeck

RoomDeck is a modular, local-first room control dashboard built with Python 3 and PySide6. It provides a configurable button grid to run actions (commands, apps, scripts, files, URLs) and is designed to grow into a full room-control platform (media, networking, automation, widgets, plugins).

This repository is Linux-first and cross-platform in architecture. It is not an Electron/web app and does not require an internet connection for core use.

## Status

**Milestone 1 (MVP)** is implemented:
- PySide6 main window with a configurable button grid
- Pages (create/rename/switch)
- Drag-and-drop button rearrangement
- Button editor (label, color, icon, single action)
- Built-in actions: run command, open app, run script, open file/directory, open URL
- Central `ActionManager` (GUI never executes action logic directly)
- Async execution for actions (UI stays responsive)
- SQLite persistence for profiles/pages/buttons
- Profile create/rename/duplicate/switch
- Import/export profiles as JSON (never overwrites existing profiles silently)
- Dark/light theme baseline and keyboard shortcuts (Ctrl+1..9 triggers visible buttons)
- Logging to console and a rotating log file

Planned next: multi-action macros, hold/toggle/repeat, widgets, media/network/automation integrations, plugin loader.

## Requirements

- Python 3.10+
- PySide6

## Run (development)

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
python -m roomdeck
```

## Tests

```bash
pytest -q
```

## Data & config locations

Linux defaults (XDG):
- Database: `~/.local/share/roomdeck/roomdeck.db`
- Logs: `~/.local/share/roomdeck/logs/roomdeck.log`
- Plugins (future): `~/.config/roomdeck/plugins/`

RoomDeck never silently overwrites existing user configuration. Profile imports create a new profile; exports write a JSON file you choose.

## Architecture

See [ARCHITECTURE.md](ARCHITECTURE.md) for the module layout and design.
