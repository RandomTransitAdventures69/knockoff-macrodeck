# RoomDeck — Architecture Proposal

## 1. Purpose
RoomDeck is a modular, open-source desktop room control platform (Linux-first, cross-platform) built with Python 3 + PySide6. It provides a customizable button-grid dashboard to control apps, system functions, media, scripts, network services, and room devices. It is inspired by Stream Deck/BetterDeskThing but designed as a local-first control center, not a Stream Deck clone.

## 2. Design goals
- **Modular**: actions, widgets, integrations, and plugins are isolated behind stable interfaces.
- **Local-first**: fully usable offline; optional online widgets/integrations are opt-in.
- **Safe execution**: GUI never runs action logic directly; all execution flows through `ActionManager`.
- **Non-blocking UI**: long-running actions run asynchronously (Qt thread pool / workers) with status + error reporting.
- **Persistent & portable**: SQLite as source of truth; JSON for import/export and user-editable configs.
- **No bloat**: no Electron, no web GUI, no unnecessary background services, minimal dependencies.

## 3. High-level structure
```
roomdeck/
  __main__.py            # entry point
  app.py                 # QApplication bootstrap, wiring
  core/
    action_manager.py    # central dispatcher, validation, async execution, logging
    action_registry.py   # registers built-in + plugin actions by type id
    models.py            # dataclasses: Profile, Page, Button, ActionSpec, Macro
    events.py            # Qt signals for UI updates (execution state, config changes)
  ui/
    main_window.py       # main dashboard window, menus, profile switcher
    grid_view.py         # configurable button grid (pages/folders, drag-drop)
    button_editor.py     # dialog to configure a button and its actions
    settings_dialog.py   # global settings (theme, accent, grid defaults)
    widgets_panel.py     # dock/panel hosting widgets
  actions/
    base.py              # Action interface (id, name, schema, execute, validate)
    builtin/
      system.py          # open app/command/script/file, lock/sleep, volume/brightness
      media.py           # play/pause/next/prev/volume (playerctl/MPRIS where available)
      network.py         # ping, HTTP request, open URL, service check
      automation.py      # HTTP/MQTT hooks (optional deps)
      macro.py           # sequence/delay/conditional/repeat
  plugins/
    loader.py            # discovers and loads plugins from user config dir
  widgets/
    base.py              # Widget interface
    builtin/
      clock.py, system_stats.py, media_now_playing.py, service_status.py
  integrations/
    jellyfin.py          # optional Jellyfin API client
    spotify.py           # optional Spotify (MPRIS/local API) adapter
    mqtt.py              # optional MQTT client wrapper
  profiles/
    manager.py           # profile CRUD, duplicate, import/export, active profile
  storage/
    db.py                # SQLite schema + migrations + repositories
    json_io.py           # JSON import/export (profiles/macros/settings)
  settings/
    service.py           # global settings load/save, defaults
  utils/
    logging.py           # logging setup (file + console)
    platform.py          # OS detection / capability checks
tests/
  test_action_manager.py
  test_storage.py
  test_profiles.py
```

## 4. Core data model (conceptual)
- **Profile**: id, name, pages[], settings (grid size, theme), active flag.
- **Page**: id, name, buttons[], parent_page_id (folder nesting), order.
- **Button**: id, label, icon, color/bg, position, size, action_specs[], mode (single/multi/toggle/hold/repeat).
- **ActionSpec**: type (registry key), params (dict), delay_ms, condition, on_success/on_failure.
- **Macro**: named reusable list of ActionSpecs (can be referenced by buttons).

SQLite stores normalized entities; JSON export emits a portable profile bundle (versioned schema).

