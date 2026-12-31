from __future__ import annotations

import os
import platform
import shutil
import sys
from pathlib import Path


def is_linux() -> bool:
    return sys.platform.startswith("linux")


def is_windows() -> bool:
    return sys.platform.startswith("win")


def is_macos() -> bool:
    return sys.platform == "darwin"


def platform_name() -> str:
    return platform.system()


def data_dir() -> Path:
    if is_windows():
        base = os.environ.get("APPDATA") or str(Path.home() / "AppData" / "Roaming")
        return Path(base) / "RoomDeck"
    if is_macos():
        return Path.home() / "Library" / "Application Support" / "RoomDeck"
    xdg = os.environ.get("XDG_DATA_HOME")
    base = Path(xdg) if xdg else Path.home() / ".local" / "share"
    return base / "roomdeck"


def config_dir() -> Path:
    if is_windows():
        base = os.environ.get("APPDATA") or str(Path.home() / "AppData" / "Roaming")
        return Path(base) / "RoomDeck"
    if is_macos():
        return Path.home() / "Library" / "Application Support" / "RoomDeck"
    xdg = os.environ.get("XDG_CONFIG_HOME")
    base = Path(xdg) if xdg else Path.home() / ".config"
    return base / "roomdeck"


def which(cmd: str) -> str | None:
    return shutil.which(cmd)
