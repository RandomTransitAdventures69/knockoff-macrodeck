#!/usr/bin/env python3
"""Direct launcher for RoomDeck (no venv/install required).

Run:
  python3 costerismyfavoriteac8charecter.py

Dependency:
  PySide6 must be installed (e.g. `python3 -m pip install --user PySide6`
  or your distro's PySide6 package).
"""

from __future__ import annotations

import os
import sys


def _main() -> int:
    root = os.path.dirname(os.path.abspath(__file__))
    if root not in sys.path:
        sys.path.insert(0, root)

    try:
        from roomdeck.app import main
    except ModuleNotFoundError as e:
        if e.name == "PySide6" or (e.name and e.name.startswith("PySide6")):
            sys.stderr.write(
                "RoomDeck needs PySide6.\n"
                "Install it with: python3 -m pip install --user PySide6\n"
            )
            return 1
        raise

    return main()


if __name__ == "__main__":
    raise SystemExit(_main())
