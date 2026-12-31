from __future__ import annotations

from pathlib import Path
from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QIcon
from PySide6.QtWidgets import (
    QCheckBox,
    QColorDialog,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QPlainTextEdit,
    QVBoxLayout,
    QWidget,
)

from roomdeck.core.action_registry import ActionRegistry
from roomdeck.core.models import ActionSpec, ButtonModel


class ButtonEditorDialog(QDialog):
    def __init__(
        self,
        parent: QWidget | None,
        registry: ActionRegistry,
        button: ButtonModel | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Edit Button" if button else "Add Button")
        self.setMinimumWidth(520)
        self.registry = registry
        self._button = button
        self._color = (button.color if button else "#3a3a3a")
        self._text_color = (button.text_color if button else "#ffffff")

        layout = QVBoxLayout(self)
        form = QFormLayout()
        layout.addLayout(form)

        self.title_edit = QLineEdit(button.title if button else "")
        self.title_edit.setPlaceholderText("Button label")
        form.addRow("Label", self.title_edit)

        # Icon
        icon_row = QHBoxLayout()
        self.icon_edit = QLineEdit(button.icon if button else "")
        self.icon_edit.setPlaceholderText("Optional icon path")
        icon_row.addWidget(self.icon_edit)
        browse_icon = QPushButton("Browse…")
        browse_icon.clicked.connect(self._browse_icon)
        icon_row.addWidget(browse_icon)
        form.addRow("Icon", icon_row)

        # Colors
        color_row = QHBoxLayout()
        self.color_btn = QPushButton("Button color")
        self.color_btn.clicked.connect(self._pick_color)
        self.text_color_btn = QPushButton("Text color")
        self.text_color_btn.clicked.connect(self._pick_text_color)
        color_row.addWidget(self.color_btn)
        color_row.addWidget(self.text_color_btn)
        color_row.addStretch(1)
        form.addRow("Colors", color_row)

        # Action type
        self.action_combo = QComboBox()
        self.action_combo.addItem("(No action)", "")
        for action in self.registry.list():
            self.action_combo.addItem(action.name, action.type_id)
        self.action_combo.currentIndexChanged.connect(self._rebuild_action_fields)
        form.addRow("Action", self.action_combo)

        # Action fields container
        self.fields_container = QWidget()
        self.fields_layout = QFormLayout(self.fields_container)
        self.fields_layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(QLabel("Action settings:"))
        layout.addWidget(self.fields_container)

        self._field_widgets: dict[str, QWidget] = {}

        # Preselect action
        if button and button.action:
            idx = self.action_combo.findData(button.action.type_id)
            if idx >= 0:
                self.action_combo.setCurrentIndex(idx)
            else:
                # Unknown action type; keep selection but show warning on save
                pass
        self._rebuild_action_fields()

        # Populate field values
        if button and button.action:
            self._set_field_values(button.action.params)

        self._update_color_buttons()

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self._on_accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _update_color_buttons(self) -> None:
        self.color_btn.setStyleSheet(f"background-color: {self._color}; color: {self._text_color};")
        self.text_color_btn.setStyleSheet(f"background-color: {self._text_color}; color: {self._color};")

    def _pick_color(self) -> None:
        c = QColorDialog.getColor(QColor(self._color), self, "Select button color")
        if c.isValid():
            self._color = c.name()
            self._update_color_buttons()

    def _pick_text_color(self) -> None:
        c = QColorDialog.getColor(QColor(self._text_color), self, "Select text color")
        if c.isValid():
            self._text_color = c.name()
            self._update_color_buttons()

    def _browse_icon(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Select icon", str(Path.home()), "Images (*.png *.jpg *.jpeg *.svg *.bmp);;All files (*)")
        if path:
            self.icon_edit.setText(path)

    def _clear_fields(self) -> None:
        while self.fields_layout.rowCount():
            self.fields_layout.removeRow(0)
        self._field_widgets.clear()

    def _rebuild_action_fields(self) -> None:
        self._clear_fields()
        type_id = self.action_combo.currentData()
        if not type_id:
            self.fields_layout.addRow(QLabel("No action will be assigned."))
            return
        action = self.registry.get(str(type_id))
        if not action:
            self.fields_layout.addRow(QLabel(f"Unknown action type: {type_id}"))
            return
        if not action.fields:
            self.fields_layout.addRow(QLabel("This action has no settings."))
            return
        for f in action.fields:
            key = f["key"]
            label = f.get("label", key)
            ftype = f.get("type", "text")
            placeholder = f.get("placeholder", "")
            widget: QWidget
            if ftype == "multiline":
                w = QPlainTextEdit()
                w.setPlaceholderText(placeholder)
                w.setMaximumHeight(100)
                widget = w
            elif ftype == "bool":
                w = QCheckBox(label)
                widget = w
                self.fields_layout.addRow("", widget)
                self._field_widgets[key] = widget
                continue
            else:
                w = QLineEdit()
                w.setPlaceholderText(placeholder)
                widget = w

            if ftype in ("file", "directory"):
                row = QHBoxLayout()
                row.addWidget(widget)
                browse = QPushButton("Browse…")
                if ftype == "file":
                    browse.clicked.connect(lambda _=False, k=key: self._browse_file(k))
                else:
                    browse.clicked.connect(lambda _=False, k=key: self._browse_dir(k))
                row.addWidget(browse)
                container = QWidget()
                container.setLayout(row)
                self.fields_layout.addRow(label, container)
            else:
                self.fields_layout.addRow(label, widget)
            self._field_widgets[key] = widget

    def _browse_file(self, key: str) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Select file", str(Path.home()))
        if path:
            w = self._field_widgets.get(key)
            if isinstance(w, QLineEdit):
                w.setText(path)

    def _browse_dir(self, key: str) -> None:
        path = QFileDialog.getExistingDirectory(self, "Select directory", str(Path.home()))
        if path:
            w = self._field_widgets.get(key)
            if isinstance(w, QLineEdit):
                w.setText(path)

    def _set_field_values(self, params: dict[str, Any]) -> None:
        for key, widget in self._field_widgets.items():
            if key not in params:
                continue
            val = params[key]
            if isinstance(widget, QPlainTextEdit):
                widget.setPlainText(str(val))
            elif isinstance(widget, QLineEdit):
                widget.setText(str(val))
            elif isinstance(widget, QCheckBox):
                widget.setChecked(bool(val))

    def _collect_params(self) -> dict[str, Any]:
        params: dict[str, Any] = {}
        for key, widget in self._field_widgets.items():
            if isinstance(widget, QPlainTextEdit):
                params[key] = widget.toPlainText().strip()
            elif isinstance(widget, QLineEdit):
                params[key] = widget.text().strip()
            elif isinstance(widget, QCheckBox):
                params[key] = widget.isChecked()
        return params

    def _on_accept(self) -> None:
        title = self.title_edit.text().strip()
        if not title:
            QMessageBox.warning(self, "Validation", "Button label is required.")
            return
        type_id = self.action_combo.currentData()
        if type_id:
            action = self.registry.get(str(type_id))
            if not action:
                QMessageBox.warning(self, "Validation", f"Unknown action type: {type_id}")
                return
            params = self._collect_params()
            try:
                action.validate(params)
            except Exception as e:
                QMessageBox.warning(self, "Validation", str(e))
                return
        self.accept()

    def result_button(self, existing: ButtonModel | None = None) -> ButtonModel:
        title = self.title_edit.text().strip() or "Button"
        type_id = self.action_combo.currentData()
        action_spec = None
        if type_id:
            action = self.registry.get(str(type_id))
            label = action.name if action else str(type_id)
            action_spec = ActionSpec(type_id=str(type_id), params=self._collect_params(), label=label)

        if existing:
            existing.title = title
            existing.icon = self.icon_edit.text().strip()
            existing.color = self._color
            existing.text_color = self._text_color
            existing.action = action_spec
            return existing

        return ButtonModel(
            id="",
            page_id="",
            title=title,
            icon=self.icon_edit.text().strip(),
            color=self._color,
            text_color=self._text_color,
            position=0,
            action=action_spec,
        )
