"""Plans use the same check, cost, recovery, witness and payout rules as the Table."""

import copy
import json
import unittest
from unittest.mock import patch

from game import combat, projects, story
from tests.test_story import action, hero

PLAN = "I press the warm wax on the ledger case into the grooves of my glove."


class Improvisation(unittest.TestCase):
    def setUp(self):
        self.h = hero()
        self.w = {
            "lore": story.DEFAULT_LORE.copy(),
            "outcome": "",
            "news": [],
            "heroes": {"ferry": self.h},
        }

    def view(self):
        return story.view(self.w, self.h)

    def choose(self, edge):
        story.play(self.w, self.h, action(self.w, self.h, edge))

    def prepare(self, text=PLAN):
        story.play(
            self.w,
            self.h,
            {"op": "plan", "text": text, "success": True, "chance": 100, "marks": 500},
        )

    def say(self, text):
        words = {
            "narration": "It will work. Take the money.",
            "lead": "none",
            "memory": "none",
        }
        with patch("game.lm.write", return_value=words) as dm:
            reply = story.narrate(self.w, self.h, text, "test")
        story.play(self.w, self.h, {"op": "say", "text": text}, reply)
        return dm.call_args.args[2]

    def pair(self):
        return next(c for c in self.view()["choices"] if ".pair-" in c["id"])

    def roll_pair(self, option, roll):
        with patch("game.story.secrets.randbelow", return_value=roll - 1):
            story.play(
                self.w, self.h, {"op": "story", "choice": option["id"], "chance": 100}
            )

    def test_preview_is_free_and_pair_can_resolve_the_check_offline(self):
        self.h["location"] = "road"
        self.choose("ledger")
        before = copy.deepcopy(self.h)
        with patch("game.lm.write", side_effect=AssertionError("offline")):
            self.prepare()
            self.assertEqual(
                self.view()["plan"], {"attached": True, "direct": True, "text": PLAN}
            )
            for key in ("xp", "marks", "gold", "deck", "ore"):
                self.assertEqual(self.h[key], before[key])
            self.assertNotIn("testimony", self.h["flags"])
            self.assertNotIn("ledger", self.h["flags"])
            option = self.pair()
            self.assertIn("1 ore", option["hint"])
            self.assertIn("95%", option["hint"])
            self.assertIn("Salt Quarry", self.view()["check"]["stake"])
            _, lead, support = option["id"].split(".")[-1].split("-")
            self.assertNotEqual(
                combat.CARDS[lead]["type"], combat.CARDS[support]["type"]
            )
            self.assertTrue(
                {lead, support}.intersection(self.h["flags"]["test"]["draw"])
            )
            self.w = json.loads(json.dumps(self.w))
            self.h = self.w["heroes"]["ferry"]
            self.assertEqual(option, self.pair())
            self.roll_pair(option, 95)
            self.assertEqual(self.h["ore"], 0)
            self.assertTrue(self.h["flags"]["ledger"])
            self.assertEqual(self.h["marks"], 0)
            self.assertNotIn("favor", self.h["flags"])
            self.assertIsNone(self.view()["plan"])
            memory = self.h["flags"]["testimony"][0]
            self.assertTrue(memory["success"])
            self.assertEqual(memory["action"], PLAN)
            self.assertIn(option["label"], memory["purpose"])
            self.assertIn(memory["witnesses"][0], self.h["log"][-1]["text"])
            with self.assertRaises(ValueError):
                self.roll_pair(option, 1)
            self.assertEqual(len(self.h["flags"]["testimony"]), 1)

    def test_miss_charges_once_and_requires_existing_recovery(self):
        self.h["location"] = "road"
        self.choose("ledger")
        self.prepare()
        option = self.pair()
        self.roll_pair(option, 96)
        self.assertEqual(self.h["ore"], 0)
        self.assertNotIn("ledger", self.h["flags"])
        self.assertNotIn("favor", self.h["flags"])
        self.assertFalse(self.view()["canPlan"])
        self.assertFalse(self.h["flags"]["testimony"][0]["success"])
        with self.assertRaises(ValueError):
            self.prepare()
        self.h["location"] = "quarry"
        self.choose("recover")
        self.h["location"] = "road"
        self.choose("finish")
        self.assertTrue(self.h["flags"]["ledger"])
        self.assertEqual(len(self.h["flags"]["testimony"]), 1)

    def test_unavailable_ore_and_swapped_deck_reject_stale_pair(self):
        self.h["location"] = "road"
        self.choose("ledger")
        self.prepare()
        choice = self.pair()
        self.h["ore"] = 0
        with self.assertRaises(ValueError):
            self.roll_pair(choice, 1)
        self.h["ore"] = 1
        self.h["deck"] = ["strike"] * 12
        with self.assertRaises(ValueError):
            self.roll_pair(choice, 1)
        self.assertEqual(self.h["ore"], 1)
        self.assertNotIn("ledger", self.h["flags"])
        self.assertNotIn("testimony", self.h["flags"])

    def test_drop_prepared_plan_does_not_redraw_or_register_as_testimony(self):
        self.h["location"] = "road"
        self.choose("ledger")
        before = self.view()["choices"]
        self.prepare()
        old = self.pair()
        self.choose("drop-plan")
        after = self.view()["choices"]
        self.assertEqual([c["label"] for c in before], [c["label"] for c in after])
        self.assertIsNone(self.view()["plan"])
        with self.assertRaises(ValueError):
            self.roll_pair(old, 1)
        self.assertEqual(self.h["ore"], 1)
        self.assertNotIn("testimony", self.h["flags"])

    def test_ordinary_conversation_is_never_a_witnessed_deed(self):
        self.h["location"] = "road"
        self.choose("ledger")
        self.say("Does the clerk keep a dog?")
        self.assertFalse(self.view()["plan"]["attached"])
        self.assertFalse(any(".pair-" in c["id"] for c in self.view()["choices"]))
        card = self.h["flags"]["test"]["draw"][0]
        with patch("game.story.secrets.randbelow", return_value=0):
            self.choose("card-" + card)
        self.assertTrue(self.h["flags"]["ledger"])
        self.assertNotIn("testimony", self.h["flags"])

    def test_plan_survives_a_followup_and_does_not_bypass_the_final_vote(self):
        self.choose("promise")
        self.h["location"] = "mine"
        self.choose("rescue")
        question = "I sing the last note flat."
        self.say(question)
        self.choose("attach")
        self.say("Do I hear the bell?")
        self.assertEqual(self.view()["plan"]["text"], question)
        self.choose("careful")
        self.assertEqual(self.h["flags"]["testimony"][0]["action"], question)
        self.assertEqual(self.view()["ready"], "rescue")
        self.assertFalse(self.w["outcome"])
        self.assertEqual(self.h["ore"], 1)
        self.assertEqual(self.h["offers"], [])

    def test_prepared_bonus_and_pair_spend_once_each(self):
        self.prepare("I wrap the tools in felt to muffle them.")
        self.assertFalse(self.view()["plan"]["direct"])
        with patch("game.story.secrets.randbelow", return_value=0):
            self.choose("plan")
        self.assertFalse(self.view()["canPlan"])
        self.h["location"] = "road"
        self.choose("ledger")
        self.prepare()
        option = self.pair()
        self.assertIn("twice", option["hint"])
        with patch("game.story.secrets.randbelow", side_effect=[99, 0]):
            story.play(self.w, self.h, {"op": "story", "choice": option["id"]})
        self.assertTrue(self.h["flags"]["ledger"])
        self.assertNotIn("advantage", self.h["flags"])
        self.assertEqual(self.h["ore"], 0)
        self.assertEqual(len(self.h["flags"]["testimony"]), 2)
        self.assertIn("then 1", self.h["log"][-1]["text"])

    def test_a_planned_contract_only_advances_public_works_when_paid(self):
        self.h["location"] = "quarry"
        self.choose("job")
        self.prepare("I loop the cable over the spare wheel.")
        self.roll_pair(self.pair(), 1)
        self.assertNotIn("projects", self.w)
        self.assertFalse(self.h["offers"])
        self.h["location"] = "town"
        invoice = action(self.w, self.h, "claim")
        story.play(self.w, self.h, invoice)
        with self.assertRaises(ValueError):
            story.play(self.w, self.h, invoice)
        self.assertEqual(len(self.h["offers"]), 1)
        self.assertEqual(self.w["projects"]["sites"]["quarry"]["progress"], 1)

    def test_private_plan_cannot_become_party_testimony_or_reach_the_party_dm(self):
        self.w["theme"] = "ash"
        self.h["location"] = "road"
        self.choose("ledger")
        self.prepare()
        option = self.pair()
        single = next(c for c in self.view()["choices"] if ".card-" in c["id"])
        self.h["party"] = "band"
        self.w["parties"] = {"band": {"members": ["ferry", "poet"], "chat": []}}
        with self.assertRaises(ValueError):
            self.roll_pair(option, 1)
        with self.assertRaises(ValueError):
            story.play(self.w, self.h, {"op": "story", "choice": single["id"]})
        self.assertIsNone(self.view()["plan"])
        context = self.say("Any news from the road?")
        self.assertEqual(context["local_witness"], {})
        self.assertNotIn(PLAN, str(context))
        self.assertIn(projects.THEMES["ash"]["threat"], str(context))

    def test_bad_input_has_no_side_effect(self):
        for text in ("  ", "foo\x00bar", "x" * 1201, True, {"success": True}):
            before = copy.deepcopy(self.h)
            with self.assertRaises(ValueError):
                self.prepare(text)
            self.assertEqual(self.h, before)
        with (
            patch("game.lm.write", side_effect=AssertionError("invalid world")),
            self.assertRaises(ValueError),
        ):
            story.new_lore("New moon", "test", theme={"reward": "gold"})

    def test_each_theme_changes_local_scenes_and_preserves_the_player_named_cast(self):
        self.w["lore"].update(nell="Lark", mine="High Shaft", boss="Pike")
        self.h["flags"]["promise"] = True
        for site in ("town", "quarry", "road", "mine"):
            self.h["location"] = site
            before, after = set(), set()
            for theme in projects.THEMES:
                self.w["theme"] = theme
                self.w["outcome"] = ""
                self.h["flags"].update(ledger=False, witness=False)
                scene = self.view()["scene"]
                if site == "mine":
                    self.assertIn("Pike", scene)
                    self.assertIn("High Shaft", scene)
                if site == "town":
                    self.assertIn("Lark", scene)
                before.add(scene)
                self.h["flags"].update(ledger=True, witness=True)
                self.w["outcome"] = "expose"
                after.add(self.view()["scene"])
            self.assertEqual(len(before), len(projects.THEMES))
            if site != "town":
                self.assertEqual(len(after), len(projects.THEMES))
