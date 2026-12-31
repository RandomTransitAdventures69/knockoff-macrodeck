from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable


@dataclass
class ActionContext:
    """Runtime context passed to actions. Kept generic so actions don't depend on UI."""

    profile_id: str = ""
    page_id: str = ""
    button_id: str = ""
    variables: dict[str, Any] = field(default_factory=dict)
    log: Callable[[str], None] = lambda _msg: None


class ActionError(Exception):
    pass


class Action:
    """Base class for actions.

    Subclasses must define type_id and name and implement execute().
    """

    type_id: str = "base"
    name: str = "Base Action"
    description: str = ""
    # Simple schema for UI: list of {key, label, type, placeholder, required}
    # type: "text" | "multiline" | "file" | "directory" | "bool"
    fields: list[dict[str, Any]] = []

    def validate(self, params: dict[str, Any]) -> None:
        for f in self.fields:
            if f.get("required") and not str(params.get(f["key"], "")).strip():
                raise ActionError(f"Missing required field: {f.get('label', f['key'])}")

    def execute(self, params: dict[str, Any], context: ActionContext) -> str:
        raise NotImplementedError

    def summary(self, params: dict[str, Any]) -> str:
        return self.name
