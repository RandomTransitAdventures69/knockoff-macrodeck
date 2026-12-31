from __future__ import annotations

from typing import Dict, Type

from roomdeck.actions.base import Action


class ActionRegistry:
    def __init__(self) -> None:
        self._actions: Dict[str, Action] = {}

    def register(self, action: Action) -> None:
        if action.type_id in self._actions:
            raise ValueError(f"Action type already registered: {action.type_id}")
        self._actions[action.type_id] = action

    def register_many(self, actions: list[Action]) -> None:
        for action in actions:
            # Allow idempotent registration in tests/app reloads by replacing.
            self._actions[action.type_id] = action

    def get(self, type_id: str) -> Action | None:
        return self._actions.get(type_id)

    def list(self) -> list[Action]:
        return [self._actions[k] for k in sorted(self._actions.keys())]

    def type_ids(self) -> list[str]:
        return sorted(self._actions.keys())
