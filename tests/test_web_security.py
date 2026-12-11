"""Regression checks for request boundaries and evidence backups."""

import http.client
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from contextlib import closing

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "lib"))
from test_repository import export_backup, insert_result, open_database


class RequestTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = subprocess.Popen(
            [sys.executable, str(ROOT / "web/server.py"), "--port", "0"],
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True,
        )
        cls.addClassCleanup(cls.server.stdout.close)
        cls.addClassCleanup(cls.stop_server)
        cls.origin = cls.server.stdout.readline().rsplit(" ", 1)[-1].strip().rstrip("/")
        cls.port = int(cls.origin.rsplit(":", 1)[1])

    @classmethod
    def stop_server(cls):
        cls.server.terminate()
        cls.server.wait(timeout=5)

    def call(self, method, path, headers=(), body=""):
        with closing(http.client.HTTPConnection("127.0.0.1", self.port, timeout=4)) as conn:
            conn.putrequest(method, path, skip_host=any(key == "Host" for key, _ in headers))
            for key, value in headers:
                conn.putheader(key, value)
            conn.endheaders(body.encode())
            response = conn.getresponse()
            response.read()
            return response.status

    def test_local_page_and_unapproved_host(self):
        self.assertEqual(self.call("GET", "/"), 200)
        self.assertEqual(self.call("GET", "/", [("Host", "example.invalid")]), 403)
        self.assertEqual(self.call("GET", "/", [("Host", f"localhost:{self.port}"),
                                                ("Host", "example.invalid")]), 403)

    def test_cross_origin_and_ambiguous_body_are_rejected(self):
        common = [("Content-Type", "application/json"), ("Content-Length", "2")]
        self.assertEqual(self.call("POST", "/api/live", [*common, ("Origin", "https://example.invalid")], "{}"), 403)
        self.assertEqual(self.call("POST", "/api/live", [*common, ("Origin", self.origin),
                                                         ("Content-Length", "2")], "{}"), 400)
        self.assertEqual(self.call("POST", "/api/live", [*common, ("Origin", self.origin),
                                                         ("Transfer-Encoding", "chunked")], "{}"), 400)
        self.assertEqual(self.call("POST", "/api/live", [*common, ("Origin", self.origin),
                                                         ("Origin", self.origin)], "{}"), 403)


class BackupTests(unittest.TestCase):
    def test_private_export_and_bad_import_rollback(self):
        with TemporaryDirectory() as directory:
            folder = Path(directory)
            database = folder / "tests.db"
            backup = folder / "backup.json"
            connection = open_database(database)
            try:
                with connection:
                    insert_result(connection, {"test_type": "ping", "destination": "127.0.0.1", "status": "PASS"})
                self.assertEqual(export_backup(connection, backup), 1)
                original = backup.read_bytes()
                with self.assertRaises(FileExistsError):
                    export_backup(connection, backup)
                self.assertEqual(backup.read_bytes(), original)
            finally:
                connection.close()
            self.assertEqual(database.stat().st_mode & 0o777, 0o600)
            self.assertEqual(backup.stat().st_mode & 0o777, 0o600)
            payload = json.loads(original)
            payload["tests"].append({**payload["tests"][0], "parameters": "invalid json"})
            backup.write_text(json.dumps(payload), encoding="utf-8")
            restored = folder / "restored.db"
            result = subprocess.run(
                [sys.executable, str(ROOT / "lib/test_repository.py"), str(restored),
                 "import", json.dumps({"file": str(backup)})], capture_output=True, text=True,
            )
            self.assertNotEqual(result.returncode, 0)
            with sqlite3.connect(restored) as restored_db:
                self.assertEqual(restored_db.execute("SELECT COUNT(*) FROM test_results").fetchone()[0], 0)
                self.assertEqual(restored_db.execute("PRAGMA quick_check").fetchone()[0], "ok")


if __name__ == "__main__":
    unittest.main()
