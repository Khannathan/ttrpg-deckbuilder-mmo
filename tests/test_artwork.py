"""Tests for private, non-mechanical artwork using throwaway saves and HTTP."""

import base64
import binascii
import contextlib
import http.client
import io
import json
import sqlite3
import struct
import tempfile
import threading
import unittest
import zlib
from pathlib import Path
from unittest.mock import patch

import server
from game import artwork, story


def pixels(slot, fill=1):
    width, height = artwork.SIZES[slot.partition(".")[0]]
    return base64.b64encode(bytes([fill, 10, 250]) * (width * height)).decode()


class Studio(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        self.store = server.Store(self.home)
        self.first = self.game("host", "create", name="Fern", role="warden")
        self.guest = self.game(
            "guest", "join", name="Pearl", role="cantor", code=self.first["invite"]
        )
        self.ids = {"host": self.first["me"]["id"], "guest": self.guest["me"]["id"]}

    def game(self, pid, op=None, **a):
        return json.loads(
            self.store.transact(pid, pid == "host", dict(op=op, **a) if op else None)
        )

    def art(self, op, slot=None, *, pid="host", **a):
        if slot is not None:
            a["slot"] = slot
        a.setdefault("heroId", self.ids[pid])
        return json.loads(self.store.edit_art(pid, pid == "host", dict(op=op, **a)))

    def upload(self, slot, fill=1, **kwargs):
        return self.art("upload", slot, pixels=pixels(slot, fill), **kwargs)["me"][
            "art"
        ][slot]

    def image(self, pid, key):
        return self.store.read_art(pid, pid == "host", key)

    def test_all_crop_shapes_and_png_encoding(self):
        for slot in (
            "portrait",
            "full",
            "banner",
            "back",
            "pip",
            "relic.hook",
            "card.strike",
        ):
            with self.subTest(slot=slot):
                key = self.upload(slot)
                self.assertRegex(key, r"^[0-9a-f]{64}$")
                png = self.image("host", key)
                self.assertEqual(png[:8], b"\x89PNG\r\n\x1a\n")
                width, height = artwork.SIZES[slot.partition(".")[0]]
                self.assertEqual(
                    struct.unpack(">IIBBBBB", png[16:29]),
                    (width, height, 8, 2, 0, 0, 0),
                )
                pos = 8
                for kind in (b"IHDR", b"IDAT", b"IEND"):
                    n, chunk = struct.unpack_from(">I4s", png, pos)
                    self.assertEqual(chunk, kind)
                    self.assertEqual(
                        binascii.crc32(png[pos + 4 : pos + 8 + n]),
                        struct.unpack_from(">I", png, pos + 8 + n)[0],
                    )
                    if kind == b"IDAT":
                        row = b"\0" + bytes([1, 10, 250]) * width
                        self.assertEqual(
                            zlib.decompress(png[pos + 8 : pos + 8 + n]), row * height
                        )
                    pos += n + 12
                self.assertEqual(pos, len(png))
        # Pip and the relic have equal dimensions and identical pixels.
        self.assertEqual(len(self.game("host")["artLibrary"]), 6)

    def test_guest_visibility_and_host_moderation(self):
        public = self.upload("portrait")
        secret = self.upload("card.strike", alias="Time stops")
        self.assertIsNotNone(self.image("guest", public))
        self.assertIsNone(self.image("guest", secret))
        self.assertIsNone(self.image("stranger", public))
        guest = self.game("guest")
        self.assertNotIn("artModeration", guest)
        self.assertNotIn(secret, str(guest))
        self.assertFalse(guest["artLibrary"])
        private = self.upload("card.echo", fill=3, pid="guest", alias="Ripple")
        self.assertTrue(self.image("host", private))
        self.assertEqual(
            self.game("host")["artModeration"][self.ids["guest"]]["aliases"][
                "card.echo"
            ],
            "Ripple",
        )
        with self.assertRaises(ValueError):
            self.art("moderate", "portrait", target=self.ids["host"], pid="guest")
        self.art("moderate", "card.echo", target=self.ids["guest"])
        self.assertFalse(self.game("guest")["me"]["aliases"])
        self.assertIsNone(self.image("host", private))
        self.assertTrue(self.image("guest", private))

    def test_card_visibility_depends_on_witnessing_the_play(self):
        key = self.upload("card.strike", alias="Sunrise")
        unplayed = self.upload("card.quick", fill=4)
        state = self.store.transact("guest", False, snapshot=True)
        _, viewer = server.session.current(state, "guest")
        played = {"heroId": self.ids["host"], "cardId": "strike"}
        viewer["result"] = {"plays": [played]}
        with contextlib.closing(sqlite3.connect(self.store.path)) as db:
            self.assertTrue(artwork.fetch(db, state, "guest", False, key))
            self.assertIsNone(artwork.fetch(db, state, "guest", False, unplayed))
            viewer["result"] = None
            self.assertIsNone(artwork.fetch(db, state, "guest", False, key))

    def test_upgrading_save_without_artwork_tables(self):
        with contextlib.closing(sqlite3.connect(self.store.path)) as db, db:
            db.execute("DROP TABLE gallery")
            db.execute("DROP TABLE artwork")
        previous_key = self.store.key
        self.store = server.Store(self.home)
        self.assertEqual(previous_key, self.store.key)
        self.assertEqual(self.game("guest")["me"]["id"], self.ids["guest"])
        self.assertFalse(self.game("guest")["artLibrary"])
        self.assertTrue(self.upload("portrait", pid="guest"))

    def test_quota_deduplication_and_last_owner_deletes(self):
        self.art("policy", enabled=True, limit=1)
        key = self.upload("card.strike")
        self.assertEqual(self.upload("card.quick"), key)
        self.assertEqual(self.upload("card.quick", pid="guest"), key)
        with self.assertRaises(ValueError):
            self.upload("card.strike", 2, alias="Must not save")
        self.assertFalse(self.game("host")["me"]["aliases"])
        with self.assertRaisesRegex(ValueError, "assigned"):
            self.art("delete", id=key)
        self.art("reset", "card.quick")
        self.art("reset", "card.strike")
        self.assertEqual(self.art("delete", id=key)["artPolicy"]["used"], 0)
        self.assertIsNone(self.image("stranger", key))
        self.assertTrue(self.image("guest", key))
        self.art("reset", "card.quick", pid="guest")
        self.art("delete", id=key, pid="guest")
        with contextlib.closing(sqlite3.connect(self.store.path)) as db:
            self.assertEqual(
                db.execute("SELECT COUNT(*) FROM artwork").fetchone(), (0,)
            )

    def test_names_and_upload_policy(self):
        name = self.art("alias", "card.strike", alias="   Moon’s End   ")["me"][
            "aliases"
        ]["card.strike"]
        self.assertEqual(name, "Moon’s End")
        for enabled, limit in ((1, 40), (True, 101), (False, 0), (True, True)):
            with self.assertRaises(ValueError):
                self.art("policy", enabled=enabled, limit=limit)
        with self.assertRaises(ValueError):
            self.art("policy", enabled=False, limit=3, pid="guest")
        self.art("policy", enabled=False, limit=3)
        with self.assertRaises(ValueError):
            self.upload("portrait", pid="guest")
        with self.assertRaises(ValueError):
            self.art("alias", "card.strike", alias="Changed", pid="guest")
        self.assertFalse(self.art("alias", "card.strike", alias=" ")["me"]["aliases"])

    def test_invalid_requests_are_atomic(self):
        before = self.game("host")
        for item in [
            {"op": "alias", "slot": "card.strike", "alias": "x" * 25},
            {"op": "alias", "slot": "card.strike", "alias": "a\nb"},
            {"op": "alias", "slot": "card.echo", "alias": "Wrong class"},
            {"op": "alias", "slot": "card.strike", "alias": None},
            {"op": "alias", "slot": "pip", "alias": "No"},
            {"op": "reset", "slot": "relic.unknown"},
            {"op": "reset", "slot": "card"},
            {"op": "reset", "slot": "back."},
            {"op": "reset", "slot": "banner", "heroId": self.ids["guest"]},
            {
                "op": "upload",
                "slot": "card.strike",
                "alias": "Wrong",
                "pixels": "<svg/>",
            },
            {"op": "upload", "slot": "card.strike", "pixels": pixels("portrait")},
            {"op": "upload", "slot": "portrait", "pixels": "!" * (384 * 384 * 4)},
            {
                "op": "upload",
                "slot": "portrait",
                "pixels": pixels("portrait")[:-4] + "WA==",
            },
            {
                "op": "upload",
                "slot": "portrait",
                "pixels": pixels("portrait"),
                "url": "example.invalid",
            },
            {"op": "delete", "id": "a" * 64},
        ]:
            with self.assertRaises(ValueError):
                self.art(**item)
        self.assertEqual(before, self.game("host"))
        with (
            patch.object(
                server.session, "view", side_effect=ValueError("Fail after insertion")
            ),
            self.assertRaises(ValueError),
        ):
            self.upload("portrait")
        self.assertEqual(before, self.game("host"))

    def test_battle_lock_and_host_controls(self):
        self.upload("portrait")
        self.game("host", "hunt", site="quarry", tier=1)
        with self.assertRaises(ValueError):
            self.art("reset", "portrait")
        self.art("moderate", "portrait", target=self.ids["host"])
        self.art("policy", enabled=False, limit=10)
        self.assertFalse(self.game("host")["me"]["art"])

    def test_art_follows_seat_and_is_in_database_backup(self):
        old = self.upload("portrait")
        self.game("host", "create", role="warden", name="Dale")
        second = self.game("host")
        self.assertEqual(second["artPolicy"]["used"], 0)
        self.assertEqual(second["artLibrary"][0]["id"], old)
        self.assertTrue(self.image("host", old))
        self.store = server.Store(self.home)
        (backup,) = (self.home / "backups").glob("*.sqlite3")
        with contextlib.closing(sqlite3.connect(backup)) as db:
            self.assertEqual(
                db.execute("SELECT png FROM artwork").fetchone()[0],
                self.image("host", old),
            )
        with (
            patch("builtins.input", return_value="1"),
            contextlib.redirect_stdout(io.StringIO()),
        ):
            self.store.issue_recovery()
        code = (self.home / "RECOVERY.txt").read_text().strip()
        restored = self.game("restored", "join", code=code)
        self.assertEqual(restored["artLibrary"][0]["id"], old)
        self.assertFalse(self.game("host")["artLibrary"])
        self.assertIsNone(self.image("host", old))
        self.assertIsNotNone(self.image("restored", old))

    def test_model_never_receives_images_or_aliases(self):
        key = self.upload("card.strike", alias="Hidden Name")
        state = self.store.transact("host", True, snapshot=True)
        w, h = server.session.current(state, "host")
        with patch.object(
            story.lm,
            "write",
            return_value={"narration": "Hello", "lead": "none", "memory": "none"},
        ) as model:
            story.narrate(w, h, "Ask Nell about her mother.", "test")
        self.assertNotIn(key, str(model.call_args))
        self.assertNotIn("Hidden Name", str(model.call_args))

    def test_http_headers_and_action_limits(self):
        httpd = server.make_server(0, directory=self.home)
        self.addCleanup(httpd.server_close)
        threading.Thread(target=httpd.serve_forever, args=(0.01,), daemon=True).start()
        self.addCleanup(httpd.shutdown)
        cookie = ""

        def request(method, path, obj=None):
            nonlocal cookie
            with contextlib.closing(
                http.client.HTTPConnection("127.0.0.1", httpd.server_port, timeout=5)
            ) as c:
                c.request(
                    method,
                    path,
                    json.dumps(obj) if obj else None,
                    {"Content-Type": "application/json", "Cookie": cookie},
                )
                response = c.getresponse()
                if response.getheader("Set-Cookie"):
                    cookie = response.getheader("Set-Cookie").split(";")[0]
                return response, response.read()

        _, data = request(
            "POST", "/api/action", {"op": "create", "name": "Bran", "role": "binder"}
        )
        hid = json.loads(data)["me"]["id"]
        action = {
            "op": "upload",
            "heroId": hid,
            "slot": "full",
            "pixels": pixels("full"),
        }
        response, body = request("POST", "/api/art", action)
        self.assertEqual(response.status, 200)
        key = json.loads(body)["me"]["art"]["full"]
        response, png = request("GET", "/api/art/" + key)
        self.assertEqual(response.getheader("Content-Type"), "image/png")
        self.assertIn("private", response.getheader("Cache-Control"))
        self.assertIn("immutable", response.getheader("Cache-Control"))
        self.assertEqual(response.getheader("Vary"), "Cookie")
        self.assertTrue(png.startswith(b"\x89PNG"))
        self.assertEqual(
            request("POST", "/api/action", {"op": "create", "body": "x" * 66000})[
                0
            ].status,
            400,
        )
        cookie = ""
        self.assertEqual(request("GET", "/api/art/" + key)[0].status, 404)
