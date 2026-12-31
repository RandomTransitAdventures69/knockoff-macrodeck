from __future__ import annotations

import os
import shlex
import subprocess
import sys
from pathlib import Path
from typing import Any

from roomdeck.actions.base import Action, ActionContext, ActionError


def _popen(cmd: list[str] | str, shell: bool = False) -> None:
    # Start detached so long-running apps don't block; output not captured (logged at manager level).
    kwargs: dict[str, Any] = {"shell": shell}
    if os.name == "nt":
        CREATE_NO_WINDOW = 0x08000000  # type: ignore[name-defined]
        kwargs["creationflags"] = CREATE_NO_WINDOW
    else:
        kwargs["start_new_session"] = True
    subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **kwargs)


def _open_path(target: str) -> None:
    p = Path(target).expanduser()
    if not p.exists():
        raise ActionError(f"Path does not exist: {p}")
    if sys.platform.startswith("linux"):
        _popen(["xdg-open", str(p)])
    elif sys.platform == "darwin":
        _popen(["open", str(p)])
    elif os.name == "nt":
        os.startfile(str(p))  # type: ignore[attr-defined]
    else:
        raise ActionError(f"Unsupported platform for open: {sys.platform}")


class RunCommandAction(Action):
    type_id = "system.run_command"
    name = "Run Command"
    description = "Run a shell command."
    fields = [
        {"key": "command", "label": "Command", "type": "multiline", "required": True, "placeholder": "e.g. notify-send 'Hello'"},
        {"key": "shell", "label": "Use shell", "type": "bool", "required": False},
        {"key": "cwd", "label": "Working directory", "type": "directory", "required": False, "placeholder": "Optional"},
    ]

    def execute(self, params: dict[str, Any], context: ActionContext) -> str:
        command = str(params.get("command", "")).strip()
        if not command:
            raise ActionError("Command is empty.")
        use_shell = bool(params.get("shell"))
        cwd = str(params.get("cwd") or "").strip() or None
        if use_shell:
            kwargs: dict[str, Any] = {"shell": True, "cwd": cwd}
            if os.name != "nt":
                kwargs["start_new_session"] = True
            subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **kwargs)
        else:
            try:
                args = shlex.split(command)
            except ValueError as e:
                raise ActionError(f"Invalid command: {e}") from e
            if not args:
                raise ActionError("Command is empty.")
            kwargs = {"cwd": cwd}
            if os.name != "nt":
                kwargs["start_new_session"] = True
            subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **kwargs)
        return f"Started command: {command}"


class OpenAppAction(Action):
    type_id = "system.open_app"
    name = "Open Application"
    description = "Launch an application or executable."
    fields = [
        {"key": "app", "label": "Application / executable", "type": "text", "required": True, "placeholder": "e.g. firefox"},
        {"key": "args", "label": "Arguments", "type": "text", "required": False, "placeholder": "Optional arguments"},
    ]

    def execute(self, params: dict[str, Any], context: ActionContext) -> str:
        app = str(params.get("app", "")).strip()
        if not app:
            raise ActionError("Application is empty.")
        args = str(params.get("args") or "").strip()
        cmd = [app] + (shlex.split(args) if args else [])
        try:
            _popen(cmd)
        except FileNotFoundError as e:
            raise ActionError(f"Application not found: {app}") from e
        return f"Launched: {app}"


class RunScriptAction(Action):
    type_id = "system.run_script"
    name = "Run Script"
    description = "Execute a script file."
    fields = [
        {"key": "script", "label": "Script path", "type": "file", "required": True, "placeholder": "/path/to/script.sh"},
        {"key": "args", "label": "Arguments", "type": "text", "required": False},
    ]

    def execute(self, params: dict[str, Any], context: ActionContext) -> str:
        script = str(params.get("script", "")).strip()
        if not script:
            raise ActionError("Script path is empty.")
        p = Path(script).expanduser()
        if not p.exists():
            raise ActionError(f"Script not found: {p}")
        args = str(params.get("args") or "").strip()
        cmd: list[str] | str
        if os.access(p, os.X_OK) and os.name != "nt":
            cmd = [str(p)] + (shlex.split(args) if args else [])
            _popen(cmd)
        else:
            # Fallback: run via shell so shebang-less scripts can work when invoked manually; user can set executable bit.
            # We still avoid guessing interpreters dangerously; use sh/bash only for .sh, else require executable.
            if p.suffix == ".sh":
                cmd = ["bash", str(p)] + (shlex.split(args) if args else [])
                _popen(cmd)
            elif p.suffix == ".py":
                cmd = [sys.executable, str(p)] + (shlex.split(args) if args else [])
                _popen(cmd)
            else:
                raise ActionError(f"Script is not executable: {p}. Make it executable (chmod +x) or use a .sh/.py script.")
        return f"Started script: {p.name}"


class OpenFileAction(Action):
    type_id = "system.open_file"
    name = "Open File / Directory"
    description = "Open a file or directory with the default handler."
    fields = [
        {"key": "path", "label": "Path", "type": "file", "required": True, "placeholder": "/path/to/file-or-folder"},
    ]

    def execute(self, params: dict[str, Any], context: ActionContext) -> str:
        target = str(params.get("path", "")).strip()
        if not target:
            raise ActionError("Path is empty.")
        _open_path(target)
        return f"Opened: {target}"


class OpenUrlAction(Action):
    type_id = "network.open_url"
    name = "Open URL"
    description = "Open a URL in the default browser."
    fields = [
        {"key": "url", "label": "URL", "type": "text", "required": True, "placeholder": "https://example.com"},
    ]

    def execute(self, params: dict[str, Any], context: ActionContext) -> str:
        url = str(params.get("url", "")).strip()
        if not url:
            raise ActionError("URL is empty.")
        if "://" not in url:
            url = "https://" + url
        if sys.platform.startswith("linux"):
            _popen(["xdg-open", url])
        elif sys.platform == "darwin":
            _popen(["open", url])
        elif os.name == "nt":
            os.startfile(url)  # type: ignore[attr-defined]
        else:
            raise ActionError(f"Unsupported platform for URL open: {sys.platform}")
        return f"Opened URL: {url}"


def builtin_actions() -> list[Action]:
    return [RunCommandAction(), OpenAppAction(), RunScriptAction(), OpenFileAction(), OpenUrlAction()]
