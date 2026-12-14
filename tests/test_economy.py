"""A normal hero's first fight, long item chase and save/load boundaries."""

import json
import unittest
from collections import Counter
from copy import deepcopy
from unittest.mock import patch

from game import combat, economy


def hero(role="warden", location="town"):
    h = {
        "role": role,
        "id": "test",
        "name": "Mara",
        "location": location,
        "flags": {},
        "log": [],
    }
    economy.init_hero(h)
    return h


class EconomyTests(unittest.TestCase):
    def assert_refused(self, h, **kw):
        before = deepcopy(h)
        with self.assertRaises(ValueError):
            economy.manage(h, kw)
        self.assertEqual(h, before)

    def test_starter_roles_can_change_their_decks_immediately(self):
        for role in combat.STARTERS:
            with self.subTest(role=role):
                h = hero(role)
                self.assertEqual(len(h["deck"]), 12)
                self.assertEqual(h["collection"][:12], h["deck"])
                self.assertEqual(len(h["collection"]), 14)
                self.assertTrue(
                    all(
                        combat.CARDS[c]["role"] in ("any", role)
                        for c in h["collection"]
                    )
                )
                reserve = h["collection"][-1]
                self.assert_refused(h, move="swap", out=reserve, card="strike")
                self.assert_refused(h, move="swap", out="strike", card="no_such_card")
                self.assert_refused(h, move="swap", out="strike", card="brace")
                economy.manage(h, {"move": "swap", "out": "strike", "card": reserve})
                self.assertIn(reserve, h["deck"])
                self.assertEqual(len(h["deck"]), 12)
                self.assertTrue(Counter(h["deck"]) <= Counter(h["collection"]))
                self.assertNotIn(reserve, combat.STARTERS[role])

    def test_clone_and_inspect_without_side_effects(self):
        h = hero()
        economy.grant(h, "quarry", 1, 3)
        duplicate = json.loads(json.dumps(h))
        view = economy.view(h)
        json.dumps(view)
        self.assertEqual(h, duplicate)
        self.assertTrue(set(h["offers"][0]["cards"]) <= set(view["cards"]))
        self.assertEqual(view["sites"]["quarry"]["tier"], 2)
        self.assertEqual(view["sites"]["road"]["tier"], 1)
        self.assertEqual(view["sites"]["mine"]["tier"], 1)

    def test_rewards_are_personal_and_choose_once(self):
        h, other = hero(), hero("cantor")
        for seed in range(3):
            economy.grant(h, "road", 1, seed)
            economy.grant(other, "road", 1, seed)
        offers = deepcopy(other["offers"])
        first, second, third = h["offers"]
        self.assert_refused(
            h, move="choose", offer=second["id"], card=second["cards"][0]
        )
        self.assert_refused(h, move="choose", offer=first["id"], card="any")
        pick = {"move": "choose", "offer": first["id"], "card": first["cards"][0]}
        economy.manage(h, pick)
        self.assertEqual(h["collection"][-1], pick["card"])
        self.assert_refused(h, **pick)
        self.assertEqual(len(h["offers"]), 2)
        gold, ore = h["gold"], h["ore"]
        economy.manage(h, {"move": "choose", "offer": second["id"], "card": "salvage"})
        self.assertEqual(h["offers"], [third])
        self.assertEqual((h["gold"], h["ore"]), (gold + 10, ore + 2))
        self.assertEqual(other["offers"], offers)

    def test_reward_pools_and_copy_limit(self):
        for role in combat.STARTERS:
            h = hero(role)
            for index in range(80):
                site = economy.SITES[index % 3]
                economy.grant(h, site, 1, index)
                offer = h["offers"][0]
                self.assertEqual(len(set(offer["cards"])), 3)
                pick = "salvage"
                for cid in offer["cards"]:
                    self.assertIn(combat.CARDS[cid]["role"], ("any", role))
                    if h["collection"].count(cid) >= economy.COPY_LIMIT:
                        self.assert_refused(
                            h, move="choose", card=cid, offer=offer["id"]
                        )
                    else:
                        pick = cid
                economy.manage(
                    h, {"move": "choose", "card": pick, "offer": offer["id"]}
                )
                self.assertLessEqual(
                    max(Counter(h["collection"]).values()), economy.COPY_LIMIT
                )
            self.assertEqual(set(h["collection"]), set(economy._pool(role)))

    def test_tempering_is_paid_once_and_scales_for_later_copies(self):
        h = hero()
        action = {"move": "upgrade", "card": "quick", "rank": 0}
        self.assert_refused(h, **action)
        self.assert_refused(h, move="upgrade", card="absent", rank=0)
        economy.grant(h, "quarry", 1, 5)
        preview = economy.view(h)["cards"]["quick"]["upgrade"]
        gold, ore = h["gold"], h["ore"]
        economy.manage(h, action)
        self.assertEqual(h["gold"], gold - preview["gold"])
        self.assertEqual(h["ore"], ore - preview["ore"])
        self.assertEqual(preview["text"], combat.card_info("quick", h)["text"])
        for i in range(8):
            economy.grant(h, "quarry", 1, i)
        self.assert_refused(h, **action)
        self.assertGreater(combat.card_info("quick", h)["power"], 5)
        economy.manage(h, dict(action, rank=1))
        self.assertIsNone(economy.view(h)["cards"]["quick"]["upgrade"])
        self.assert_refused(h, **dict(action, rank=2))
        self.assertEqual(combat.card_info("quick", h)["power"], 8)

    def test_guaranteed_item_chase_and_loadout(self):
        h = hero()
        self.assert_refused(h, move="commission", relic="fork")
        self.assert_refused(h, move="equip", relic="fork")
        self.assert_refused(h, move="load", slot="1")
        self.assert_refused(h, move="save", slot="4")
        for i in range(8):
            economy.grant(h, "quarry", 1, i)
        self.assertGreaterEqual(h["marks"], 8)
        self.assertTrue(set(h["relics"]) <= {"seal", "hook"})
        marks = h["marks"]
        economy.manage(h, {"move": "commission", "relic": "fork"})
        self.assertEqual(h["marks"], marks - 8)
        self.assert_refused(h, move="commission", relic="fork")
        economy.manage(h, {"move": "equip", "relic": "fork"})
        economy.manage(h, {"move": "save", "slot": "1"})
        economy.manage(h, {"move": "equip", "relic": ""})
        economy.manage(h, {"move": "swap", "out": "brace", "card": h["collection"][-1]})
        self.assertNotEqual(h["deck"], h["loadouts"]["1"]["deck"])
        h = json.loads(json.dumps(h))
        economy.manage(h, {"move": "load", "slot": "1"})
        self.assertEqual(h["deck"], combat.STARTERS["warden"])
        self.assertEqual(h["relic"], "fork")

    def test_progression_and_bonus_odds(self):
        h = hero()
        economy.grant(h, "road", 1, 0, bonus=True)
        self.assertEqual((h["xp"], h["gold"], h["marks"], h["ore"]), (70, 40, 2, 3))
        self.assertEqual(len(h["offers"]), 1)
        for i in range(1, 101):
            tier = economy.view(h)["sites"]["road"]["tier"]
            expected = sum(i >= n for n in economy.MASTERY)
            self.assertEqual(tier, expected)
            economy.grant(h, "road", tier, i)
        self.assertEqual((h["level"], h["xp"]), (30, 0))
        self.assertEqual(h["mastery"]["road"], 101)
        self.assertIsNone(economy.view(h)["sites"]["road"]["next"])
        self.assertEqual(set(h["relics"]), {"coin", "lamp"})
        self.assertGreater(h["marks"], 102)  # duplicates turn into materials

    def test_invalid_reward_source(self):
        h = hero()
        for site, tier in [("road", 0), ("mine", 11), ("road", True), ("town", 1)]:
            with self.assertRaises(ValueError):
                economy.grant(h, site, tier, 1)
        self.assertEqual(h, hero())

    def test_companion_only_charges_once(self):
        h = hero()
        self.assert_refused(h, move="companion")
        economy.grant(h, "road", 1, 11)
        original = h["gold"]
        for enabled in (True, False, True):
            economy.manage(h, {"move": "companion"})
            self.assertEqual(h["gold"], original - economy.PIP_COST)
            self.assertEqual(h["companion"], enabled)

    def test_card_press_prices_copies_and_rejects_the_wrong_calling(self):
        h = hero()
        action = {"move": "craft", "card": "leech", "copies": 0}
        self.assert_refused(h, **action)
        h.update(ore=50, gold=500)
        self.assert_refused(h, move="craft", card="pyre", copies=0)
        for copies in range(economy.COPY_LIMIT):
            action["copies"] = copies
            before = dict(h)
            cost = economy.view(h)["cards"]["leech"]["craft"]
            self.assertEqual(cost["copies"], copies)
            self.assertEqual(cost["gold"], 35 if copies else 60)
            economy.manage(h, action)
            self.assertEqual(h["collection"].count("leech"), copies + 1)
            self.assertEqual(h["ore"], before["ore"] - cost["ore"])
            self.assertEqual(h["gold"], before["gold"] - cost["gold"])
            self.assert_refused(h, **action)
        self.assertNotIn("craft", economy.view(h)["cards"]["leech"])
        self.assert_refused(h, **dict(action, copies=economy.COPY_LIMIT))

    @patch("game.economy.time.time")
    def test_gather_location_training_and_cooldown(self, clock):
        h = hero()
        self.assert_refused(h, move="gather")
        h["location"] = "mine"
        for i in range(4):
            clock.return_value = 100 + i * 20
            economy.manage(h, {"move": "gather"}, "rescue")
            self.assertEqual(economy.view(h)["gather_in"], 20)
            self.assert_refused(h, move="gather")
        self.assertEqual(h["mining"], 2)
        self.assertEqual(h["ore"], 17)
        clock.return_value = 180
        self.assertEqual(economy.view(h)["gather_in"], 0)
        economy.manage(h, {"move": "gather"}, "bounty")
        self.assertEqual(h["ore"], 19)
