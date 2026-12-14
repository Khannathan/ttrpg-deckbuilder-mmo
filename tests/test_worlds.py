"""Exercise risk selection, consent and personal rewards through real actions."""

import copy
import unittest
from unittest.mock import patch

from game import session, worlds


class RegionalHunts(unittest.TestCase):
    def setUp(self):
        self.db = {}

    def send(self, op, pid="leader", **payload):
        draft = copy.deepcopy(self.db)
        session.apply(draft, pid, pid == "leader", {"op": op, **payload})
        self.db = draft

    def see(self, pid="leader"):
        return session.view(self.db, pid, pid == "leader")

    def start(self, theme):
        self.db = {}
        with patch("game.session.uid", side_effect=["campaign", "a"]):
            self.send("create", theme=theme, name="Anise", role="warden")

    def win(self):
        # Use actual hand draws and order resolution all the way to reward.
        for _ in range(24):
            for pid in self.db["active"]:
                board = self.see(pid)["battle"]
                if board and not board["me"]["done"]:
                    self.send("battle", pid, move="auto", intent="attack")
            if not self.see()["battle"]:
                self.assertTrue(self.see()["me"]["result"]["won"])
                return
        self.fail("The starter party did not finish the encounter.")

    def test_authored_campaigns_do_not_expose_secrets_or_change_initial_stats(self):
        initial = set()
        for theme in worlds.SETTINGS:
            self.start(theme)
            state = self.see()
            h = state["me"]
            initial.add((h["xp"], h["gold"], h["ore"], h["marks"], tuple(h["deck"])))
            self.assertNotIn(worlds.SETTINGS[theme]["secret"], str(state))
            self.assertEqual(state["projects"]["theme"]["id"], theme)
            self.assertEqual(state["lore"]["title"], worlds.SETTINGS[theme]["title"])
        self.assertEqual(len(initial), 1)

    def test_extra_loot_matches_the_region_and_is_only_awarded_once(self):
        for theme, (resource, amount, label) in worlds.BONUSES.items():
            with self.subTest(theme=theme):
                self.start(theme)
                self.assertEqual(self.see()["omen"]["bonus"], label)
                before = self.see()["me"][resource]
                with patch("game.session.secrets.randbits", return_value=5):
                    self.send(
                        "hunt", site="quarry", omen=True, theme="wrong", bonus=9999
                    )
                self.assertEqual(self.see()["battle"]["omen"], theme)
                self.win()
                h = self.see()["me"]
                ordinary = {"ore": 1, "marks": 1, "gold": 15}[resource]
                self.assertEqual(h[resource], before + ordinary + amount)
                self.assertEqual(
                    self.see()["projects"]["sites"]["quarry"]["progress"], 1
                )
                self.send("push", hard=True, omen=False, tier=10)
                self.assertEqual(self.see()["battle"]["omen"], theme)
                self.assertEqual(self.see()["battle"]["tier"], 2)
                self.send("retreat")
                self.assertEqual(self.see()["me"][resource], h[resource])
                self.assertEqual(
                    self.see()["projects"]["sites"]["quarry"]["progress"], 1
                )

    def test_vote_carries_omen_and_each_member_gets_paid(self):
        self.start("ash")
        with patch("game.session.uid", return_value="b"):
            self.send(
                "join", "guest", code=self.see()["invite"], name="Bo", role="binder"
            )
        self.send("invite", id="b")
        self.send("accept", "guest")
        self.send("hunt", site="quarry", omen=True)
        vote = self.see("guest")["vote"]
        self.assertTrue(vote["plan"]["omen"])
        self.send("vote", "guest", id=vote["id"], yes=False)
        self.assertFalse(self.see()["battle"])
        self.send("hunt", site="quarry", omen=True)
        with patch("game.session.secrets.randbits", return_value=5):
            self.send("vote", "guest", id=self.see()["vote"]["id"], yes=True)
        self.win()
        for pid in ("leader", "guest"):
            view = self.see(pid)
            self.assertEqual(view["me"]["gold"], 37)
            self.assertEqual(view["projects"]["sites"]["quarry"]["progress"], 1)
            self.assertEqual(len(view["me"]["offers"]), 1)

    def test_only_the_world_can_select_an_omen_and_only_for_an_eligible_hunt(self):
        for bad in ("my-own", [], None, True):
            with self.assertRaises(ValueError):
                self.start(bad)
        self.start("tide")
        for request in [
            {"site": "road", "omen": "ash"},
            {"site": "quarry", "omen": True, "hard": True},
            {"site": "mine", "omen": True, "approach": "bounty"},
        ]:
            with self.assertRaises(ValueError):
                self.send("hunt", **request)
        with self.assertRaises(ValueError):
            self.send("push", site="road", omen=True)
        self.assertFalse(self.see()["battle"])
        for edge in ("promise", "rescue", "careful"):
            if edge == "rescue":
                self.send("travel", site="mine")
            choices = self.see()["story"]["choices"]
            self.send(
                "story",
                choice=next(c["id"] for c in choices if c["id"].endswith("." + edge)),
            )
        self.send("resolve")
        self.assertEqual(self.see()["projects"]["sites"]["mine"]["progress"], 1)
        with self.assertRaises(ValueError):
            self.send("practice", site="mine", approach="rescue", omen=True)
        self.send("hunt", site="mine", omen=True)
        self.assertEqual(self.see()["battle"]["omen"], "tide")

    def test_resume_pre_update_vote_and_bonus(self):
        self.start("salt")
        w, h = session.current(self.db, "leader")
        del w["theme"]
        old = {"op": "hunt", "site": "quarry", "tier": 1, "approach": "", "hard": False}
        session.run(w, h, old)
        self.assertFalse(self.see()["battle"]["omen"])
        self.send("retreat")
        w, h = session.current(self.db, "leader")
        h["push"] = {"site": "quarry", "tier": 2, "hard": False}
        self.send("push")
        self.assertFalse(self.see()["battle"]["omen"])
