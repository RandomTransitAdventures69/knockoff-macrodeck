from __future__ import annotations

import logging
import sys

from PySide6.QtWidgets import QApplication

from roomdeck.actions.builtin.system import builtin_actions
from roomdeck.core.action_manager import ActionManager
from roomdeck.core.action_registry import ActionRegistry
from roomdeck.storage.db import Database
from roomdeck.ui.main_window import MainWindow
from roomdeck.utils.logging import setup_logging
from roomdeck.utils.platform import data_dir


def build_registry() -> ActionRegistry:
    registry = ActionRegistry()
    registry.register_many(builtin_actions())
    return registry


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv if argv is None else argv)
    log_file = setup_logging(data_dir() / "logs")
    logging.getLogger(__name__).info("Starting RoomDeck (log: %s)", log_file)

    app = QApplication(argv)
    app.setApplicationName("RoomDeck")
    app.setOrganizationName("RoomDeck")

    db = Database(data_dir() / "roomdeck.db")
    registry = build_registry()
    manager = ActionManager(registry)

    window = MainWindow(db=db, registry=registry, manager=manager)
    window.show()

    return app.exec()
