from __future__ import annotations

import json
import logging
from pathlib import Path

from PySide6.QtCore import Qt, QTimer, Signal, QObject, Slot
from PySide6.QtGui import QAction, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QStatusBar,
    QToolBar,
    QVBoxLayout,
    QWidget,
)

from roomdeck.core.action_manager import ActionManager, ExecutionResult
from roomdeck.core.action_registry import ActionRegistry
from roomdeck.core.models import ActionSpec, ButtonModel, PageModel, ProfileModel, new_id
from roomdeck.actions.base import ActionContext
from roomdeck.storage.db import Database
from roomdeck.storage.json_io import read_json, write_json
from roomdeck.ui.button_editor import ButtonEditorDialog
from roomdeck.ui.grid_widget import ButtonGridWidget

log = logging.getLogger(__name__)


class _ResultBridge(QObject):
    """Bridges background-thread action results back to the Qt main thread."""

    finished = Signal(object)  # ExecutionResult


class MainWindow(QMainWindow):
    def __init__(self, db: Database, registry: ActionRegistry, manager: ActionManager) -> None:
        super().__init__()
        self.db = db
        self.registry = registry
        self.manager = manager
        self.current_profile: ProfileModel | None = None
        self.current_page: PageModel | None = None

        self.setWindowTitle("RoomDeck")
        self.resize(1100, 700)

        self._bridge = _ResultBridge()
        self._bridge.finished.connect(self._on_action_finished)
        # Hook manager callbacks to bridge into UI thread
        self.manager.on_finish(lambda result: self._bridge.finished.emit(result))

        self._build_ui()
        self._load_initial_state()
        self._apply_theme("dark")

    # ---------- UI ----------
    def _build_ui(self) -> None:
        toolbar = QToolBar("Main")
        toolbar.setMovable(False)
        self.addToolBar(toolbar)

        toolbar.addWidget(QLabel("Profile:"))
        self.profile_combo = QComboBox()
        self.profile_combo.setMinimumWidth(180)
        self.profile_combo.currentIndexChanged.connect(self._on_profile_changed)
        toolbar.addWidget(self.profile_combo)

        add_profile_btn = QPushButton("New")
        add_profile_btn.clicked.connect(self._new_profile)
        toolbar.addWidget(add_profile_btn)
        rename_profile_btn = QPushButton("Rename")
        rename_profile_btn.clicked.connect(self._rename_profile)
        toolbar.addWidget(rename_profile_btn)
        dup_profile_btn = QPushButton("Duplicate")
        dup_profile_btn.clicked.connect(self._duplicate_profile)
        toolbar.addWidget(dup_profile_btn)

        toolbar.addSeparator()
        toolbar.addWidget(QLabel("Page:"))
        self.page_combo = QComboBox()
        self.page_combo.setMinimumWidth(160)
        self.page_combo.currentIndexChanged.connect(self._on_page_changed)
        toolbar.addWidget(self.page_combo)

        add_page_btn = QPushButton("Add Page")
        add_page_btn.clicked.connect(self._add_page)
        toolbar.addWidget(add_page_btn)
        rename_page_btn = QPushButton("Rename Page")
        rename_page_btn.clicked.connect(self._rename_page)
        toolbar.addWidget(rename_page_btn)
        del_page_btn = QPushButton("Delete Page")
        del_page_btn.clicked.connect(self._delete_page)
        toolbar.addWidget(del_page_btn)

        toolbar.addSeparator()
        add_btn = QPushButton("Add Button")
        add_btn.clicked.connect(lambda: self._add_button())
        toolbar.addWidget(add_btn)

        # Menu
        menubar = self.menuBar()
        file_menu = menubar.addMenu("&File")
        export_act = QAction("Export Profile…", self)
        export_act.triggered.connect(self._export_profile)
        file_menu.addAction(export_act)
        import_act = QAction("Import Profile…", self)
        import_act.triggered.connect(self._import_profile)
        file_menu.addAction(import_act)
        file_menu.addSeparator()
        quit_act = QAction("Quit", self)
        quit_act.setShortcut(QKeySequence.StandardKey.Quit)
        quit_act.triggered.connect(self.close)
        file_menu.addAction(quit_act)

        view_menu = menubar.addMenu("&View")
        dark_act = QAction("Dark Theme", self)
        dark_act.triggered.connect(lambda: self._apply_theme("dark"))
        view_menu.addAction(dark_act)
        light_act = QAction("Light Theme", self)
        light_act.triggered.connect(lambda: self._apply_theme("light"))
        view_menu.addAction(light_act)

        profile_menu = menubar.addMenu("&Profile")
        newp = QAction("New Profile", self)
        newp.triggered.connect(self._new_profile)
        profile_menu.addAction(newp)
        renp = QAction("Rename Profile", self)
        renp.triggered.connect(self._rename_profile)
        profile_menu.addAction(renp)
        dupp = QAction("Duplicate Profile", self)
        dupp.triggered.connect(self._duplicate_profile)
        profile_menu.addAction(dupp)
        delp = QAction("Delete Profile", self)
        delp.triggered.connect(self._delete_profile)
        profile_menu.addAction(delp)

        # Central
        central = QWidget()
        self.setCentralWidget(central)
        v = QVBoxLayout(central)
        v.setContentsMargins(6, 6, 6, 6)

        header = QHBoxLayout()
        self.page_title = QLabel("Page")
        self.page_title.setStyleSheet("font-size: 18px; font-weight: 700;")
        header.addWidget(self.page_title)
        header.addStretch(1)
        self.hint_label = QLabel("Tip: drag buttons to rearrange · right-click to edit · Ctrl+1..9 to run")
        self.hint_label.setStyleSheet("color: #888;")
        header.addWidget(self.hint_label)
        v.addLayout(header)

        self.grid = ButtonGridWidget()
        self.grid.button_triggered.connect(self._on_button_triggered)
        self.grid.button_edit_requested.connect(self._edit_button)
        self.grid.button_delete_requested.connect(self._delete_button)
        self.grid.button_move_requested.connect(self._move_button)
        self.grid.add_requested.connect(self._add_button)
        v.addWidget(self.grid, 1)

        self.status = QStatusBar()
        self.setStatusBar(self.status)
        self.status.showMessage("Ready")

        self._install_shortcuts()

    def _install_shortcuts(self) -> None:
        # Ctrl+1..9 trigger visible buttons in position order
        for i in range(9):
            sc = QShortcut(QKeySequence(f"Ctrl+{i+1}"), self)
            sc.activated.connect(lambda idx=i: self._trigger_position(idx))

    def _trigger_position(self, pos: int) -> None:
        if not self.current_page:
            return
        for b in self.current_page.buttons:
            if b.position == pos:
                self._on_button_triggered(b.id)
                return
        self.status.showMessage(f"No button at slot {pos + 1}", 3000)

    # ---------- state loading ----------
    def _load_initial_state(self) -> None:
        self._refresh_profiles(select_active=True)

    def _refresh_profiles(self, select_active: bool = False) -> None:
        profiles = self.db.list_profiles()
        self.profile_combo.blockSignals(True)
        self.profile_combo.clear()
        active_index = 0
        for i, p in enumerate(profiles):
            self.profile_combo.addItem(p.name, p.id)
            if p.is_active:
                active_index = i
        self.profile_combo.blockSignals(False)
        if profiles:
            self.profile_combo.setCurrentIndex(active_index if select_active else max(0, self.profile_combo.currentIndex()))
            self._load_profile(self.profile_combo.currentData())
        else:
            # Should not happen because DB ensures default, but be safe.
            prof = self.db.create_profile("Default", make_active=True)
            self._refresh_profiles(select_active=True)

    def _load_profile(self, profile_id: str) -> None:
        if not profile_id:
            return
        profile = self.db.get_profile(profile_id)
        if not profile:
            return
        self.current_profile = profile
        self.db.set_active_profile(profile.id)
        self._refresh_pages()

    def _refresh_pages(self, select_page_id: str | None = None) -> None:
        if not self.current_profile:
            return
        self.current_profile = self.db.get_profile(self.current_profile.id) or self.current_profile
        pages = self.current_profile.pages
        self.page_combo.blockSignals(True)
        self.page_combo.clear()
        target_index = 0
        for i, p in enumerate(pages):
            self.page_combo.addItem(p.name, p.id)
            if select_page_id and p.id == select_page_id:
                target_index = i
        self.page_combo.blockSignals(False)
        if pages:
            self.page_combo.setCurrentIndex(target_index)
            self._load_page(self.page_combo.currentData())
        else:
            self.current_page = None
            self.grid.set_buttons([], 3, 5)

    def _load_page(self, page_id: str) -> None:
        if not self.current_profile or not page_id:
            return
        # reload page fresh
        pages = self.db.list_pages(self.current_profile.id)
        page = next((p for p in pages if p.id == page_id), None)
        if not page:
            return
        self.current_page = page
        self.page_title.setText(page.name)
        self.grid.set_buttons(page.buttons, page.rows, page.cols)

    # ---------- profile handlers ----------
    def _on_profile_changed(self, _index: int) -> None:
        pid = self.profile_combo.currentData()
        if pid:
            self._load_profile(pid)

    def _new_profile(self) -> None:
        name, ok = QInputDialog.getText(self, "New Profile", "Profile name:")
        if not ok or not name.strip():
            return
        prof = self.db.create_profile(name.strip(), make_active=True)
        self._refresh_profiles(select_active=True)
        # select the new one
        idx = self.profile_combo.findData(prof.id)
        if idx >= 0:
            self.profile_combo.setCurrentIndex(idx)
        self.status.showMessage(f"Created profile '{prof.name}'", 3000)

    def _rename_profile(self) -> None:
        if not self.current_profile:
            return
        name, ok = QInputDialog.getText(self, "Rename Profile", "New name:", text=self.current_profile.name)
        if not ok or not name.strip():
            return
        self.db.rename_profile(self.current_profile.id, name.strip())
        self._refresh_profiles(select_active=True)
        self.status.showMessage("Profile renamed", 3000)

    def _duplicate_profile(self) -> None:
        if not self.current_profile:
            return
        name, ok = QInputDialog.getText(
            self, "Duplicate Profile", "Name for copy:", text=f"{self.current_profile.name} Copy"
        )
        if not ok or not name.strip():
            return
        prof = self.db.duplicate_profile(self.current_profile.id, name.strip())
        self._refresh_profiles(select_active=True)
        idx = self.profile_combo.findData(prof.id)
        if idx >= 0:
            self.profile_combo.setCurrentIndex(idx)
        self.status.showMessage(f"Duplicated profile as '{prof.name}'", 3000)

    def _delete_profile(self) -> None:
        if not self.current_profile:
            return
        if len(self.db.list_profiles()) <= 1:
            QMessageBox.information(self, "Profiles", "Cannot delete the last remaining profile.")
            return
        res = QMessageBox.question(self, "Delete Profile", f"Delete profile '{self.current_profile.name}'? This cannot be undone.")
        if res != QMessageBox.StandardButton.Yes:
            return
        self.db.delete_profile(self.current_profile.id)
        self._refresh_profiles(select_active=True)
        self.status.showMessage("Profile deleted", 3000)

    # ---------- page handlers ----------
    def _on_page_changed(self, _index: int) -> None:
        pid = self.page_combo.currentData()
        if pid:
            self._load_page(pid)

    def _add_page(self) -> None:
        if not self.current_profile:
            return
        name, ok = QInputDialog.getText(self, "Add Page", "Page name:")
        if not ok or not name.strip():
            return
        page = self.db.create_page(self.current_profile.id, name.strip())
        self._refresh_pages(select_page_id=page.id)
        self.status.showMessage(f"Added page '{page.name}'", 3000)

    def _rename_page(self) -> None:
        if not self.current_page:
            return
        name, ok = QInputDialog.getText(self, "Rename Page", "New name:", text=self.current_page.name)
        if not ok or not name.strip():
            return
        self.db.rename_page(self.current_page.id, name.strip())
        self._refresh_pages(select_page_id=self.current_page.id)
        self.status.showMessage("Page renamed", 3000)

    def _delete_page(self) -> None:
        if not self.current_profile or not self.current_page:
            return
        try:
            # check count
            if len(self.db.list_pages(self.current_profile.id)) <= 1:
                QMessageBox.information(self, "Pages", "Cannot delete the last remaining page.")
                return
        except Exception:
            pass
        res = QMessageBox.question(self, "Delete Page", f"Delete page '{self.current_page.name}' and its buttons?")
        if res != QMessageBox.StandardButton.Yes:
            return
        try:
            self.db.delete_page(self.current_page.id)
        except ValueError as e:
            QMessageBox.warning(self, "Pages", str(e))
            return
        self._refresh_pages()
        self.status.showMessage("Page deleted", 3000)

    # ---------- button handlers ----------
    def _add_button(self, position: int | None = None) -> None:
        if not self.current_page:
            return
        dlg = ButtonEditorDialog(self, self.registry, None)
        if dlg.exec() != dlg.DialogCode.Accepted:
            return
        btn = dlg.result_button(None)
        if position is None:
            # append at end
            pos_row = max([b.position for b in self.current_page.buttons], default=-1)
            btn.position = pos_row + 1
        else:
            btn.position = position
        # If position occupied, append to end to avoid silent overwrite.
        occupied = {b.position for b in self.current_page.buttons}
        if btn.position in occupied:
            btn.position = max(occupied, default=-1) + 1
        self.db.create_button(self.current_page.id, btn)
        self._load_page(self.current_page.id)
        self.status.showMessage(f"Added button '{btn.title}'", 3000)

    def _edit_button(self, button_id: str) -> None:
        if not self.current_page:
            return
        btn = next((b for b in self.current_page.buttons if b.id == button_id), None)
        if not btn:
            return
        # work on a copy-like object (dataclass) to avoid mutating before save
        original = ButtonModel(**{**btn.__dict__, "action": btn.action})
        dlg = ButtonEditorDialog(self, self.registry, original)
        if dlg.exec() != dlg.DialogCode.Accepted:
            return
        updated = dlg.result_button(original)
        self.db.update_button(updated)
        self._load_page(self.current_page.id)
        self.status.showMessage(f"Updated button '{updated.title}'", 3000)

    def _delete_button(self, button_id: str) -> None:
        if not self.current_page:
            return
        btn = next((b for b in self.current_page.buttons if b.id == button_id), None)
        if not btn:
            return
        res = QMessageBox.question(self, "Delete Button", f"Delete button '{btn.title}'?")
        if res != QMessageBox.StandardButton.Yes:
            return
        self.db.delete_button(button_id)
        self._load_page(self.current_page.id)
        self.status.showMessage("Button deleted", 3000)

    def _move_button(self, button_id: str, new_position: int) -> None:
        if not self.current_page:
            return
        self.db.move_button(self.current_page.id, button_id, new_position)
        self._load_page(self.current_page.id)

    def _on_button_triggered(self, button_id: str) -> None:
        if not self.current_page or not self.current_profile:
            return
        btn = next((b for b in self.current_page.buttons if b.id == button_id), None)
        if not btn:
            return
        if not btn.action:
            self.status.showMessage(f"'{btn.title}' has no action configured.", 3000)
            return
        ctx = ActionContext(
            profile_id=self.current_profile.id,
            page_id=self.current_page.id,
            button_id=btn.id,
            variables={},
        )
        self.status.showMessage(f"Running: {btn.title}…")
        # Centralized async execution (GUI does NOT execute action logic directly).
        self.manager.submit(btn.action, ctx)

    @Slot(object)
    def _on_action_finished(self, result: ExecutionResult) -> None:
        if not isinstance(result, ExecutionResult):
            return
        if result.ok:
            self.status.showMessage(result.message, 5000)
        else:
            self.status.showMessage(f"Error: {result.message}", 8000)
            # Non-modal-ish info via status; also log. Avoid spamming dialogs for common errors.
            log.warning("Action error shown to user: %s", result.message)

    # ---------- import/export ----------
    def _export_profile(self) -> None:
        if not self.current_profile:
            return
        default_name = f"{self.current_profile.name}.roomdeck.json".replace("/", "-")
        path_str, _ = QFileDialog.getSaveFileName(self, "Export Profile", str(Path.home() / default_name), "RoomDeck Profile (*.json);;All files (*)")
        if not path_str:
            return
        path = Path(path_str)
        if path.exists():
            res = QMessageBox.question(self, "Overwrite file?", f"'{path}' already exists. Overwrite the export file?")
            if res != QMessageBox.StandardButton.Yes:
                return
        data = self.db.export_profile(self.current_profile.id)
        try:
            write_json(path, data)
        except Exception as e:
            QMessageBox.critical(self, "Export failed", str(e))
            return
        self.status.showMessage(f"Exported profile to {path}", 5000)

    def _import_profile(self) -> None:
        path_str, _ = QFileDialog.getOpenFileName(self, "Import Profile", str(Path.home()), "RoomDeck Profile (*.json);;All files (*)")
        if not path_str:
            return
        path = Path(path_str)
        try:
            data = read_json(path)
            prof = self.db.import_profile(data, make_active=False)
        except Exception as e:
            QMessageBox.critical(self, "Import failed", str(e))
            return
        # Never overwrites; imported as new profile. Ask to switch.
        self._refresh_profiles(select_active=False)
        res = QMessageBox.question(self, "Profile imported", f"Imported '{prof.name}' as a new profile. Switch to it now?")
        if res == QMessageBox.StandardButton.Yes:
            self.db.set_active_profile(prof.id)
            self._refresh_profiles(select_active=True)
        self.status.showMessage(f"Imported profile '{prof.name}'", 5000)

    # ---------- theme ----------
    def _apply_theme(self, theme: str) -> None:
        if theme == "light":
            self.setStyleSheet(
                """
                QMainWindow, QWidget { background: #f2f2f2; color: #1a1a1a; }
                QToolBar { background: #e6e6e6; border-bottom: 1px solid #bbb; spacing: 6px; }
                QComboBox, QLineEdit, QPlainTextEdit { background: #ffffff; color: #1a1a1a; border: 1px solid #aaa; padding: 4px; }
                QPushButton { background: #e0e0e0; color: #1a1a1a; border: 1px solid #999; padding: 5px 8px; border-radius: 3px; }
                QPushButton:hover { background: #d5d5d5; }
                QStatusBar { background: #e6e6e6; }
                QMenuBar { background: #e6e6e6; }
                QMenuBar::item:selected { background: #d0d0d0; }
                """
            )
        else:
            self.setStyleSheet(
                """
                QMainWindow, QWidget { background: #1f1f1f; color: #e6e6e6; }
                QToolBar { background: #2a2a2a; border-bottom: 1px solid #444; spacing: 6px; padding: 4px; }
                QComboBox, QLineEdit, QPlainTextEdit { background: #2d2d2d; color: #eaeaea; border: 1px solid #555; padding: 4px; }
                QPushButton { background: #3a3a3a; color: #f0f0f0; border: 1px solid #666; padding: 5px 8px; border-radius: 3px; }
                QPushButton:hover { background: #454545; }
                QStatusBar { background: #2a2a2a; color: #ddd; }
                QMenuBar { background: #2a2a2a; color: #eee; }
                QMenuBar::item:selected { background: #3a3a3a; }
                QMenu { background: #2a2a2a; color: #eee; border: 1px solid #555; }
                QMenu::item:selected { background: #444; }
                """
            )
        self.status.showMessage(f"Theme: {theme}", 2000)

    def closeEvent(self, event) -> None:  # type: ignore[override]
        try:
            self.manager.shutdown()
        except Exception:
            pass
        try:
            self.db.close()
        except Exception:
            pass
        super().closeEvent(event)
