"""Интеграционные тесты через HTTP. База каждого теста живёт во временной папке."""

import json
import sqlite3
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPConnection
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urlencode

from bugflow.database import initialize, transaction
from bugflow.server import Handler, create_server

BUG = {
    "title": "Сброс корзины",
    "project_id": 1,
    "steps": "Обновить страницу.",
    "expected": "Две книги",
    "actual": "Корзина пуста",
    "priority": "high",
}
ACCOUNT = {"email": "qa@example.test", "password": "for-tests-only", "name": "Иван Примеров"}
PNG = (
    "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAA"
    "AAC0lEQVR42mP8/x8AAwMCAO+a0c0AAAAASUVORK5CYII="
)


class ServerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.db = Path(cls.tmp.name) / "test.sqlite3"
        cls.server = create_server(cls.db, 0)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.logs = patch.object(Handler, "log_message", lambda *args: None)
        cls.logs.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join()
        cls.logs.stop()
        cls.tmp.cleanup()

    def setUp(self):
        self.cookie = ""
        self.db = Path(self.tmp.name) / (self._testMethodName + ".sqlite3")
        initialize(self.db)
        self.server.db_path = self.db
        self.request("POST", "/api/demo", {})

    def send(self, method, path, body=None, headers=None):
        client = HTTPConnection("127.0.0.1", self.server.server_port, timeout=10)
        default = {"Cookie": self.cookie, "Content-Type": "application/json"}
        raw = json.dumps(body).encode() if isinstance(body, (dict, list)) else body
        try:
            client.request(method, path, raw, {**default, **(headers or {})})
            resp = client.getresponse()
            result = resp.read()
            if "Set-Cookie" in resp.headers:
                self.cookie = resp.headers["Set-Cookie"].split(";")[0]
            if resp.headers.get_content_type() == "application/json":
                result = json.loads(result)
            return resp.status, result
        finally:
            client.close()

    def request(self, method, path, body=None, status=200, **headers):
        code, result = self.send(method, path, body, headers)
        self.assertEqual(code, status, result)
        return result

    def add(self, **fields):
        row = self.request("POST", "/api/bugs", {**BUG, **fields}, 201)
        return "/api/bugs/" + str(row["id"])

    def test_health(self):
        self.assertEqual(self.request("GET", "/api/health")["database"], "sqlite")

    def test_static_files(self):
        for url in (
            "/",
            "/style.css",
            "/app.js",
            "/icons.svg",
            "/mark.svg",
            "/regular.woff",
            "/bold.woff",
        ):
            self.assertTrue(self.request("GET", url))
        self.request("GET", "/data/demo.sqlite3", status=404)

    def test_session_logout(self):
        token = self.cookie
        self.request("POST", "/api/logout", {})
        self.cookie = token
        self.request("GET", "/api/bugs", status=401)
        self.assertIsNone(self.request("GET", "/api/session")["user"])

    def test_user_login_and_password(self):
        self.request("POST", "/api/register", ACCOUNT, 201)
        self.request("POST", "/api/logout", {})
        self.request("POST", "/api/login", {**ACCOUNT, "password": "wrong-test"}, 401)
        data = self.request("POST", "/api/login", ACCOUNT)
        self.assertNotIn("password", data["user"])
        with transaction(self.db) as db:
            stored = db.execute(
                "SELECT password FROM users WHERE email=?", (ACCOUNT["email"],)
            ).fetchone()[0]
            self.assertNotIn(ACCOUNT["password"], stored)

    def test_duplicate_email(self):
        self.request("POST", "/api/register", ACCOUNT, 201)
        self.request("POST", "/api/register", dict(ACCOUNT, email=ACCOUNT["email"].upper()), 409)

    def test_clean_database(self):
        path = self.db.with_name("empty.sqlite3")
        initialize(path, demo=False)
        self.server.db_path = path
        self.request("POST", "/api/demo", {}, 403)
        self.request("POST", "/api/register", ACCOUNT, 201)
        self.assertEqual(self.request("GET", "/api/bugs")["bugs"], [])
        self.request("DELETE", "/api/projects/1", {}, 409)
        self.add()

    def test_initialize_is_idempotent(self):
        url = self.add()
        initialize(self.db)
        self.assertEqual(self.request("GET", url)["title"], BUG["title"])
        self.assertEqual(len(self.request("GET", "/api/bugs")["bugs"]), 13)

    def test_create_and_update(self):
        url = self.add()
        saved = self.request(
            "PATCH", url, {"version": 1, "title": "Исправлено", "status": "review"}
        )
        self.assertEqual(saved["version"], 2)
        b = self.request("GET", url)
        self.assertEqual((b["title"], b["status"], len(b["history"])), ("Исправлено", "review", 3))

    def test_noop_update(self):
        url = self.add()
        b = self.request("PATCH", url, {"version": 1, "status": "new"})
        self.assertEqual(b["version"], 1)

    def test_required_fields(self):
        for key in ("title", "expected", "actual", "steps"):
            with self.subTest(key=key):
                self.request("POST", "/api/bugs", {**BUG, key: "  "}, 422)

    def test_invalid_values(self):
        for key, value in [
            ("priority", []),
            ("status", "waiting"),
            ("title", "t" * 161),
            ("assignee_id", 9999),
            ("project_id", True),
            ("author_id", 1),
        ]:
            with self.subTest(key=key):
                self.request("POST", "/api/bugs", {**BUG, key: value}, 422)

    def test_version_required_and_checked(self):
        url = self.add()
        self.request("PATCH", url, {"status": "closed"}, 422)
        self.request("PATCH", url, {"status": "review", "version": 1})
        self.request("DELETE", url, {"version": 1}, 409)
        self.assertEqual(self.request("GET", url)["status"], "review")

    def test_concurrent_updates(self):
        url = self.add()

        def edit(status):
            return self.send("PATCH", url, {"status": status, "version": 1})[0]

        with ThreadPoolExecutor(max_workers=2) as pool:
            codes = list(pool.map(edit, ["review", "closed"]))
        self.assertEqual(sorted(codes), [200, 409])
        self.assertEqual(len(self.request("GET", url)["history"]), 2)

    def test_unicode_search(self):
        self.add(title="Подсчёт оценок")
        q = urlencode({"q": "ПОДСЧЁТ", "project_id": 1, "priority": "high"})
        self.assertEqual(len(self.request("GET", "/api/bugs?" + q)["bugs"]), 1)

    def test_image_only_in_details(self):
        url = self.add(image=PNG)
        self.assertEqual(self.request("GET", url)["image"], PNG)
        self.assertNotIn("image", self.request("GET", "/api/bugs")["bugs"][0])
        self.request("POST", "/api/bugs", dict(BUG, image="data:image/png;base64,QQ=="), 422)

    def test_comment_and_favorite(self):
        url = self.add()
        self.request("POST", url + "/comments", {"body": "Повторяется"}, 201)
        self.request("PUT", url + "/favorite", {"favorite": True})
        self.request("POST", "/api/register", ACCOUNT, 201)
        other = self.request("GET", url)
        self.assertFalse(other["favorite"])
        self.assertEqual(other["comments"][0]["body"], "Повторяется")

    def test_delete_cascades(self):
        url = self.add()
        self.request("POST", url + "/comments", {"body": "Тест"}, 201)
        self.request("PUT", url + "/favorite", {"favorite": True})
        self.request("DELETE", url, {"version": 1})
        self.request("GET", url, status=404)
        with transaction(self.db) as db:
            self.assertEqual(list(db.execute("PRAGMA foreign_key_check")), [])
            for table in ("comments", "favorites", "history"):
                self.assertIsNone(
                    db.execute(
                        f"SELECT 1 FROM {table} WHERE bug_id=?", (url.split("/")[-1],)
                    ).fetchone()
                )

    def test_project_constraints(self):
        p = self.request("POST", "/api/projects", {"name": "Каталог"}, 201)
        self.request("POST", "/api/projects", {"name": "КАТАЛОГ"}, 409)
        url = "/api/projects/" + str(p["id"])
        self.request("PATCH", url, {"name": "Обновление"})
        self.request("DELETE", url, {})
        self.request("DELETE", "/api/projects/1", {}, 409)

    def test_csv_export(self):
        url = self.add(title="=1+1")
        csv = self.request("GET", "/api/export.csv?id=" + url.split("/")[-1]).decode("utf-8-sig")
        self.assertIn(";'=1+1;", csv)
        self.assertNotIn("BUG-012", csv)

    def test_bad_request(self):
        self.request("POST", "/api/bugs", b"{bad", 400)
        self.request("POST", "/api/bugs", [], 400)
        self.request("POST", "/api/bugs", b"{}", 415, **{"Content-Type": "text/plain"})
        self.request("GET", "/api/bugs", status=403, Origin="http://example.test")

    def test_rollback(self):
        with self.assertRaises(sqlite3.IntegrityError), transaction(self.db, write=True) as db:
            db.execute("UPDATE bugs SET title='temp' WHERE id=1")
            db.execute("UPDATE bugs SET project_id=999 WHERE id=1")
        self.assertNotEqual(self.request("GET", "/api/bugs/1")["title"], "temp")


if __name__ == "__main__":
    unittest.main()
