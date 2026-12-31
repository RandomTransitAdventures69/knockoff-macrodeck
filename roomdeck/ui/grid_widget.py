from __future__ import annotations

from PySide6.QtCore import QMimeData, QPoint, Qt, Signal
from PySide6.QtGui import QColor, QDrag, QIcon, QPixmap
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMenu,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from roomdeck.core.models import ButtonModel


class DeckButton(QPushButton):
    triggered = Signal(str)  # button_id
    edit_requested = Signal(str)
    delete_requested = Signal(str)
    move_requested = Signal(str, int)  # button_id, target_position

    def __init__(self, model: ButtonModel, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.model = model
        self.setAcceptDrops(True)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setMinimumSize(110, 90)
        self._drag_start: QPoint | None = None
        self._apply_model()
        self.clicked.connect(lambda: self.triggered.emit(self.model.id))

    def _apply_model(self) -> None:
        self.setText(self.model.title or "(empty)")
        self.setToolTip(self._tooltip())
        # Icon
        if self.model.icon:
            icon = QIcon(self.model.icon)
            if not icon.isNull():
                self.setIcon(icon)
                self.setIconSize(self.size() * 0.35)
        else:
            self.setIcon(QIcon())
        self._apply_style()

    def _tooltip(self) -> str:
        parts = [self.model.title]
        if self.model.action:
            parts.append(f"Action: {self.model.action.label or self.model.action.type_id}")
        else:
            parts.append("No action assigned")
        parts.append("Right-click to edit")
        return "\n".join(parts)

    def _apply_style(self) -> None:
        bg = self.model.color or "#3a3a3a"
        fg = self.model.text_color or "#ffffff"
        # Basic square, Stream-Deck-like button.
        self.setStyleSheet(
            f"""
            QPushButton {{
                background-color: {bg};
                color: {fg};
                border: 2px solid #1a1a1a;
                border-radius: 4px;
                padding: 8px;
                font-weight: 600;
            }}
            QPushButton:hover {{
                border-color: #8a8a8a;
            }}
            QPushButton:pressed {{
                background-color: {self._shade(bg, 0.8)};
                border-color: #c0c0c0;
            }}
            """
        )

    @staticmethod
    def _shade(hex_color: str, factor: float) -> str:
        c = QColor(hex_color)
        if not c.isValid():
            return hex_color
        return QColor(
            max(0, min(255, int(c.red() * factor))),
            max(0, min(255, int(c.green() * factor))),
            max(0, min(255, int(c.blue() * factor))),
        ).name()

    def contextMenuEvent(self, event) -> None:  # type: ignore[override]
        menu = QMenu(self)
        run_act = menu.addAction("Run")
        edit_act = menu.addAction("Edit…")
        delete_act = menu.addAction("Delete")
        chosen = menu.exec(event.globalPos())
        if chosen == run_act:
            self.triggered.emit(self.model.id)
        elif chosen == edit_act:
            self.edit_requested.emit(self.model.id)
        elif chosen == delete_act:
            self.delete_requested.emit(self.model.id)

    def mousePressEvent(self, event) -> None:  # type: ignore[override]
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_start = event.position().toPoint()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:  # type: ignore[override]
        if not (event.buttons() & Qt.MouseButton.LeftButton) or self._drag_start is None:
            return
        if (event.position().toPoint() - self._drag_start).manhattanLength() < 20:
            return
        drag = QDrag(self)
        mime = QMimeData()
        mime.setData("application/x-roomdeck-button-id", self.model.id.encode("utf-8"))
        drag.setMimeData(mime)
        pix = self.grab()
        drag.setPixmap(pix.scaled(120, 90, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
        drag.exec(Qt.DropAction.MoveAction)
        self._drag_start = None

    def dragEnterEvent(self, event) -> None:  # type: ignore[override]
        if event.mimeData().hasFormat("application/x-roomdeck-button-id"):
            event.acceptProposedAction()
        else:
            event.ignore()

    def dropEvent(self, event) -> None:  # type: ignore[override]
        if not event.mimeData().hasFormat("application/x-roomdeck-button-id"):
            event.ignore()
            return
        source_id = bytes(event.mimeData().data("application/x-roomdeck-button-id")).decode("utf-8")
        if source_id and source_id != self.model.id:
            self.move_requested.emit(source_id, self.model.position)
            event.acceptProposedAction()
        else:
            event.ignore()


class EmptySlot(QFrame):
    clicked_add = Signal(int)  # position
    drop_button = Signal(str, int)  # button_id, position

    def __init__(self, position: int, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.position = position
        self.setAcceptDrops(True)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setMinimumSize(110, 90)
        self.setFrameShape(QFrame.Shape.StyledPanel)
        self.setStyleSheet(
            """
            QFrame {
                background-color: #2a2a2a;
                border: 1px dashed #555;
                border-radius: 4px;
            }
            QFrame:hover { border-color: #888; }
            """
        )
        lay = QVBoxLayout(self)
        lay.setContentsMargins(4, 4, 4, 4)
        lbl = QLabel("+")
        lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lbl.setStyleSheet("color: #777; font-size: 20px; border: none;")
        lay.addWidget(lbl)

    def mousePressEvent(self, event) -> None:  # type: ignore[override]
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked_add.emit(self.position)
        super().mousePressEvent(event)

    def dragEnterEvent(self, event) -> None:  # type: ignore[override]
        if event.mimeData().hasFormat("application/x-roomdeck-button-id"):
            event.acceptProposedAction()

    def dropEvent(self, event) -> None:  # type: ignore[override]
        if not event.mimeData().hasFormat("application/x-roomdeck-button-id"):
            event.ignore()
            return
        source_id = bytes(event.mimeData().data("application/x-roomdeck-button-id")).decode("utf-8")
        if source_id:
            self.drop_button.emit(source_id, self.position)
            event.acceptProposedAction()


class ButtonGridWidget(QWidget):
    button_triggered = Signal(str)
    button_edit_requested = Signal(str)
    button_delete_requested = Signal(str)
    button_move_requested = Signal(str, int)
    add_requested = Signal(int)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._layout = QGridLayout(self)
        self._layout.setSpacing(8)
        self._layout.setContentsMargins(8, 8, 8, 8)
        self._rows = 3
        self._cols = 5

    def set_grid_size(self, rows: int, cols: int) -> None:
        self._rows = max(1, rows)
        self._cols = max(1, cols)

    def set_buttons(self, buttons: list[ButtonModel], rows: int, cols: int) -> None:
        self.set_grid_size(rows, cols)
        # clear
        while self._layout.count():
            item = self._layout.takeAt(0)
            w = item.widget()
            if w:
                w.deleteLater()

        by_pos = {b.position: b for b in buttons}
        total = self._rows * self._cols
        for i in range(total):
            r = i // self._cols
            c = i % self._cols
            if i in by_pos:
                btn = DeckButton(by_pos[i])
                btn.triggered.connect(self.button_triggered.emit)
                btn.edit_requested.connect(self.button_edit_requested.emit)
                btn.delete_requested.connect(self.button_delete_requested.emit)
                btn.move_requested.connect(self.button_move_requested.emit)
                self._layout.addWidget(btn, r, c)
            else:
                slot = EmptySlot(i)
                slot.clicked_add.connect(self.add_requested.emit)
                slot.drop_button.connect(self.button_move_requested.emit)
                self._layout.addWidget(slot, r, c)

        # Make cells stretch evenly
        for r in range(self._rows):
            self._layout.setRowStretch(r, 1)
        for c in range(self._cols):
            self._layout.setColumnStretch(c, 1)
