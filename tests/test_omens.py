"""Opt-in regional challenges. Run paired seeds via python -m tests.test_omens --balance."""

import json
import sys
import unittest

from game import combat
from tests.test_combat import end, hero, play


def hunt(omen, *party, site="quarry", path="", outcome="", **kwargs):
    return combat.new_fight(
        list(party) or [hero()], site, 1, path, {}, outcome, 15, omen=omen, **kwargs
    )


def reload_fight(f):
    return json.loads(json.dumps(f))


def finish(f):
    while f["status"] == "active":
        for p in f["allies"]:
            if f["status"] == "active" and p["hp"] and not p["done"]:
                combat.act(f, p["id"], {"move": "auto", "intent": "attack"})


class Omens(unittest.TestCase):
    def test_only_non_decisive_hunts_allow_a_single_known_omen(self):
        for key in [None, True, {}, ["salt"], 1, "lightning"]:
            with self.subTest(key=key), self.assertRaises(ValueError):
                hunt(key)
        for args in [
            {"hard": True},
            {"site": "mine"},
            {"site": "mine", "outcome": "rescue", "path": "bounty"},
        ]:
            with self.subTest(options=args), self.assertRaises(ValueError):
                hunt("ash", **args)
        self.assertEqual(hunt("ash", site="mine", outcome="rescue")["omen"], "ash")

    def test_no_omen_from_lore_player_actions_or_pre_update_saves(self):
        plain = combat.new_fight([hero()], "road", 1, "", {"omen": "ash"}, "", 15)
        legacy = reload_fight(plain)
        del legacy["omen"]
        board = combat.view(legacy, "pc")
        self.assertEqual((board["omen"], board["omenHint"]), ("", ""))
        combat.act(legacy, "pc", {"move": "end", "omen": "tide"})
        end(plain)
        self.assertEqual(combat.view(legacy, "pc"), combat.view(plain, "pc"))

    def test_salt_shell_refreshes_on_the_highest_hp_foe(self):
        f = hunt("salt", site="road")
        p = f["allies"][0]
        tithe, torch = f["enemies"]
        self.assertEqual(tithe["guard"], combat.SHELL_GUARD)
        self.assertIn("Salt shell", combat.view(f, "pc")["enemies"][0]["tags"])
        p["hand"] = ["leech", "strike"]
        play(f, "tithe")
        self.assertEqual(tithe["guard"], 0)
        self.assertEqual(tithe["hp"], tithe["max_hp"] - 12)
        self.assertIn("broken", combat.view(f, "pc")["omenHint"])
        play(f, "tithe")
        self.assertLess(tithe["hp"], torch["hp"])
        end(f)
        self.assertEqual(torch["guard"], combat.SHELL_GUARD)
        self.assertIn(torch["name"], combat.view(f, "pc")["omenHint"])

    def test_salt_shell_is_shared_and_breaks_before_a_two_action_hit(self):
        f = hunt("salt", hero(), hero("binder", "ivy"))
        enemy = f["enemies"][0]
        first, second = f["allies"]
        first["hand"], second["hand"] = ["strike"], ["rope"]
        play(f, "stone")
        self.assertEqual(enemy["hp"], enemy["max_hp"])
        self.assertEqual(enemy["guard"], 2 * combat.SHELL_GUARD - 6)
        play(f, "stone", hid="ivy")
        self.assertEqual(enemy["hp"], enemy["max_hp"] - 7)
        self.assertEqual(enemy["guard"], 0)

    def test_ash_opening_is_per_hero_and_burn_is_transferable(self):
        f = hunt("ash", hero(), hero("binder", "ivy"))
        first, second = f["allies"]
        first["hand"] = ["interpose", "quick"]
        second["hand"] = ["quick", "strike", "transfer"]
        play(f, "ivy")
        play(f, "stone")
        self.assertEqual(first["burn"], 0)
        before = combat.view(f, "ivy")["me"]["incoming"]
        play(f, "stone", hid="ivy")
        play(f, "stone", hid="ivy")
        self.assertEqual(second["burn"], combat.CINDER_BURN)
        self.assertEqual(
            combat.view(f, "ivy")["me"]["incoming"], before + combat.CINDER_BURN
        )
        play(f, "ivy", hid="ivy")
        self.assertEqual(second["burn"], 0)
        self.assertEqual(f["enemies"][0]["burn"], combat.CINDER_BURN)

    def test_ash_burn_is_blockable_and_each_round_gives_a_fresh_opening(self):
        f = hunt("ash")
        p = f["allies"][0]
        p["hand"] = ["strike", "brace", "interpose"]
        play(f, "stone")
        play(f, "pc")
        play(f, "pc")
        end(f)
        self.assertEqual(p["hp"], p["max_hp"])
        self.assertIn("Open", combat.view(f, "pc")["omenHint"])
        p["hand"] = ["quick"]
        play(f, "stone")
        self.assertEqual(p["burn"], combat.CINDER_BURN)

    def test_tide_tracks_individual_reserves_across_reload_and_resets(self):
        f = hunt("tide", hero(), hero("cantor", "ivy"))
        first, second = f["allies"]
        first["hand"], second["hand"] = ["rope", "strike"], ["rope", "quick"]
        play(f, "stone")
        play(f, "stone")
        self.assertIn("Swept", combat.view(f, "pc")["omenHint"])
        end(f)
        f = reload_fight(f)
        play(f, "stone", hid="ivy")
        play(f, "stone", hid="ivy")
        end(f, hid="ivy")
        self.assertEqual([p["ap"] for p in f["allies"]], [1, 3])
        self.assertIn("Safe", combat.view(f, "ivy")["omenHint"])
        end(f)
        end(f, hid="ivy")
        self.assertEqual([p["ap"] for p in f["allies"]], [3, 3])

    def test_automatic_orders_use_visible_counters(self):
        f = hunt("tide")
        f["allies"][0]["hand"] = ["strike"] * 3
        combat.act(f, "pc", {"move": "auto", "intent": "attack"})
        self.assertEqual(len(f["plays"]), 2)
        self.assertEqual(f["allies"][0]["ap"], 3)
        for key, counter in [("ash", "brace"), ("salt", "rope")]:
            f = hunt(key)
            f["allies"][0]["hand"] = ["strike", counter]
            self.assertIn(
                combat.CARDS[counter]["name"],
                combat.view(f, "pc")["orders"][0]["preview"],
            )
            combat.act(f, "pc", {"move": "auto", "intent": "attack"})
            self.assertEqual(f["plays"][0]["cardId"], counter)

    def test_every_omen_keeps_standard_draw_and_survives_a_mid_turn_save(self):
        base = combat.view(hunt(""), "pc")
        for key, spec in combat.OMENS.items():
            with self.subTest(omen=key):
                f = hunt(key)
                board = combat.view(f, "pc")
                self.assertEqual(board["hand"], base["hand"])
                self.assertEqual(board["omen"], key)
                self.assertTrue(board["omenHint"])
                self.assertIn(spec["rule"], board["hint"])
                play(f, board["hand"][0]["targets"][0])
                same = reload_fight(f)
                finish(f)
                finish(same)
                self.assertEqual(f, same)
                self.assertEqual(f["status"], "won")


