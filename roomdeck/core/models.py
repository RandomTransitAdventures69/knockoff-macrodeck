from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any
import uuid


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:10]}"


@dataclass
class ActionSpec:
    type_id: str
    params: dict[str, Any] = field(default_factory=dict)
    label: str = ""  # optional human label override

    def to_dict(self) -> dict[str, Any]:
        return {"type_id": self.type_id, "params": self.params, "label": self.label}

    @staticmethod
    def from_dict(data: dict[str, Any]) -> "ActionSpec":
        return ActionSpec(
            type_id=str(data.get("type_id", "")),
            params=dict(data.get("params") or {}),
            label=str(data.get("label") or ""),
        )


@dataclass
class ButtonModel:
    id: str
    page_id: str
    title: str
    icon: str = ""
    color: str = "#3a3a3a"
    text_color: str = "#ffffff"
    position: int = 0
    action: ActionSpec | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "page_id": self.page_id,
            "title": self.title,
            "icon": self.icon,
            "color": self.color,
            "text_color": self.text_color,
            "position": self.position,
            "action": self.action.to_dict() if self.action else None,
        }

    @staticmethod
    def from_dict(data: dict[str, Any]) -> "ButtonModel":
        action = data.get("action")
        return ButtonModel(
            id=str(data["id"]),
            page_id=str(data["page_id"]),
            title=str(data.get("title", "")),
            icon=str(data.get("icon") or ""),
            color=str(data.get("color") or "#3a3a3a"),
            text_color=str(data.get("text_color") or "#ffffff"),
            position=int(data.get("position") or 0),
            action=ActionSpec.from_dict(action) if isinstance(action, dict) else None,
        )


@dataclass
class PageModel:
    id: str
    profile_id: str
    name: str
    position: int = 0
    rows: int = 3
    cols: int = 5
    buttons: list[ButtonModel] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "profile_id": self.profile_id,
            "name": self.name,
            "position": self.position,
            "rows": self.rows,
            "cols": self.cols,
            "buttons": [b.to_dict() for b in self.buttons],
        }

    @staticmethod
    def from_dict(data: dict[str, Any]) -> "PageModel":
        return PageModel(
            id=str(data["id"]),
            profile_id=str(data["profile_id"]),
            name=str(data.get("name", "Page")),
            position=int(data.get("position") or 0),
            rows=int(data.get("rows") or 3),
            cols=int(data.get("cols") or 5),
            buttons=[ButtonModel.from_dict(b) for b in (data.get("buttons") or [])],
        )


@dataclass
class ProfileModel:
    id: str
    name: str
    pages: list[PageModel] = field(default_factory=list)
    is_active: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "is_active": self.is_active,
            "pages": [p.to_dict() for p in self.pages],
        }

    @staticmethod
    def from_dict(data: dict[str, Any]) -> "ProfileModel":
        return ProfileModel(
            id=str(data["id"]),
            name=str(data.get("name", "Profile")),
            is_active=bool(data.get("is_active")),
            pages=[PageModel.from_dict(p) for p in (data.get("pages") or [])],
        )
