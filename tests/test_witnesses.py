"""Test the private record against the real Table, Hunt and stored hero shapes."""

import copy
import json
import unittest
from unittest.mock import patch

from game import session, story, witnesses, worlds


class WitnessTests(unittest.TestCase):
    def setUp(self):
        self.db = {}
        self.do("host", "create", name="Fern", role="binder")
        self.w, self.h = session.current(self.db, "host")
        self.do("guest", "join", name="Jun", role="warden", code=self.w["invite"])
        self.guest = session.current(self.db, "guest")[1]

    def do(self, actor, op, **fields):
        return session.apply(self.db, actor, actor == "host", {"op": op, **fields})

    def choose(self, edge, actor="host"):
        w, h = session.current(self.db, actor)
        choices = story.view(w, h)["choices"]
        choice = next(x["id"] for x in choices if x["id"].endswith("." + edge))
        self.do(actor, "story", choice=choice)

    def contact(self, key, hero=None):
        rows = witnesses.view(self.w, hero or self.h)["contacts"]
        return next(c for c in rows if c["id"] == key)

    def group(self):
        self.do("host", "invite", id=self.guest["id"])
        self.do("guest", "accept")

    def test_every_theme_uses_its_own_daughter_and_mother(self):
        for theme, lore in worlds.SETTINGS.items():
            with self.subTest(theme=theme):
                self.do("host", "create", name="Fern", role="binder", theme=theme)
                w, h = session.current(self.db, "host")
                local = witnesses.brief(w, h)
                self.assertEqual(local["name"], lore["nell"])
                self.assertIn("whistle", local["belief"])
                self.choose("promise")
                self.assertIn(lore["ada"], witnesses.view(w, h)["promise"])
                response = witnesses.record_plan(w, h, "Tap a copper bowl", False)
                self.assertIn(lore["nell"], response)
                self.assertNotIn("Tap a copper bowl", response)

    def test_a_world_fact_is_not_necessarily_a_belief(self):
        self.w["lore"].update(nell="Poppy", ada="Gale")
        self.choose("promise")
        self.choose("promise", "guest")

        def own():
            return witnesses.view(self.w, self.h)["promise"]

        self.assertIn("Gale", own())
        session.settle(self.w, [self.guest], "bounty")
        self.assertIn("Unanswered", own())
        self.choose("lie")
        self.choose("truth", "guest")
        self.assertIn("Broken", own())
        self.assertIn("road", self.contact("nell")["belief"])
        self.assertIn("died", self.contact("nell", self.guest)["belief"])
        self.assertEqual(self.contact("nell")["name"], "Poppy")
        with self.assertRaises(ValueError):
            witnesses.visit(self.w, self.h, "nell")
        self.assertTrue(self.contact("nell", self.guest)["canClaim"])
        self.assertEqual(self.w["outcome"], "bounty")

    def test_reconstruct_old_promise_and_testimony_without_mutating_save(self):
        self.choose("promise")
        session.settle(self.w, [self.guest], "bounty")
        self.do("host", "travel", site="mine")
        self.choose("souvenir")
        self.do("host", "travel", site="town")
        self.choose("verse")
        self.h["flags"].pop("telling", None)
        before = copy.deepcopy(self.db)
        self.assertIn("last verse", witnesses.view(self.w, self.h)["promise"])
        self.assertTrue(self.contact("nell")["canClaim"])
        self.assertFalse(self.contact("tender")["earned"])
        self.assertTrue(self.contact("tender", self.guest)["earned"])
        self.assertIn("cup", witnesses.brief(self.w, self.h)["reaction"])
        self.assertEqual(before, self.db)

    def test_only_actual_witnesses_remain_after_the_party_changes(self):
        self.group()
        self.do("host", "travel", site="quarry")
        witnesses.record_plan(
            self.w,
            self.h,
            "Whistle through the key",
            False,
            kind="witness",
            method="Brace",
        )
        self.assertFalse(witnesses.brief(self.w, self.h))
        self.assertNotIn("Whistle through", str(session.view(self.db, "guest", False)))
        self.do("guest", "leave")
        w, h = session.current(json.loads(json.dumps(self.db)), "host")
        memory = witnesses.brief(w, h)["witnessed_attempt"]
        self.assertFalse(memory["success"])
        self.assertEqual(memory["actor"], "Fern")
        self.assertEqual(memory["witnesses"], ["Tarn", "Jun"])
        self.assertIn("Brace", memory["purpose"])
        self.assertIn("key", memory["action"])
        self.assertFalse(witnesses.view(self.w, self.guest)["memories"])
        session.travel(w, [h], "town")
        self.assertNotIn("key", str(witnesses.brief(w, h)))
        for i in range(12):
            witnesses.record_plan(w, h, f"Try variation {i}", True)
        records = witnesses.view(w, h)["memories"]
        self.assertEqual(len(records), 5)
        self.assertEqual(records[0]["witnesses"], ["Nell"])
        self.assertTrue(records[0]["success"])
        self.assertEqual(records[-1], memory)

    def test_trust_is_personal_and_can_be_spent_exactly_once(self):
        self.choose("promise")
        self.do("host", "travel", site="quarry")
        for invalid in ("keeper", [], "missing", None):
            with self.assertRaises(ValueError):
                witnesses.visit(self.w, self.h, invalid)
        self.choose("witness")
        self.choose("careful")
        self.assertTrue(self.contact("keeper")["canClaim"])
        self.do("host", "travel", site="town")
        with self.assertRaises(ValueError):
            witnesses.visit(self.w, self.h, "keeper")
        self.do("host", "travel", site="quarry")
        self.h["flags"]["favor"] = True
        with self.assertRaises(ValueError):
            witnesses.visit(self.w, self.h, "keeper")
        self.assertFalse(self.contact("keeper")["claimed"])
        self.choose("job")
        self.choose("favor")
        self.assertTrue(self.contact("keeper")["canClaim"])
        before = {k: self.h[k] for k in ("xp", "ore", "gold", "marks")}
        self.do("host", "visit", contact="keeper")
        self.assertTrue(self.h["flags"]["favor"])
        self.assertEqual(self.h["log"][-1]["who"], "Journal")
        self.assertTrue(self.contact("keeper")["claimed"])
        self.assertFalse(self.contact("keeper", self.guest)["earned"])
        self.assertEqual(before, {k: self.h[k] for k in before})
        self.do("host", "travel", site="town")
        self.choose("claim")
        self.do("host", "travel", site="quarry")
        self.choose("job")
        self.choose("favor")
        with self.assertRaises(ValueError):
            self.do("host", "visit", contact="keeper")
        self.assertFalse(self.h["flags"].get("favor"))

    def test_a_private_favor_cannot_be_given_away_or_sent_to_party_chat(self):
        self.group()
        self.do("host", "travel", site="road")
        session.award(self.w, self.h, "road", 1)
        with self.assertRaises(ValueError):
            self.do("guest", "visit", contact="clerk", heroId=self.h["id"])
        with self.assertRaises(ValueError):
            self.do("guest", "visit", contact="clerk")
        self.do("host", "visit", contact="clerk")
        self.assertTrue(self.h["flags"]["favor"])
        self.assertFalse(self.guest["flags"].get("favor"))
        self.assertNotIn(
            "crew favor", str(session.view(self.db, "guest", False)["chat"])
        )

    def test_only_verified_objectives_unlock_an_out_of_battle_visit(self):
        self.do("host", "hunt", site="road")
        self.do("host", "retreat")
        self.assertFalse(self.contact("clerk")["canClaim"])
        self.do("host", "hunt", site="road")
        fight = self.w["fights"][self.h["fight"]]
        fight["status"] = "won"
        session.finish(self.w, self.h["fight"])
        self.assertTrue(self.contact("clerk")["canClaim"])
        self.do("host", "hunt", site="road")
        self.assertFalse(self.contact("clerk")["canClaim"])
        with self.assertRaises(ValueError):
            witnesses.visit(self.w, self.h, "clerk")

    def test_results_reach_the_next_private_dm_but_never_a_new_party(self):
        text = "Send a kingfisher to the glasshouse"
        with patch(
            "game.lm.write",
            return_value={
                "narration": "A wing beats.",
                "memory": "none",
                "lead": "none",
            },
        ) as model:
            reply = story.narrate(self.w, self.h, text, "fake")
            story.play(self.w, self.h, {"op": "say", "text": text}, reply)
            self.assertFalse(witnesses.view(self.w, self.h)["memories"])
            with patch("game.story.secrets.randbelow", return_value=0):
                self.choose("plan")
            self.assertTrue(witnesses.view(self.w, self.h)["memories"][0]["success"])
            self.h["log"].clear()
            self.h["flags"].pop("plan_result", None)
            story.narrate(self.w, self.h, "What did you see?", "fake")
            self.assertIn("kingfisher", str(model.call_args.args[2]))
            self.group()
            story.narrate(self.w, self.h, "What did you see?", "fake")
            self.assertNotIn("kingfisher", str(model.call_args.args[2]))