def balance():
    """3,600 fights, paired by party, tier, encounter and seed.

    The Press on order gets a starter deck at tier 1. At tier 10 it gets
    level 26, +1 cards, a Fork and Pip, as in the baseline battle sweep.
    The mine uses its three aftermath rematches. No decisive story fights.
    """
    roles = list(combat.STARTERS)
    encounters = (
        ("quarry", ""),
        ("road", ""),
        ("mine", "bounty"),
        ("mine", "expose"),
        ("mine", "rescue"),
    )
    late = {
        "level": 26,
        "upgrades": dict.fromkeys(combat.CARDS, 1),
        "companion": True,
        "relic": "fork",
    }
    for size in (1, 2, 4):
        for tier in (1, 10):
            for key in ("", *combat.OMENS):
                wins = matches = rounds = 0
                for lead in range(len(roles)):
                    group = [
                        hero(
                            roles[(lead + i) % len(roles)],
                            str(i),
                            **(late if tier == 10 else {}),
                        )
                        for i in range(size)
                    ]
                    for site, outcome in encounters:
                        for seed in range(10):
                            f = combat.new_fight(
                                group, site, tier, "", {}, outcome, seed, omen=key
                            )
                            finish(f)
                            wins += f["status"] == "won"
                            matches += 1
                            rounds += f["round"]
                print(
                    f"{size}p Tier {tier} {key or 'regular'} · {wins}/{matches} wins · {rounds / matches:.2f} rounds"
                )


if __name__ == "__main__":
    if sys.argv[1:] == ["--balance"]:
        balance()
    else:
        unittest.main()
