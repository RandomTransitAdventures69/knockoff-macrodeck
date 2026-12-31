from __future__ import annotations

import unittest

from roomdeck.actions.base import Action, ActionContext
from roomdeck.core.action_manager import ActionManager
from roomdeck.core.action_registry import ActionRegistry
from roomdeck.core.models import ActionSpec


class EchoAction(Action):
    type_id = "test.echo"
    name = "Echo"
    fields = [{"key": "text", "label": "Text", "type": "text", "required": True}]

    def execute(self, params, context: ActionContext) -> str:
        return f"echo:{params['text']}"


class BoomAction(Action):
    type_id = "test.boom"
    name = "Boom"

    def execute(self, params, context: ActionContext) -> str:
        raise RuntimeError("kaboom")


def make_manager() -> ActionManager:
    reg = ActionRegistry()
    reg.register_many([EchoAction(), BoomAction()])
    return ActionManager(reg)


class TestActionManager(unittest.TestCase):
    def test_execute_success(self):
        mgr = make_manager()
        res = mgr.execute(ActionSpec(type_id="test.echo", params={"text": "hi"}))
        self.assertTrue(res.ok)
        self.assertIn("echo:hi", res.message)

    def test_validate_missing_required(self):
        mgr = make_manager()
        res = mgr.execute(ActionSpec(type_id="test.echo", params={"text": ""}))
        self.assertFalse(res.ok)
        self.assertIn("Missing required field", res.message)

    def test_unknown_action(self):
        mgr = make_manager()
        res = mgr.execute(ActionSpec(type_id="nope", params={}))
        self.assertFalse(res.ok)
        self.assertIn("Unknown action type", res.message)

    def test_exception_is_captured(self):
        mgr = make_manager()
        res = mgr.execute(ActionSpec(type_id="test.boom", params={}))
        self.assertFalse(res.ok)
        self.assertIn("kaboom", res.message)

    def test_submit_async_returns_future_result(self):
        mgr = make_manager()
        fut = mgr.submit(ActionSpec(type_id="test.echo", params={"text": "async"}))
        res = fut.result(timeout=2)
        self.assertTrue(res.ok)
        self.assertIn("echo:async", res.message)


if __name__ == "__main__":
    unittest.main()
