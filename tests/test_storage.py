from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from roomdeck.core.models import ActionSpec, ButtonModel
from roomdeck.storage.db import Database


class TestStorage(unittest.TestCase):
    def test_db_creates_default_profile(self):
        with tempfile.TemporaryDirectory() as td:
            db = Database(Path(td) / "t.db")
            try:
                profiles = db.list_profiles()
                self.assertEqual(len(profiles), 1)
                active = db.get_active_profile()
                self.assertIsNotNone(active)
                assert active is not None
                self.assertTrue(active.is_active)
                self.assertGreaterEqual(len(active.pages), 1)
            finally:
                db.close()

    def test_button_crud_and_reorder(self):
        with tempfile.TemporaryDirectory() as td:
            db = Database(Path(td) / "t.db")
            try:
                profile = db.get_active_profile()
                assert profile is not None
                page = profile.pages[0]
                b1 = db.create_button(page.id, ButtonModel(id="", page_id=page.id, title="One", position=10, action=ActionSpec("system.run_command", {"command": "echo 1"})))
                b2 = db.create_button(page.id, ButtonModel(id="", page_id=page.id, title="Two", position=11, action=None))
                buttons = db.list_buttons(page.id)
                ids = [b.id for b in buttons]
                self.assertIn(b1.id, ids)
                self.assertIn(b2.id, ids)

                db.move_button(page.id, b2.id, 0)
                buttons2 = db.list_buttons(page.id)
                self.assertEqual(buttons2[0].id, b2.id)

                b1.title = "One updated"
                db.update_button(b1)
                buttons3 = {b.id: b for b in db.list_buttons(page.id)}
                self.assertEqual(buttons3[b1.id].title, "One updated")
                self.assertIsNotNone(buttons3[b1.id].action)
                assert buttons3[b1.id].action is not None
                self.assertEqual(buttons3[b1.id].action.type_id, "system.run_command")

                db.delete_button(b2.id)
                ids2 = [b.id for b in db.list_buttons(page.id)]
                self.assertNotIn(b2.id, ids2)
            finally:
                db.close()

    def test_profile_duplicate_and_export_import_does_not_overwrite(self):
        with tempfile.TemporaryDirectory() as td:
            db = Database(Path(td) / "t.db")
            try:
                active = db.get_active_profile()
                assert active is not None

                dup = db.duplicate_profile(active.id, "Copy")
                profiles = db.list_profiles()
                self.assertEqual(len(profiles), 2)
                self.assertIn(dup.name, {p.name for p in profiles})

                exported = db.export_profile(active.id)
                imported = db.import_profile(exported, make_active=False)
                profiles2 = db.list_profiles()
                self.assertEqual(len(profiles2), 3)
                self.assertIn(active.name, {p.name for p in profiles2})
                self.assertNotEqual(imported.id, active.id)
                orig = db.get_profile(active.id)
                assert orig is not None
                self.assertEqual(orig.name, active.name)
            finally:
                db.close()


if __name__ == "__main__":
    unittest.main()
