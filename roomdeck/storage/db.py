from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

from roomdeck.core.models import ActionSpec, ButtonModel, PageModel, ProfileModel, new_id

SCHEMA_VERSION = 1


class Database:
    def __init__(self, path: Path) -> None:
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(self.path))
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON")
        self._init_schema()

    def close(self) -> None:
        self.conn.close()

    def _init_schema(self) -> None:
        cur = self.conn.cursor()
        cur.execute("CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS profiles (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                is_active INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS pages (
                id TEXT PRIMARY KEY,
                profile_id TEXT NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
                name TEXT NOT NULL,
                position INTEGER NOT NULL DEFAULT 0,
                rows INTEGER NOT NULL DEFAULT 3,
                cols INTEGER NOT NULL DEFAULT 5
            )
            """
        )
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS buttons (
                id TEXT PRIMARY KEY,
                page_id TEXT NOT NULL REFERENCES pages(id) ON DELETE CASCADE,
                title TEXT NOT NULL,
                icon TEXT NOT NULL DEFAULT '',
                color TEXT NOT NULL DEFAULT '#3a3a3a',
                text_color TEXT NOT NULL DEFAULT '#ffffff',
                position INTEGER NOT NULL DEFAULT 0,
                action_json TEXT
            )
            """
        )
        self.conn.commit()
        self._set_meta("schema_version", str(SCHEMA_VERSION))
        self._ensure_default_profile()

    def _set_meta(self, key: str, value: str) -> None:
        self.conn.execute(
            "INSERT INTO meta(key, value) VALUES(?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (key, value),
        )
        self.conn.commit()

    # ---------- profiles ----------
    def list_profiles(self) -> list[ProfileModel]:
        rows = self.conn.execute("SELECT id, name, is_active FROM profiles ORDER BY created_at ASC").fetchall()
        profiles: list[ProfileModel] = []
        for r in rows:
            profiles.append(ProfileModel(id=r["id"], name=r["name"], is_active=bool(r["is_active"]), pages=[]))
        return profiles

    def get_profile(self, profile_id: str) -> ProfileModel | None:
        r = self.conn.execute("SELECT id, name, is_active FROM profiles WHERE id=?", (profile_id,)).fetchone()
        if not r:
            return None
        profile = ProfileModel(id=r["id"], name=r["name"], is_active=bool(r["is_active"]))
        profile.pages = self.list_pages(profile.id)
        return profile

    def get_active_profile(self) -> ProfileModel | None:
        r = self.conn.execute("SELECT id FROM profiles WHERE is_active=1 ORDER BY created_at ASC LIMIT 1").fetchone()
        if r:
            return self.get_profile(r["id"])
        # fallback to first
        r2 = self.conn.execute("SELECT id FROM profiles ORDER BY created_at ASC LIMIT 1").fetchone()
        if not r2:
            return None
        self.set_active_profile(r2["id"])
        return self.get_profile(r2["id"])

    def create_profile(self, name: str, make_active: bool = False) -> ProfileModel:
        profile = ProfileModel(id=new_id("prof"), name=name, is_active=False)
        self.conn.execute("INSERT INTO profiles(id, name, is_active) VALUES(?, ?, 0)", (profile.id, profile.name))
        # default page
        page = PageModel(id=new_id("page"), profile_id=profile.id, name="Main", position=0, rows=3, cols=5)
        self.conn.execute(
            "INSERT INTO pages(id, profile_id, name, position, rows, cols) VALUES(?, ?, ?, ?, ?, ?)",
            (page.id, page.profile_id, page.name, page.position, page.rows, page.cols),
        )
        self.conn.commit()
        if make_active:
            self.set_active_profile(profile.id)
        return self.get_profile(profile.id)  # type: ignore[return-value]

    def rename_profile(self, profile_id: str, name: str) -> None:
        self.conn.execute("UPDATE profiles SET name=? WHERE id=?", (name, profile_id))
        self.conn.commit()

    def delete_profile(self, profile_id: str) -> None:
        # Never delete last profile.
        count = self.conn.execute("SELECT COUNT(*) AS c FROM profiles").fetchone()["c"]
        if count <= 1:
            raise ValueError("Cannot delete the last remaining profile.")
        was_active = self.conn.execute("SELECT is_active FROM profiles WHERE id=?", (profile_id,)).fetchone()
        self.conn.execute("DELETE FROM profiles WHERE id=?", (profile_id,))
        self.conn.commit()
        if was_active and was_active["is_active"]:
            row = self.conn.execute("SELECT id FROM profiles ORDER BY created_at ASC LIMIT 1").fetchone()
            if row:
                self.set_active_profile(row["id"])

    def set_active_profile(self, profile_id: str) -> None:
        self.conn.execute("UPDATE profiles SET is_active=0")
        self.conn.execute("UPDATE profiles SET is_active=1 WHERE id=?", (profile_id,))
        self.conn.commit()

    def duplicate_profile(self, profile_id: str, new_name: str) -> ProfileModel:
        src = self.get_profile(profile_id)
        if not src:
            raise ValueError("Profile not found")
        return self.insert_profile_from_model(src, new_name=new_name, make_active=False)

    def insert_profile_from_model(self, profile: ProfileModel, new_name: str | None = None, make_active: bool = False) -> ProfileModel:
        # Always inserts as a NEW profile (never overwrite). Used for duplicate/import.
        new_profile_id = new_id("prof")
        name = new_name or profile.name
        # ensure unique-ish name if exact collision
        name = self._unique_profile_name(name)
        self.conn.execute(
            "INSERT INTO profiles(id, name, is_active) VALUES(?, ?, 0)",
            (new_profile_id, name),
        )
        for p_idx, page in enumerate(sorted(profile.pages, key=lambda p: p.position)):
            new_page_id = new_id("page")
            self.conn.execute(
                "INSERT INTO pages(id, profile_id, name, position, rows, cols) VALUES(?, ?, ?, ?, ?, ?)",
                (new_page_id, new_profile_id, page.name, p_idx, page.rows, page.cols),
            )
            for b_idx, btn in enumerate(sorted(page.buttons, key=lambda b: b.position)):
                self.conn.execute(
                    """
                    INSERT INTO buttons(id, page_id, title, icon, color, text_color, position, action_json)
                    VALUES(?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        new_id("btn"),
                        new_page_id,
                        btn.title,
                        btn.icon,
                        btn.color,
                        btn.text_color,
                        b_idx,
                        json.dumps(btn.action.to_dict()) if btn.action else None,
                    ),
                )
        self.conn.commit()
        if make_active:
            self.set_active_profile(new_profile_id)
        return self.get_profile(new_profile_id)  # type: ignore[return-value]

    def _unique_profile_name(self, name: str) -> str:
        existing = {p.name for p in self.list_profiles()}
        if name not in existing:
            return name
        n = 2
        while True:
            candidate = f"{name} ({n})"
            if candidate not in existing:
                return candidate
            n += 1

    def _ensure_default_profile(self) -> None:
        row = self.conn.execute("SELECT COUNT(*) AS c FROM profiles").fetchone()
        if row["c"] > 0:
            return
        profile = self.create_profile("Default", make_active=True)
        # Seed with a helpful starter button.
        page = profile.pages[0]
        self.create_button(
            page.id,
            ButtonModel(
                id=new_id("btn"),
                page_id=page.id,
                title="Say Hello",
                icon="",
                color="#2f6f4e",
                text_color="#ffffff",
                position=0,
                action=ActionSpec(type_id="system.run_command", params={"command": "echo Hello from RoomDeck", "shell": True}),
            ),
        )

    # ---------- pages ----------
    def list_pages(self, profile_id: str) -> list[PageModel]:
        rows = self.conn.execute(
            "SELECT id, profile_id, name, position, rows, cols FROM pages WHERE profile_id=? ORDER BY position ASC",
            (profile_id,),
        ).fetchall()
        pages: list[PageModel] = []
        for r in rows:
            page = PageModel(
                id=r["id"],
                profile_id=r["profile_id"],
                name=r["name"],
                position=r["position"],
                rows=r["rows"],
                cols=r["cols"],
                buttons=self.list_buttons(r["id"]),
            )
            pages.append(page)
        return pages

    def create_page(self, profile_id: str, name: str, rows: int = 3, cols: int = 5) -> PageModel:
        pos_row = self.conn.execute("SELECT COALESCE(MAX(position), -1) AS m FROM pages WHERE profile_id=?", (profile_id,)).fetchone()
        pos = int(pos_row["m"]) + 1
        page_id = new_id("page")
        self.conn.execute(
            "INSERT INTO pages(id, profile_id, name, position, rows, cols) VALUES(?, ?, ?, ?, ?, ?)",
            (page_id, profile_id, name, pos, rows, cols),
        )
        self.conn.commit()
        return PageModel(id=page_id, profile_id=profile_id, name=name, position=pos, rows=rows, cols=cols, buttons=[])

    def rename_page(self, page_id: str, name: str) -> None:
        self.conn.execute("UPDATE pages SET name=? WHERE id=?", (name, page_id))
        self.conn.commit()

    def delete_page(self, page_id: str) -> None:
        row = self.conn.execute("SELECT profile_id FROM pages WHERE id=?", (page_id,)).fetchone()
        if not row:
            return
        profile_id = row["profile_id"]
        count = self.conn.execute("SELECT COUNT(*) AS c FROM pages WHERE profile_id=?", (profile_id,)).fetchone()["c"]
        if count <= 1:
            raise ValueError("Cannot delete the last remaining page.")
        self.conn.execute("DELETE FROM pages WHERE id=?", (page_id,))
        self.conn.commit()
        self._reindex_pages(profile_id)

    def _reindex_pages(self, profile_id: str) -> None:
        rows = self.conn.execute("SELECT id FROM pages WHERE profile_id=? ORDER BY position ASC", (profile_id,)).fetchall()
        for i, r in enumerate(rows):
            self.conn.execute("UPDATE pages SET position=? WHERE id=?", (i, r["id"]))
        self.conn.commit()

    # ---------- buttons ----------
    def list_buttons(self, page_id: str) -> list[ButtonModel]:
        rows = self.conn.execute(
            "SELECT id, page_id, title, icon, color, text_color, position, action_json FROM buttons WHERE page_id=? ORDER BY position ASC",
            (page_id,),
        ).fetchall()
        out: list[ButtonModel] = []
        for r in rows:
            action = None
            if r["action_json"]:
                try:
                    action = ActionSpec.from_dict(json.loads(r["action_json"]))
                except Exception:
                    action = None
            out.append(
                ButtonModel(
                    id=r["id"],
                    page_id=r["page_id"],
                    title=r["title"],
                    icon=r["icon"] or "",
                    color=r["color"] or "#3a3a3a",
                    text_color=r["text_color"] or "#ffffff",
                    position=r["position"],
                    action=action,
                )
            )
        return out

    def create_button(self, page_id: str, button: ButtonModel) -> ButtonModel:
        if not button.id:
            button.id = new_id("btn")
        button.page_id = page_id
        # position: append if not specified / conflict
        pos_row = self.conn.execute("SELECT COALESCE(MAX(position), -1) AS m FROM buttons WHERE page_id=?", (page_id,)).fetchone()
        if button.position is None:
            button.position = int(pos_row["m"]) + 1
        # if inserting at existing position, push to end for simplicity
        exists = self.conn.execute("SELECT 1 FROM buttons WHERE page_id=? AND position=?", (page_id, button.position)).fetchone()
        if exists:
            button.position = int(pos_row["m"]) + 1
        self.conn.execute(
            """
            INSERT INTO buttons(id, page_id, title, icon, color, text_color, position, action_json)
            VALUES(?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                button.id,
                page_id,
                button.title,
                button.icon,
                button.color,
                button.text_color,
                button.position,
                json.dumps(button.action.to_dict()) if button.action else None,
            ),
        )
        self.conn.commit()
        return button

    def update_button(self, button: ButtonModel) -> None:
        self.conn.execute(
            """
            UPDATE buttons SET title=?, icon=?, color=?, text_color=?, position=?, action_json=?
            WHERE id=?
            """,
            (
                button.title,
                button.icon,
                button.color,
                button.text_color,
                button.position,
                json.dumps(button.action.to_dict()) if button.action else None,
                button.id,
            ),
        )
        self.conn.commit()

    def delete_button(self, button_id: str) -> None:
        row = self.conn.execute("SELECT page_id FROM buttons WHERE id=?", (button_id,)).fetchone()
        self.conn.execute("DELETE FROM buttons WHERE id=?", (button_id,))
        self.conn.commit()
        if row:
            self._reindex_buttons(row["page_id"])

    def move_button(self, page_id: str, button_id: str, new_position: int) -> None:
        # Reorder within a page; new_position is clamped.
        rows = self.conn.execute(
            "SELECT id FROM buttons WHERE page_id=? ORDER BY position ASC", (page_id,)
        ).fetchall()
        ids = [r["id"] for r in rows]
        if button_id not in ids:
            return
        ids.remove(button_id)
        new_position = max(0, min(new_position, len(ids)))
        ids.insert(new_position, button_id)
        for i, bid in enumerate(ids):
            self.conn.execute("UPDATE buttons SET position=? WHERE id=?", (i, bid))
        self.conn.commit()

    def _reindex_buttons(self, page_id: str) -> None:
        rows = self.conn.execute("SELECT id FROM buttons WHERE page_id=? ORDER BY position ASC", (page_id,)).fetchall()
        for i, r in enumerate(rows):
            self.conn.execute("UPDATE buttons SET position=? WHERE id=?", (i, r["id"]))
        self.conn.commit()

    def export_profile(self, profile_id: str) -> dict[str, Any]:
        profile = self.get_profile(profile_id)
        if not profile:
            raise ValueError("Profile not found")
        return {"format": "roomdeck.profile", "version": 1, "profile": profile.to_dict()}

    def import_profile(self, data: dict[str, Any], make_active: bool = False) -> ProfileModel:
        if not isinstance(data, dict) or data.get("format") != "roomdeck.profile":
            raise ValueError("Not a RoomDeck profile export")
        profile_data = data.get("profile")
        if not isinstance(profile_data, dict):
            raise ValueError("Invalid profile data")
        profile = ProfileModel.from_dict(profile_data)
        # Import as a NEW profile (never overwrite existing).
        return self.insert_profile_from_model(profile, new_name=profile.name, make_active=make_active)
