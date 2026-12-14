"""Exercise actual localhost HTTP, session restoration and atomic saves."""

import concurrent.futures
import contextlib
import http.client
import io
import ipaddress
import json
import sqlite3
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

import server
from game import session as campaign


class DummyGame:
    def __init__(self):
        self.asking = threading.Event()
        self.release = threading.Event()

    def tick(self, state):
        if state.pop("expires", False):
            state["expired"] = True
            return True
        return False

    def view(self, state, pid, host):
        return {
            "name": state.get(pid),
            "host": host,
            "count": state.get("count", 0),
            "expired": state.get("expired", False),
        }

    def ask(self, snapshot, pid, host, action):
        self.asking.set()
        if not self.release.wait(5):
            raise ValueError("Timed out")
        return snapshot.get(pid)

    def apply(self, state, pid, host, action, reply=None):
        state["count"] = state.get("count", 0) + 1
        if action["op"] == "set":
            state[pid] = action["name"]
            state["expires"] = True
        elif action["op"] == "reject":
            state[pid] = "should not persist"
            raise ValueError("Try again.")
        elif action["op"] in ("say", "generate"):
            return "saw " + str(reply)
        return "ok"


class TestHTTP(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.folder = Path(scratch.name)
        self.dummy = DummyGame()
        override = mock.patch.object(server, "session", self.dummy)
        override.start()
        self.addCleanup(override.stop)
        self.httpd = server.make_server(0, directory=self.folder)
        self.addCleanup(self.httpd.server_close)
        thread = threading.Thread(
            target=self.httpd.serve_forever, args=(0.01,), daemon=True
        )
        thread.start()
        self.addCleanup(self.httpd.shutdown)
        self.port = self.httpd.server_port

    def call(self, action=None, *, path=None, cookie=None, headers=None, expect=200):
        method = "POST" if action is not None else "GET"
        url = path or ("/api/action" if method == "POST" else "/api/state")
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=3)
        fields = {"Content-Type": "application/json", **(headers or {})}
        if cookie:
            fields["Cookie"] = cookie
        body = (
            action
            if isinstance(action, bytes)
            else json.dumps(action)
            if action is not None
            else None
        )
        try:
            conn.request(method, url, body=body, headers=fields)
            response = conn.getresponse()
            data = response.read()
            self.assertEqual(response.status, expect, data[:500])
            body = (
                json.loads(data)
                if response.getheader("Content-Type").startswith("application/json")
                else data
            )
            return body, response.getheader("Set-Cookie", "")
        finally:
            conn.close()

    def test_browser_isolation_and_reopen(self):
        data, header = self.call({"op": "set", "name": "Bran"})
        self.assertTrue(data["host"])
        self.assertIn("HttpOnly", header)
        self.assertIn("SameSite=Strict", header)
        self.assertIn("Max-Age=", header)
        cookie = header.split(";")[0]
        self.assertIsNone(self.call()[0]["name"])
        self.assertEqual(self.call(cookie=cookie)[0]["name"], "Bran")
        self.httpd.store = server.Store(self.folder)
        self.assertEqual(self.call(cookie=cookie)[0]["name"], "Bran")
        (backup,) = (self.folder / "backups").glob("*.sqlite3")
        db = sqlite3.connect(backup)
        try:
            self.assertEqual(db.execute("PRAGMA integrity_check").fetchone(), ("ok",))
            raw = db.execute("SELECT body FROM save").fetchone()[0]
            self.assertIn("Bran", raw)
            self.assertNotIn(cookie.split("=")[1], raw)
        finally:
            db.close()

    def test_failed_action_preserves_timeout_but_rolls_back_spending(self):
        _, header = self.call({"op": "set", "name": "Bran"})
        cookie = header.split(";")[0]
        error, _ = self.call({"op": "reject"}, cookie=cookie, expect=400)
        self.assertEqual(error, {"error": "Try again."})
        self.assertEqual(
            self.call(cookie=cookie)[0],
            {"name": "Bran", "host": True, "count": 1, "expired": True},
        )

    def test_parallel_actions_do_not_lose_updates(self):
        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
            responses = list(
                pool.map(lambda _: self.call({"op": "count"})[0]["count"], range(20))
            )
        self.assertEqual(sorted(responses), list(range(1, 21)))

    def test_slow_model_releases_save_before_waiting(self):
        _, header = self.call({"op": "set", "name": "Bran"})
        cookie = header.split(";")[0]
        with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
            delayed = pool.submit(self.call, {"op": "say"}, cookie=cookie)
            try:
                self.assertTrue(self.dummy.asking.wait(1))
                self.call({"op": "say"}, cookie=cookie, expect=400)
                self.call({"op": "count"})
            finally:
                self.dummy.release.set()
            result = delayed.result(timeout=2)[0]
        self.assertEqual(result["feedback"], "saw Bran")
        self.assertEqual(result["count"], 3)

    def test_private_hosts_and_browser_origins(self):
        for header in [
            {"Origin": "http://elsewhere.invalid"},
            {"Host": "some-site.invalid"},
            {"X-Forwarded-For": "127.0.0.1"},
            {"Sec-Fetch-Site": "same-site"},
        ]:
            self.call({"op": "count"}, headers=header, expect=403)
        self.assertEqual(self.call()[0]["count"], 0)
        self.assertTrue(server.private(ipaddress.ip_address("100.111.0.3")))
        self.assertTrue(server.private("192.168.1.5"))
        self.assertFalse(server.private("203.0.113.5"))
        with mock.patch.object(server.story, "models", return_value=["my-local-chat"]):
            self.assertEqual(
                self.call(path="/api/models")[0], {"models": ["my-local-chat"]}
            )
        # Simulate addresses at accept(), never through a client header.
        accept = self.httpd.get_request
        self.httpd.get_request = lambda: (accept()[0], ("192.168.1.5", 5555))
        self.assertFalse(self.call()[0]["host"])
        self.call(path="/api/models", expect=403)
        self.httpd.get_request = lambda: (accept()[0], ("203.0.113.5", 5555))
        self.call(expect=403)

    def test_static_files_only(self):
        web = self.folder / "web"
        web.mkdir()
        (web / "index.html").write_text("The Last Claim", encoding="utf-8")
        (web / "secrets.env").write_text("private", encoding="utf-8")
        (self.folder / "private.js").write_text("private", encoding="utf-8")
        with mock.patch.object(server, "WEB", web.resolve()):
            self.assertEqual(self.call(path="/")[0], b"The Last Claim")
            for url in [
                "/secrets.env",
                "/%2E%2E/private.js",
                "/missing.js",
                "/api/wrong",
                "/..%5cprivate.js",
            ]:
                self.call(path=url, expect=404)
            with self.assertRaises(ValueError):
                server.make_server(0, directory=web / "data")

    def test_invalid_request_bodies(self):
        self.call({"op": "test"}, headers={"Content-Type": "text/plain"}, expect=400)
        for invalid in [
            b"{",
            b'{"op":NaN}',
            b'{"op":"test","text":"\\udfff"}',
            b"[]",
            b"{}",
            b'{"op":12}',
            b"x" * 70000,
            b"[" * 1300,
        ]:
            self.call(invalid, expect=400)
        self.assertEqual(self.call()[0]["count"], 0)

    def issue(self):
        output = io.StringIO()
        with (
            mock.patch("builtins.input", return_value="1"),
            contextlib.redirect_stdout(output),
        ):
            self.httpd.store.issue_recovery()
        code = (self.folder / "RECOVERY.txt").read_text().strip()
        self.assertNotIn(code, output.getvalue())
        return {"op": "join", "code": code}

    def test_private_recovery_is_atomic_expires_and_transfers_once(self):
        with mock.patch.object(server, "session", campaign):
            state, header = self.call(
                {"op": "create", "name": "Maren", "role": "warden"}
            )
            original = header.split(";")[0]
            self.call({"op": "travel", "site": "quarry"}, cookie=original)
            earlier = self.issue()
            with mock.patch("server.time.time", return_value=1):
                expired = self.issue()
            self.assertIn("expired", self.call(expired, expect=400)[0]["error"])
            recover = self.issue()
            self.call(earlier, expect=400)
            self.call(recover, cookie=original, expect=400)
            self.assertNotIn(recover["code"], str(self.call(cookie=original)))
            restored, new_header = self.call(recover)
            self.assertEqual(restored["me"]["id"], state["me"]["id"])
            self.assertEqual(restored["me"]["location"], "quarry")
            self.call(recover, expect=400)
            self.assertIsNone(self.call(cookie=original)[0]["me"])
            self.assertEqual(
                self.call(cookie=new_header.split(";")[0])[0]["me"]["name"], "Maren"
            )

    def test_invitation_over_two_browsers_and_hero_privacy(self):
        with mock.patch.object(server, "session", campaign):
            state, host_header = self.call(
                {"op": "create", "name": "Maren", "role": "warden"}
            )
            invite = state["invite"]
            accept = self.httpd.get_request
            self.httpd.get_request = lambda: (accept()[0], ("192.168.1.5", 5555))
            action = {"op": "join", "code": invite, "name": "Ana", "role": "binder"}
            guest, header = self.call(action)
            guest_cookie = header.split(";")[0]
            self.assertFalse(guest["host"])
            self.assertFalse(guest["invite"])
            self.call(action, expect=400)
            self.call(
                {"op": "model", "model": "unknown"}, cookie=guest_cookie, expect=400
            )
            self.call({"op": "travel", "site": "road"}, cookie=guest_cookie)
            self.httpd.get_request = accept
            host = self.call(cookie=host_header.split(";")[0])[0]
            self.assertEqual(host["me"]["location"], "town")
            self.assertEqual(host["others"][0]["location"], "road")
            self.assertNotEqual(host["invite"], invite)

    def test_four_players_reopen_a_battle_and_collect_individual_rewards(self):
        accept = self.httpd.get_request
        cookies = {}

        def play(seat, op=None, **data):
            self.httpd.get_request = (
                accept
                if not seat
                else lambda: (accept()[0], (f"192.168.1.{seat}", 5555))
            )
            result, header = self.call(
                {"op": op, **data} if op else None, cookie=cookies.get(seat)
            )
            if header:
                cookies[seat] = header.split(";")[0]
            return result

        with (
            mock.patch.object(server, "session", campaign),
            mock.patch.object(campaign.secrets, "randbits", return_value=414),
        ):
            play(0, "create", name="Maren", role="warden")
            for seat, role in enumerate(("binder", "cantor", "warden"), 1):
                guest = play(
                    seat,
                    "join",
                    name=f"Visitor {seat}",
                    role=role,
                    code=play(0)["invite"],
                )
                play(0, "invite", id=guest["me"]["id"])
                play(seat, "accept")
            vote = play(0, "hunt", site="quarry", tier=1)["vote"]
            for seat in range(1, 4):
                play(seat, "vote", id=vote["id"], yes=True)
            play(0, "battle", move="auto", intent="attack")
            hand = play(1)["battle"]["hand"]
            self.httpd.store = server.Store(self.folder)
            self.assertEqual(play(1)["battle"]["hand"], hand)
            for _ in range(20):
                for seat in range(4):
                    battle = play(seat)["battle"]
                    if not battle:
                        break
                    if battle["me"]["hp"] and not battle["me"]["done"]:
                        play(seat, "battle", move="auto", intent="attack")
                if not battle:
                    break
            self.httpd.store = server.Store(self.folder)
            for seat in range(4):
                hero = play(seat)["me"]
                self.assertTrue(hero["result"]["won"])
                self.assertEqual(hero["marks"], 1)
                self.assertEqual(len(hero["offers"]), 1)


if __name__ == "__main__":
    unittest.main()
