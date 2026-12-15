import concurrent.futures
import json
import os
from pathlib import Path
import sqlite3
import stat
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / ".agents/skills/next-action-ledger/scripts/ledger.py"

class LedgerTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db = Path(self.tmp.name) / "private" / "test.sqlite3"

    def call(self, *args, ok=True, path=None):
        run = subprocess.run([sys.executable, str(SCRIPT), "--db", str(path or self.db), *args],
                             capture_output=True, text=True)
        if not ok:
            self.assertNotEqual(run.returncode, 0)
            return run.stderr
        self.assertEqual(run.returncode, 0, run.stderr)
        return json.loads(run.stdout)

    def test_capture_fresh_process_and_closed_status(self):
        self.assertEqual(self.call("list"), [])
        self.assertFalse(self.db.exists())
        out = self.call("capture", "Label seed trays", "--project", "Garden", "--due", "2026-12-10")
        self.assertTrue(out["created"])
        item = out["action"]
        self.assertEqual(self.call("focus", "--through", "2026-12-10")["due"], [item])
        self.assertEqual(self.call("focus", "--through", "2026-12-09")["due"], [])
        self.assertFalse(self.call("capture", " LABEL  seed trays ", "--project", "garden", "--due", "2026-12-21")["created"])
        self.assertEqual(self.call("show", str(item["id"]))["due"], "2026-12-10")
        self.call("update", str(item["id"]), "--status", "waiting", "--owner", "Someone")
        self.assertEqual(self.call("list", "--status", "waiting")[0]["owner"], "Someone")
        self.call("update", str(item["id"]), "--clear-due")
        self.assertEqual(len(self.call("focus", "--through", "2026-12-10")["undated"]), 1)
        self.call("update", str(item["id"]), "--status", "done")
        self.assertEqual(self.call("list"), [])
        self.assertTrue(self.call("capture", "Label seed trays", "--project", "Garden")["created"])

    def test_projects_and_invalid_inputs(self):
        self.call("project", "Garden")
        self.assertEqual(len(self.call("projects")), 1)
        self.call("capture", "Label seed trays", "--due", "2026-02-30", ok=False)
        self.call("update", "999", "--status", "done", ok=False)
        self.assertEqual(self.call("list"), [])
        self.assertEqual(stat.S_IMODE(os.stat(self.db).st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(os.stat(self.db.parent).st_mode), 0o700)
        with sqlite3.connect(self.db) as conn:
            self.assertEqual(conn.execute("PRAGMA integrity_check").fetchone()[0], "ok")

    def test_concurrent_capture_and_db_isolation(self):
        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(lambda _: self.call("capture", "Make a sign"), range(8)))
        self.assertEqual(sum(x["created"] for x in results), 1)
        self.assertEqual(len(self.call("list")), 1)
        self.assertEqual(self.call("list", path=self.db.with_name("other.sqlite3")), [])

    def test_edit_title_and_clear_owner_without_losing_id(self):
        original = self.call("capture", "Fix typo", "--owner", "Casey", "--due", "2026-12-10")["action"]
        action_id = str(original["id"])
        corrected = self.call("update", action_id, "--title", "Fixed title", "--clear-owner")
        self.assertEqual(corrected["id"], original["id"])
        self.assertEqual(corrected["title"], "Fixed title")
        self.assertIsNone(corrected["owner"])
        self.assertEqual(corrected["due"], original["due"])
        self.assertFalse(self.call("capture", "FIXED TITLE")["created"])
        self.call("update", action_id, "--owner", "Casey", "--clear-owner", ok=False)

    def test_duplicate_rename_and_reopen_are_clear(self):
        a = self.call("capture", "First action")["action"]
        b = self.call("capture", "Second action")["action"]
        self.call("update", str(a["id"]), "--title", "SECOND ACTION", ok=False)
        self.call("update", str(a["id"]), "--status", "done")
        self.call("update", str(a["id"]), "--title", "SECOND ACTION")
        self.call("update", str(a["id"]), "--status", "next", ok=False)
        self.assertEqual(self.call("show", str(a["id"]))["status"], "done")
        self.assertEqual(self.call("show", str(b["id"]))["status"], "next")

    def test_init_reports_path_and_reads_stay_read_only(self):
        self.assertEqual(self.call("list"), [])
        self.assertFalse(self.db.exists())
        self.assertEqual(self.call("init")["db"], str(self.db.resolve()))
        before = self.db.read_bytes()
        self.call("focus", "--through", "2026-12-10")
        self.assertEqual(self.db.read_bytes(), before)
        self.assertEqual(list(self.db.parent.iterdir()), [self.db])

    def test_versioned_database_refused_without_data_change(self):
        self.call("init")
        with sqlite3.connect(self.db) as db:
            db.execute("PRAGMA user_version=1")
        before = self.db.read_bytes()
        self.call("list", ok=False)
        self.call("capture", "Do not write", ok=False)
        self.assertEqual(self.db.read_bytes(), before)

    def test_normal_unicode_and_whitespace_preserved(self):
        saved = self.call("capture", "  École   workshop  ")["action"]
        self.assertEqual(saved["title"], "École workshop")
        self.assertFalse(self.call("capture", "ÉCOLE WORKSHOP")["created"])

if __name__ == "__main__":
    unittest.main()