## 5. Action system
- `Action` base: `type_id`, `display_name`, `schema()` (parameter metadata for UI), `validate(params)`, `execute(context, params)`.
- `ActionRegistry`: maps `type_id -> Action class/factory`; built-ins registered at startup, plugins registered by loader.
- `ActionManager` (the only execution entry point):
  - accepts `ActionSpec`/sequence + execution context (profile, button, variables)
  - validates params
  - runs via `QThreadPool` worker; emits signals: started/progress/succeeded/failed
  - supports delays, repeat, hold, toggle state, conditional checks, and stop/cancel
  - catches exceptions, logs them, surfaces user-safe errors to UI
- **Macros** are executed by `ActionManager` as sequences (reusable, import/exportable).

## 6. Plugin architecture
- Plugin = Python module/package exposing `register(registry)` or a `Plugin` class.
- Discovered from `~/.config/roomdeck/plugins/` (and project `plugins/` for dev).
- Plugins can add actions/widgets/integrations; loaded lazily with error isolation (a bad plugin cannot crash core).
- No arbitrary auto-download; local files only.

## 7. UI architecture
- PySide6 main window: left/top bar (profile, page/folder nav), central button grid, optional widget panel.
- `GridView` renders buttons from model; supports drag-and-drop rearrange, context menu (edit/duplicate/delete), keyboard shortcuts.
- `ButtonEditor` builds a form from action `schema()` metadata (no hardcoded per-action UI where possible).
- Themes: dark/light + accent color via Qt stylesheets/palette; consistent spacing, square buttons, minimal animation.
- Touch/mouse/keyboard: clickable buttons, shortcuts via `QShortcut`, scalable grid.

## 8. Storage & config
- **SQLite** (`~/.local/share/roomdeck/roomdeck.db` on Linux): profiles, pages, buttons, actions, macros, settings. Schema versioned with migrations.
- **JSON**: import/export profiles/macros; never overwrite existing user config silently (confirm on import, write to new profile or timestamped backup).
- Settings stored in DB + optional JSON mirror for manual editing.

## 9. Async, logging, errors
- `concurrent.futures`/`QThreadPool` for action execution; UI receives Qt signals.
- Logging via stdlib `logging` to console + rotating file (`~/.local/share/roomdeck/logs/roomdeck.log`).
- Errors shown as non-blocking notifications/dialogs with actionable messages; full details in logs.

## 10. MVP milestones

### Milestone 1 (working MVP)
- App bootstrap, logging, SQLite storage, default profile auto-created.
- Main window with configurable button grid, pages, drag-and-drop rearrange.
- Button editor: label, color, icon path, single action (launch command/app, open file/dir, run script).
- Central `ActionManager` + registry; async execution; safe error handling.
- Profile create/rename/duplicate/switch; persist across restarts.
- Dark/light theme baseline, keyboard shortcut to trigger buttons.

### Milestone 2
- Multi-action sequences, delays, toggle/hold/repeat, reusable macros.
- Folders/nested pages, import/export profiles (JSON), global shortcuts.
- Media controls (playerctl/MPRIS), volume/brightness, system actions with confirmations.

### Milestone 3
- Widget framework + built-ins (clock, CPU/RAM, media, service status).
- Network actions (ping, HTTP, service checks) and status widgets.
- Jellyfin integration (status/now playing) as optional integration.

### Milestone 4
- Room automation: MQTT/HTTP device actions, smart light/plug adapters.
- Plugin loader hardening, plugin examples, conditional actions/variables.
- Packaging (pip/pyproject), cross-platform polish (Windows/macOS), more tests.

## 11. Dependencies (minimal)
- Required: `PySide6` (GUI), Python stdlib (`sqlite3`, `json`, `logging`, `subprocess`, `dataclasses`).
- Optional (feature-gated): `paho-mqtt` (MQTT), `requests` or stdlib `urllib` (HTTP/Jellyfin), `psutil` (system stats widget).

## 12. Development rules honored
- Inspect repo before changes (repo was empty except an unrelated file; not overwritten).
- GUI never executes actions directly; `ActionManager` is the only path.
- No silent config overwrite; imports create new profiles/backups.
- No GTK/Electron/web GUI; no unnecessary services.
- Tests for action system and storage.
