"""Cross-mode campaigns through the same SQLite transactions used by the host."""

import json
import sqlite3
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

import server
from game import session, story
from tests.test_story import completion, local_model


def narration(line):
    return completion(json.dumps({"narration": line, "lead": "none", "memory": "none"}))


class LivingCampaign(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.folder = Path(scratch.name)
        self.store = server.Store(self.folder)
        # The battle deck shuffle depends on the hero ID as well as the fight seed.
        with patch("game.session.uid", side_effect=["world", "hero-1", "hero-2"]):
            first = self.play("host", "create", name="Bran", role="warden")
            self.play("guest", "join", name="Ivy", role="cantor", code=first["invite"])

    def play(self, player, op=None, **data):
        host = player == "host"
        action = {"op": op, **data} if op else None
        reply = None
        if op in ("say", "generate"):
            snapshot = self.store.transact(player, host, snapshot=True)
            reply = session.ask(snapshot, player, host, action)
        return json.loads(self.store.transact(player, host, action, reply))

    def choice(self, player, edge):
        choices = self.play(player)["story"]["choices"]
        return next(c["id"] for c in choices if c["id"].split(".")[-1].startswith(edge))

    def choose(self, player, edge):
        return self.play(player, "story", choice=self.choice(player, edge))

    def group(self):
        self.play("host", "invite", id=self.play("guest")["me"]["id"])
        self.play("guest", "accept")

    def test_old_save_retains_seats_deck_card_name_and_unanswered_promise(self):
        # Restore only the world fields and the original flag types present in 0.2.
        state = self.store.transact("host", True, snapshot=True)
        old = state["worlds"]["world"]
        fields = (
            "id",
            "name",
            "lore",
            "invite",
            "news",
            "heroes",
            "parties",
            "fights",
            "outcome",
        )
        state["worlds"]["world"] = {key: old[key] for key in fields}
        hero = old["heroes"]["hero-1"]
        hero["aliases"] = {"card.strike": "First light"}
        hero["flags"] = {
            "promise": True,
            "whistle": True,
            "turn": 1,
            "memories": ["A blue ribbon."],
        }
        with closing(sqlite3.connect(self.store.path)) as db, db:
            db.execute("UPDATE save SET body=?", (json.dumps(state),))
        self.store = server.Store(self.folder)
        host = self.play("host")
        for key in ("id", "deck", "aliases", "flags"):
            self.assertEqual(host["me"][key], hero[key])
        self.assertEqual(host["projects"]["theme"]["id"], "salt")
        guest = self.play("guest")
        self.assertEqual(guest["me"]["id"], "hero-2")
        self.assertNotEqual(host["witnesses"]["promise"], guest["witnesses"]["promise"])
        self.assertNotIn("blue ribbon", str(guest))
        self.play("host", "plan", text="I tap the tune against the window.")
        self.choose("host", "plan")
        self.store = server.Store(self.folder)
        self.assertEqual(
            self.play("host")["witnesses"]["memories"][0]["contact"], "nell"
        )

    def test_generated_world_and_party_plan_survive_restart_without_leaking_to_bystanders(
        self,
    ):
        self.play("host", "model", model="guide")
        lore = dict(
            story.DEFAULT_LORE, town="Lowwater", nell="Aster", title="The drowned vault"
        )
        plan = "I fit a copper reed over the split in the salt mask."
        with local_model(
            [
                completion(json.dumps(lore)),
                narration("The keeper tilts his head to help."),
                narration("The reed is quiet."),
                narration("The keeper is busy at his post."),
            ]
        ) as requests:
            generated = self.play(
                "host",
                "generate",
                name="Tess",
                role="binder",
                prompt="A sunken city",
                theme="tide",
            )
            self.assertEqual(generated["projects"]["theme"]["id"], "tide")
            self.assertEqual(generated["lore"]["nell"], "Aster")
            friend = self.play(
                "friend", "join", name="Moss", role="warden", code=generated["invite"]
            )
            self.play(
                "other",
                "join",
                name="Gill",
                role="cantor",
                code=self.play("host")["invite"],
            )
            self.play("host", "invite", id=friend["me"]["id"])
            self.play("friend", "accept")
            self.play("host", "travel", site="quarry")
            self.choose("host", "witness")
            self.play("host", "say", text=plan)
            self.choose("host", "attach")
            self.assertFalse(self.play("host")["witnesses"]["memories"])
            with patch("game.story.secrets.randbelow", return_value=0):
                resolved = self.choose("host", "card-")
            self.assertTrue(resolved["me"]["flags"]["witness"])
            record = resolved["witnesses"]["memories"][0]
            self.assertEqual(record["action"], plan)
            self.assertTrue(record["success"])
            self.assertIn("Moss", record["witnesses"])
            self.assertNotIn("Gill", record["witnesses"])
            self.play("friend", "leave")
            self.store = server.Store(self.folder)
            self.assertIn(record, self.play("host")["witnesses"]["memories"])
            for player in ("friend", "other", "guest"):
                self.assertNotIn("copper reed", str(self.play(player)))
            self.assertEqual(self.play("guest")["projects"]["theme"]["id"], "salt")
            self.play("host", "say", text="Does he remember?")
            context = json.loads(requests[-1][1]["messages"][-1]["content"])
            self.assertEqual(
                context["local_witness"]["witnessed_attempt"]["action"], plan
            )
            self.play("other", "travel", site="quarry")
            self.play("other", "say", text="Has anyone passed this way?")
            self.assertNotIn("copper reed", str(requests[-1]))
            self.assertIn(generated["projects"]["theme"]["name"], str(requests[0]))

    def test_party_win_paid_contract_and_racing_donations_repair_one_site(self):
        self.group()
        vote = self.play("host", "hunt", site="quarry")["vote"]
        with patch("game.session.secrets.randbits", return_value=414):
            self.play("guest", "vote", id=vote["id"], yes=True)
        for _ in range(20):
            for player in ("host", "guest"):
                battle = self.play(player)["battle"]
                if not battle:
                    break
                if battle["me"]["hp"] and not battle["me"]["done"]:
                    self.play(player, "battle", move="auto", intent="attack")
            if not battle:
                break
        for player in ("host", "guest"):
            state = self.play(player)
            self.assertTrue(state["me"]["result"]["won"])
            self.assertEqual(len(state["me"]["offers"]), 1)
            self.assertEqual(state["projects"]["sites"]["quarry"]["progress"], 1)
            self.play(player, "dismiss")
            self.play(player, "manage", move="gather")
        self.play("guest", "leave")
        self.choose("guest", "job")
        with patch("game.story.secrets.randbelow", return_value=0):
            self.choose("guest", "card-")
        self.play("guest", "travel", site="town")
        self.assertEqual(
            self.play("host")["projects"]["sites"]["quarry"]["progress"], 1
        )
        invoice = self.choice("guest", "claim")
        self.play("guest", "story", choice=invoice)
        with self.assertRaises(ValueError):
            self.play("guest", "story", choice=invoice)
        site = self.play("host")["projects"]["sites"]["quarry"]
        self.assertEqual(site["progress"], 2)
        players = ("host", "guest")
        before = {p: self.play(p)["me"]["ore"] for p in players}

        def contribute(player):
            try:
                self.play(
                    player, "contribute", site="quarry", progress=site["progress"]
                )
                return True
            except ValueError:
                return False

        with ThreadPoolExecutor(max_workers=2) as pool:
            accepted = list(pool.map(contribute, players))
        self.assertEqual(accepted.count(True), 1)
        self.store = server.Store(self.folder)
        for player, paid in zip(players, accepted):
            state = self.play(player)
            self.assertEqual(
                before[player] - state["me"]["ore"], site["cost"] if paid else 0
            )
            self.assertTrue(state["projects"]["sites"]["quarry"]["complete"])
            self.assertEqual(state["projects"]["event"]["site"], "quarry")

    def test_delayed_narration_cannot_commit_over_a_friends_public_work(self):
        self.play("host", "model", model="guide")
        self.play("guest", "travel", site="quarry")
        self.play("guest", "manage", move="gather")
        action = {"op": "say", "text": "Is anyone helping the quarry?"}
        snapshot = self.store.transact("host", True, snapshot=True)
        with local_model([narration("Nobody has brought any ore.")]):
            late = session.ask(snapshot, "host", True, action)
        self.play("guest", "contribute", site="quarry", progress=0)
        with self.assertRaises(ValueError):
            self.store.transact("host", True, action, late)
        host = self.play("host")
        self.assertEqual(host["projects"]["sites"]["quarry"]["progress"], 1)
        self.assertNotIn("Nobody has brought", str(host))
