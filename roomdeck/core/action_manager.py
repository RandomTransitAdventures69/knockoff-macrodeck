from __future__ import annotations

import logging
import traceback
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass
from typing import Any, Callable, Optional

from roomdeck.actions.base import Action, ActionContext, ActionError
from roomdeck.core.action_registry import ActionRegistry
from roomdeck.core.models import ActionSpec

log = logging.getLogger(__name__)


@dataclass
class ExecutionResult:
    ok: bool
    message: str
    action_type: str = ""
    button_id: str = ""


class ActionManager:
    """Centralized execution path for all actions.

    The GUI must call into this manager; it must not execute action logic directly.
    """

    def __init__(self, registry: ActionRegistry, max_workers: int = 4) -> None:
        self.registry = registry
        self._executor = ThreadPoolExecutor(max_workers=max_workers, thread_name_prefix="roomdeck-action")
        self._on_start: list[Callable[[ActionSpec, ActionContext], None]] = []
        self._on_finish: list[Callable[[ExecutionResult], None]] = []

    def on_start(self, cb: Callable[[ActionSpec, ActionContext], None]) -> None:
        self._on_start.append(cb)

    def on_finish(self, cb: Callable[[ExecutionResult], None]) -> None:
        self._on_finish.append(cb)

    def _emit_start(self, spec: ActionSpec, ctx: ActionContext) -> None:
        for cb in list(self._on_start):
            try:
                cb(spec, ctx)
            except Exception:
                log.exception("on_start callback failed")

    def _emit_finish(self, result: ExecutionResult) -> None:
        for cb in list(self._on_finish):
            try:
                cb(result)
            except Exception:
                log.exception("on_finish callback failed")

    def resolve(self, spec: ActionSpec) -> Action:
        action = self.registry.get(spec.type_id)
        if not action:
            raise ActionError(f"Unknown action type: {spec.type_id}")
        return action

    def validate(self, spec: ActionSpec) -> None:
        action = self.resolve(spec)
        action.validate(spec.params)

    def execute(self, spec: ActionSpec, context: Optional[ActionContext] = None) -> ExecutionResult:
        """Execute synchronously (used internally / tests)."""
        ctx = context or ActionContext()
        action_type = spec.type_id
        try:
            action = self.resolve(spec)
            action.validate(spec.params)
            ctx.log(f"Executing action: {action.name}")
            message = action.execute(spec.params, ctx)
            result = ExecutionResult(
                ok=True,
                message=message or f"{action.name} completed.",
                action_type=action_type,
                button_id=ctx.button_id,
            )
            log.info("Action succeeded (%s): %s", action_type, result.message)
            return result
        except ActionError as e:
            msg = str(e)
            log.warning("Action failed (%s): %s", action_type, msg)
            return ExecutionResult(ok=False, message=msg, action_type=action_type, button_id=ctx.button_id)
        except Exception as e:
            log.error("Action crashed (%s): %s", action_type, e)
            log.debug("Traceback:\n%s", traceback.format_exc())
            return ExecutionResult(
                ok=False,
                message=f"{action_type} failed: {e}",
                action_type=action_type,
                button_id=ctx.button_id,
            )

    def submit(self, spec: ActionSpec, context: Optional[ActionContext] = None) -> Future[ExecutionResult]:
        """Execute asynchronously; returns a Future. UI should use this."""
        ctx = context or ActionContext()
        self._emit_start(spec, ctx)

        def _run() -> ExecutionResult:
            result = self.execute(spec, ctx)
            self._emit_finish(result)
            return result

        return self._executor.submit(_run)

    def shutdown(self) -> None:
        self._executor.shutdown(wait=False, cancel_futures=False)
