"""Exercise the shared-world rules as independent browser sessions.

Writes pass through a JSON round trip. Like the server, we commit successful
actions only. All game decisions use the real rules, including co-op rewards.
"""

import json
import unittest
from unittest.mock import patch

from game import session, story

HOST = "private-host-session"
GUEST = "private-guest-session"
OTHER = "private-third-session"


def clone(obj):
    return json.loads(json.dumps(obj))


class Campaign(unittest.TestCase):
    def setUp(self):
        self.db = {}
        # Hero IDs contribute to the shuffled hand, so hold them stable here.
        with patch("game.session.uid", side_effect=["town", "hero-1", "hero-2"]):
            self.do(HOST, "create", name="Bran", role="warden")
            self.code = self.state(HOST)["invite"]
            self.do(GUEST, "join", name="Ivy", role="cantor", code=self.code)

    def do(self, player, op, *, reply=None, **params):
        snapshot = clone(self.db)
        result = session.apply(
            snapshot, player, player == HOST, {"op": op, **params}, reply
        )
        self.db = clone(snapshot)
        return result

    def state(self, player):
        return clone(session.view(self.db, player, player == HOST))

    def join_party(self):
        self.do(HOST, "invite", id=self.state(GUEST)["me"]["id"])
        self.do(GUEST, "accept")

    def vote(self, player, yes):
        self.do(player, "vote", id=self.state(player)["vote"]["id"], yes=yes)

    def test_separate_visits_and_private_sessions(self):
        self.do(GUEST, "travel", site="road")
        self.assertEqual(self.state(HOST)["me"]["location"], "town")
        self.assertEqual(self.state(GUEST)["me"]["location"], "road")
        with self.assertRaises(ValueError):
            self.do(HOST, "invite", id=self.state(GUEST)["me"]["id"])
        with self.assertRaises(ValueError):
            self.do(OTHER, "join", name="Erin", role="binder", code="wrong")
        with self.assertRaises(ValueError):
            self.do(GUEST, "model", model="not-mine")
        with self.assertRaises(ValueError):
            self.do(GUEST, "switch", id=self.state(HOST)["me"]["id"])
        for player in (GUEST, OTHER):
            public = json.dumps(self.state(player), ensure_ascii=False)
            for private in (
                self.state(HOST)["invite"],
                HOST,
                GUEST,
                story.DEFAULT_LORE["secret"],
            ):
                self.assertNotIn(private, public)

    def test_leave_retains_progress_and_cancels_old_invitation(self):
        self.join_party()
        self.do(HOST, "travel", site="quarry")
        self.assertEqual(self.state(GUEST)["me"]["location"], "quarry")
        self.do(GUEST, "manage", move="gather")
        ore = self.state(GUEST)["me"]["ore"]
        self.assertGreater(ore, self.state(HOST)["me"]["ore"])
        self.do(GUEST, "leave")
        self.do(HOST, "travel", site="town")
        self.assertEqual(self.state(GUEST)["me"]["location"], "quarry")
        self.assertEqual(self.state(GUEST)["me"]["ore"], ore)
        with self.assertRaises(ValueError):
            self.do(GUEST, "accept")

    def test_vote_decline_then_retry_with_fresh_consent(self):
        self.join_party()
        self.do(HOST, "travel", site="mine")
        self.do(HOST, "hunt", site="mine", approach="rescue", tier=1)
        first = self.state(GUEST)["vote"]["id"]
        self.vote(GUEST, False)
        self.assertFalse(self.state(HOST)["battle"])
        self.assertFalse(self.state(GUEST)["vote"])
        self.do(HOST, "hunt", site="mine", approach="bounty", tier=1)
        with self.assertRaises(ValueError):
            self.do(GUEST, "vote", id=first, yes=True)
        self.vote(GUEST, True)
        for player in (HOST, GUEST):
            self.assertTrue(self.state(player)["battle"])
            self.assertFalse(self.state(player)["vote"])
            with self.assertRaises(ValueError):
                self.do(player, "travel", site="quarry")
            with self.assertRaises(ValueError):
                self.do(player, "manage", move="gather")

    def test_lift_claim_excludes_a_second_group_and_releases_on_retreat(self):
        self.do(HOST, "travel", site="mine")
        self.do(GUEST, "travel", site="mine")
        self.do(HOST, "hunt", site="mine", approach="rescue", tier=1)
        with self.assertRaises(ValueError):
            self.do(GUEST, "hunt", site="mine", approach="bounty", tier=1)
        self.do(HOST, "retreat")
        self.do(GUEST, "hunt", site="mine", approach="bounty", tier=1)
        self.assertTrue(self.state(GUEST)["battle"])
        self.assertFalse(self.state(HOST)["battle"])
        self.assertEqual(self.state(HOST)["me"]["marks"], 0)

    def test_game_rejects_locked_tiers_and_an_unearned_resolution(self):
        with self.assertRaises(ValueError):
            self.do(HOST, "hunt", site="quarry", tier=10)
        self.do(HOST, "travel", site="mine")
        with self.assertRaises(ValueError):
            self.do(HOST, "resolve", ready="expose", ledger=True)
        with self.assertRaises(ValueError):
            self.do(HOST, "hunt", site="mine", tier=1, approach="expose", ledger=True)
        self.assertFalse(self.state(HOST)["battle"])
        self.assertFalse(self.state(HOST)["outcome"])

    def choose(self, player, suffix):
        choices = self.state(player)["story"]["choices"]
        selected = next(c for c in choices if c["id"].endswith("." + suffix))
        self.do(player, "story", choice=selected["id"])

    def prepare_rescue(self, player):
        self.choose(player, "promise")
        self.do(player, "travel", site="mine")
        self.choose(player, "rescue")
        self.choose(player, "careful")
        self.assertEqual(self.state(player)["story"]["ready"], "rescue")

    def test_one_decision_pays_each_participant_once_even_after_splitting(self):
        self.do(
            OTHER, "join", code=self.state(HOST)["invite"], name="River", role="binder"
        )
        self.choose(OTHER, "promise")
        self.prepare_rescue(HOST)
        self.do(GUEST, "travel", site="mine")
        self.join_party()
        self.do(HOST, "resolve")
        vote_id = self.state(GUEST)["vote"]["id"]
        self.assertFalse(self.state(OTHER)["outcome"])
        self.vote(GUEST, True)
        with self.assertRaises(ValueError):
            self.do(GUEST, "vote", id=vote_id, yes=True)
        with self.assertRaises(ValueError):
            self.do(HOST, "resolve")
        self.do(GUEST, "leave")
        for player in (GUEST, HOST):
            h = self.state(player)["me"]
            self.assertEqual(h["mastery"]["mine"], 1)
            self.assertEqual(h["flags"]["witnessed"], "rescue")
            self.assertEqual(len(h["offers"]), 1)
            self.assertIn("Ada", str(h["log"]))
        offer = self.state(GUEST)["me"]["offers"][0]["id"]
        self.do(GUEST, "manage", move="choose", offer=offer, card="salvage")
        with self.assertRaises(ValueError):
            self.do(GUEST, "manage", move="choose", offer=offer, card="salvage")
        self.assertEqual(len(self.state(HOST)["me"]["offers"]), 1)
        self.assertEqual(self.state(OTHER)["outcome"], "rescue")
        self.assertFalse(self.state(OTHER)["me"]["offers"])
        self.choose(OTHER, "truth")
        self.assertTrue(self.state(OTHER)["me"]["flags"]["answer"])
        self.assertNotIn("answer", self.state(GUEST)["me"]["flags"])

    def test_claim_rechecked_when_other_party_finishes_during_vote(self):
        self.do(
            OTHER, "join", code=self.state(HOST)["invite"], name="River", role="binder"
        )
        self.prepare_rescue(OTHER)
        self.join_party()
        self.do(HOST, "hunt", site="mine", tier=1, approach="bounty")
        proposal = self.state(GUEST)["vote"]["id"]
        self.do(OTHER, "resolve")
        with self.assertRaises(ValueError):
            self.do(GUEST, "vote", id=proposal, yes=True)
        self.assertEqual(self.state(HOST)["outcome"], "rescue")
        self.assertFalse(self.state(GUEST)["battle"])
        self.assertFalse(self.state(GUEST)["me"]["offers"])

    def test_world_invite_is_single_use_and_session_switches_are_private(self):
        with self.assertRaises(ValueError):
            self.do(OTHER, "join", code=self.code, name="Perry", role="warden")
        first = self.state(HOST)["me"]["id"]
        self.choose(HOST, "promise")
        self.do(HOST, "create", name="Seth", role="binder")
        self.assertNotIn("promise", self.state(HOST)["me"]["flags"])
        self.assertNotIn("Seth", str(self.state(GUEST)))
        self.do(HOST, "switch", id=first)
        self.assertTrue(self.state(HOST)["me"]["flags"]["promise"])

    def ask_model(self, player, action, output):
        response = {"choices": [{"message": {"content": json.dumps(output)}}]}
        with patch("game.lm._request", return_value=response):
            return session.ask(clone(self.db), player, player == HOST, action)

    def test_generated_lore_cannot_change_starting_numbers(self):
        self.do(HOST, "model", model="test-chat")
        action = {
            "op": "generate",
            "prompt": "The undersea mine",
            "role": "warden",
            "name": "Rose",
        }
        content = dict(
            story.DEFAULT_LORE,
            title="The Undersea Mine",
            secret="Someone switched the charts.",
        )
        with self.assertRaises(ValueError):
            self.ask_model(HOST, action, dict(content, starting_gold=1000000))
        with self.assertRaises(ValueError):
            self.ask_model(GUEST, action, content)
        before = self.state(HOST)["me"]
        reply = self.ask_model(HOST, action, content)
        self.do(HOST, reply=reply, **action)
        new = self.state(HOST)
        self.assertEqual(new["lore"]["title"], content["title"])
        self.assertNotIn(content["secret"], str(new))
        for field in (
            "xp",
            "marks",
            "gold",
            "ore",
            "level",
            "deck",
            "upgrades",
            "mastery",
        ):
            self.assertEqual(new["me"][field], before[field])

    def test_only_prose_crosses_the_model_boundary_and_late_replies_expire(self):
        self.do(HOST, "model", model="test-chat")
        action = {"op": "say", "text": "I promise Nell a new bell."}
        content = {
            "narration": "The smith has your parcel.",
            "memory": "Nell wants a new bell.",
            "lead": self.state(GUEST)["story"]["choices"][0]["label"],
        }
        with self.assertRaises(ValueError):
            self.ask_model(GUEST, action, dict(content, reward={"gold": 9001}))
        with self.assertRaises(ValueError):
            self.do(GUEST, **action, scene=content)
        reply = self.ask_model(GUEST, action, content)
        before = self.state(GUEST)["me"]
        self.do(GUEST, **action, reply=reply)
        guest = self.state(GUEST)["me"]
        self.assertIn(content["narration"], str(guest["log"]))
        self.assertNotIn(content["narration"], str(self.state(HOST)))
        for key in ("gold", "level", "xp", "deck", "ore", "marks", "offers", "mastery"):
            self.assertEqual(guest[key], before[key])
        with self.assertRaises(ValueError):
            self.do(GUEST, **action, reply=reply)
        late = self.ask_model(GUEST, action, content)
        self.do(GUEST, "travel", site="road")
        self.do(GUEST, "travel", site="town")
        with self.assertRaises(ValueError):
            self.do(GUEST, **action, reply=late)

    def test_all_four_heroes_must_agree_and_a_member_can_leave_during_vote(self):
        fourth = "fourth-session"
        self.join_party()
        for player, name in ((OTHER, "River"), (fourth, "Renn")):
            self.do(
                player,
                "join",
                code=self.state(HOST)["invite"],
                name=name,
                role="binder",
            )
            self.do(HOST, "invite", id=self.state(player)["me"]["id"])
            self.do(player, "accept")
        self.do(HOST, "hunt", site="mine", tier=1, approach="rescue")
        self.vote(GUEST, True)
        self.vote(OTHER, True)
        self.vote(OTHER, True)
        self.assertFalse(self.state(HOST)["battle"])
        self.do(fourth, "leave")
        self.assertFalse(self.state(HOST)["vote"])
        self.do(HOST, "hunt", site="mine", tier=1, approach="rescue")
        self.vote(GUEST, True)
        self.vote(OTHER, True)
        for player in (HOST, GUEST, OTHER):
            self.assertTrue(self.state(player)["battle"])
        self.assertFalse(self.state(fourth)["battle"])

    def test_inactive_teammate_defends_and_reconnects_next_round(self):
        self.join_party()
        self.do(HOST, "hunt", site="quarry", tier=1)
        self.vote(GUEST, True)
        self.do(HOST, "battle", move="auto", intent="defend")
        world, hero = session.current(self.db, HOST)
        fight = world["fights"][hero["fight"]]
        self.assertEqual(fight["round"], 1)
        fight["deadline"] = 1  # expired in the persisted save
        self.assertTrue(session.tick(self.db))
        self.assertFalse(session.tick(self.db))
        self.db = clone(self.db)
        for player in (HOST, GUEST):
            self.assertEqual(self.state(player)["battle"]["round"], 2)
        self.do(GUEST, "battle", move="auto", intent="attack")

    def test_only_witnesses_see_the_finishing_card_until_results_are_dismissed(self):
        self.do(
            OTHER, "join", code=self.state(HOST)["invite"], name="River", role="binder"
        )
        self.join_party()
        _, hero = session.current(self.db, HOST)
        hero["art"] = {
            "portrait": "a" * 64,
            "card.strike": "b" * 64,
            "card.brace": "c" * 64,
        }
        hero["aliases"] = {"card.strike": "Sunrise", "card.brace": "Shelter"}
        hid = hero["id"]
        profile = {"art": {"portrait": "a" * 64}, "aliases": {}}

        self.do(HOST, "hunt", site="quarry", tier=1)
        self.vote(GUEST, True)
        self.assertEqual(self.state(GUEST)["artPublic"][hid], profile)
        world, hero = session.current(self.db, HOST)
        fight = world["fights"][hero["fight"]]
        fight["enemies"][0]["hp"] = 1
        # Guarantee a lethal attack regardless of the initial shuffle.
        attacker = next(a for a in fight["allies"] if a["id"] == hid)
        attacker["hand"] = ["strike", "brace"]
        card = next(
            c for c in self.state(HOST)["battle"]["hand"] if c["id"] == "strike"
        )
        self.do(
            HOST, "battle", move="play", index=card["index"], target=card["targets"][0]
        )

        guest = self.state(GUEST)
        self.assertTrue(guest["me"]["result"]["won"])
        self.assertEqual(
            guest["artPublic"][hid],
            {
                "art": {**profile["art"], "card.strike": "b" * 64},
                "aliases": {"card.strike": "Sunrise"},
            },
        )
        self.assertEqual(self.state(OTHER)["artPublic"][hid], profile)
        self.do(GUEST, "dismiss")
        self.assertEqual(self.state(GUEST)["artPublic"][hid], profile)

    def test_abandoned_lift_claim_releases_without_payment(self):
        self.do(HOST, "hunt", site="mine", tier=1, approach="rescue")
        world, hero = session.current(self.db, HOST)
        world["fights"][hero["fight"]]["expires"] = 1
        self.assertTrue(session.tick(self.db))
        self.assertFalse(self.state(HOST)["battle"])
        self.assertEqual(self.state(HOST)["me"]["marks"], 0)
        self.do(GUEST, "hunt", site="mine", tier=1, approach="bounty")
        self.assertTrue(self.state(GUEST)["battle"])

    def test_mixed_control_spends_only_the_callers_actions(self):
        self.join_party()
        self.do(HOST, "hunt", site="quarry", tier=1)
        self.vote(GUEST, True)
        board = self.state(HOST)["battle"]
        manual = next(c for c in board["hand"] if c["playable"] and c["cost"])
        self.do(
            HOST,
            "battle",
            move="play",
            index=manual["index"],
            target=manual["targets"][0],
        )
        after = self.state(HOST)["battle"]
        self.assertEqual(after["me"]["ap"], board["me"]["ap"] - manual["cost"])
        self.assertEqual(self.state(GUEST)["battle"]["me"]["ap"], 3)
        self.do(GUEST, "battle", move="auto", intent="attack")
        guest = self.state(GUEST)["battle"]
        self.assertTrue(guest["me"]["done"])
        with self.assertRaises(ValueError):
            self.do(GUEST, "battle", move="auto", intent="attack")
        self.do(HOST, "battle", move="end")
        self.assertEqual(self.state(GUEST)["battle"]["round"], 2)

    def test_offline_contract_unlocks_a_hunt_tier_and_pays_once(self):
        self.do(HOST, "travel", site="quarry")
        self.choose(HOST, "job")
        pending = self.state(HOST)["story"]
        pick = next(c["id"] for c in pending["choices"] if ".card-" in c["id"])
        self.do(HOST, "story", choice=pick)
        # A failed check has a guaranteed recovery path, so both legal outcomes work.
        if not self.state(HOST)["me"]["flags"].get("invoice"):
            self.do(HOST, "travel", site="road")
            self.choose(HOST, "recover")
            self.do(HOST, "travel", site="quarry")
            self.choose(HOST, "finish")
        self.do(HOST, "travel", site="town")
        actions = self.state(HOST)["story"]["choices"]
        claim = next(c["id"] for c in actions if c["id"].endswith(".claim"))
        self.do(HOST, "story", choice=claim)
        with self.assertRaises(ValueError):
            self.do(HOST, "story", choice=claim)
        self.assertEqual(self.state(HOST)["me"]["mastery"]["quarry"], 1)
        self.join_party()
        with self.assertRaises(ValueError):
            self.do(HOST, "hunt", site="quarry", tier=2)
        self.do(GUEST, "leave")
        self.do(HOST, "hunt", site="quarry", tier=2)
        self.assertEqual(self.state(HOST)["battle"]["tier"], 2)
        self.do(HOST, "retreat")
        self.assertEqual(len(self.state(HOST)["me"]["offers"]), 1)

    def test_generation_in_an_old_tab_cannot_displace_a_newer_campaign(self):
        self.do(HOST, "model", model="test-chat")
        action = {
            "op": "generate",
            "prompt": "Sunken city",
            "role": "binder",
            "name": "Eva",
        }
        reply = self.ask_model(
            HOST, action, dict(story.DEFAULT_LORE, title="Silver Waters")
        )
        old = self.state(HOST)["me"]["id"]
        self.do(HOST, "invite", id=self.state(GUEST)["me"]["id"])
        self.do(HOST, "create", name="Ember", role="cantor")
        with self.assertRaises(ValueError):
            self.do(HOST, **action, reply=reply)
        with self.assertRaises(ValueError):
            self.do(HOST, "travel", site="road", heroId=old)
        with self.assertRaises(ValueError):
            self.do(GUEST, "accept")
        self.assertEqual(self.state(HOST)["me"]["name"], "Ember")
        self.assertEqual(len(self.state(HOST)["roster"]), 2)

    def test_replayed_card_or_previous_battle_cannot_spend_another_action(self):
        self.do(HOST, "hunt", site="quarry", tier=1)
        board = self.state(HOST)["battle"]
        card = next(c for c in board["hand"] if c["playable"] and c["cost"] == 1)
        action = {
            "move": "play",
            "fightId": board["id"],
            "round": board["round"],
            "turnSeq": 0,
            "index": card["index"],
            "target": card["targets"][0],
        }
        self.do(HOST, "battle", **action)
        with self.assertRaises(ValueError):
            self.do(HOST, "battle", **action)
        self.assertEqual(self.state(HOST)["battle"]["me"]["ap"], 2)
        self.do(HOST, "retreat")
        self.do(HOST, "hunt", site="road", tier=1)
        with self.assertRaises(ValueError):
            self.do(HOST, "retreat", fightId=board["id"])
        self.assertEqual(self.state(HOST)["battle"]["site"], "road")

    def test_invite_rotation_and_party_expiry_do_not_move_a_hero(self):
        previous = self.state(HOST)["invite"]
        self.do(HOST, "rotate")
        with self.assertRaises(ValueError):
            self.do(OTHER, "join", code=previous, name="Finch", role="warden")
        self.join_party()
        self.do(HOST, "hunt", site="mine", tier=1, approach="rescue")
        proposal = self.state(GUEST)["vote"]["id"]
        world, hero = session.current(self.db, HOST)
        session.group(world, hero)["vote"]["expires"] = 1
        self.assertTrue(session.tick(self.db))
        with self.assertRaises(ValueError):
            self.do(GUEST, "vote", id=proposal, yes=True)
        self.assertFalse(self.state(HOST)["vote"])
        self.assertEqual(self.state(GUEST)["me"]["location"], "town")

    def test_blood_debt_is_in_the_vote_and_bonus_matches_original_risk(self):
        with self.assertRaises(ValueError):
            self.do(HOST, "hunt", site="quarry", tier=1, hard="yes")
        self.join_party()
        self.do(HOST, "hunt", site="quarry", tier=1, hard=True)
        self.assertTrue(self.state(GUEST)["vote"]["plan"]["hard"])
        self.vote(GUEST, True)
        self.assertTrue(self.state(HOST)["battle"]["hard"])
        self.do(GUEST, "chat", text="Focus on the quarry guard")
        self.assertIn("quarry guard", self.state(HOST)["chat"][-1]["text"])
        self.do(HOST, "retreat")
        self.assertEqual(self.state(GUEST)["me"]["marks"], 0)
        self.do(HOST, "leave")
        with patch("game.session.secrets.randbits", return_value=5):
            self.do(HOST, "hunt", site="quarry", tier=1, hard=True)
            for _ in range(20):
                if not self.state(HOST)["battle"]:
                    break
                self.do(HOST, "battle", move="auto", intent="attack")
        self.assertEqual(self.state(HOST)["me"]["marks"], 2)
        self.do(HOST, "push", hard=False, tier=10)
        self.assertTrue(self.state(HOST)["battle"]["hard"])
        self.assertEqual(self.state(HOST)["battle"]["tier"], 2)
        self.do(HOST, "retreat")
        self.assertEqual(self.state(HOST)["me"]["marks"], 2)

    def test_practice_can_replay_another_outcome_without_changing_history(self):
        plan = {"site": "mine", "tier": 1, "approach": "bounty"}
        with self.assertRaises(ValueError):
            self.do(HOST, "practice", **plan)
        self.prepare_rescue(HOST)
        self.do(HOST, "resolve")
        self.do(HOST, "dismiss")
        self.do(HOST, "travel", site="town")
        before = self.state(HOST)
        with patch("game.session.secrets.randbits", return_value=5):
            self.do(HOST, "practice", **plan)
            for _ in range(20):
                if not self.state(HOST)["battle"]:
                    break
                self.do(HOST, "battle", move="auto", intent="attack")
        after = self.state(HOST)
        self.assertTrue(after["me"]["result"]["practice"])
        self.assertTrue(after["me"]["result"]["won"])
        self.assertEqual(after["outcome"], "rescue")
        self.assertEqual(after["news"], before["news"])
        for k in (
            "marks",
            "gold",
            "xp",
            "ore",
            "offers",
            "mastery",
            "flags",
            "log",
            "location",
        ):
            self.assertEqual(before["me"][k], after["me"][k])

    def test_party_transcript_never_copies_old_entries_on_journal_rotation(self):
        _, hero = session.current(self.db, HOST)
        hero["log"] = [{"who": "DM", "text": "A solo secret."} for _ in range(120)]
        self.join_party()
        self.choose(HOST, "promise")
        transcript = self.state(GUEST)["chat"]
        self.assertEqual(len(transcript), 2)
        self.assertNotIn("solo secret", str(transcript))
        self.assertIn("whistle", str(transcript))
