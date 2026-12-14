"""Mechanical guarantees, encounter examples and ordinary-health party play."""

import copy
import json
import unittest
from collections import Counter

from game import combat as c


def hero(role="warden", key="pc", **extra):
    return dict(id=key, role=role, name=f"{role.title()} {key}", **extra)


def fight(
    site="quarry", path="", *party, outcome="", tier=1, seed=5, lore=None, hard=False
):
    return c.new_fight(
        list(party) or [hero()], site, tier, path, lore or {}, outcome, seed, hard=hard
    )


def play(f, target, index=0, hid="pc"):
    c.act(f, hid, {"move": "play", "index": index, "target": target})


def end(f, hid="pc", **kw):
    c.act(f, hid, {"move": "end", **kw})


def auto(f):
    for _ in range(25):
        if f["status"] != "active":
            break
        start = f["round"]
        for hid in f["members"]:
            if f["round"] != start or f["status"] != "active":
                break
            p = c.view(f, hid)["me"]
            if p["hp"] and not p["done"]:
                c.act(f, hid, {"move": "auto", "intent": "attack"})
    return f["status"]


class BattleRules(unittest.TestCase):
    def test_party_sees_only_spent_cards_with_resolved_rules(self):
        f = fight(
            "quarry",
            "",
            hero(relic="fork", upgrades={"interpose": 1}),
            hero("cantor", key="singer"),
        )
        f["allies"][0]["hand"] = ["interpose", "strike"]
        f["allies"][1]["hand"] = ["echo", "verse"]
        self.assertEqual(c.view(f, "singer")["plays"], [])
        play(f, "singer")
        play(f, "pc", hid="singer")
        expected = [
            {
                "seq": 1,
                "heroId": "pc",
                "cardId": "interpose",
                "name": "Interpose",
                "who": "Warden pc",
                "target": "Cantor singer",
                "round": 1,
                "cost": 1,
                "text": "Give any ally 11 Guard.",
            },
            {
                "seq": 2,
                "heroId": "singer",
                "cardId": "echo",
                "name": "Reprise",
                "who": "Cantor singer",
                "target": "Warden pc",
                "round": 1,
                "cost": 1,
                "text": "Repeat Interpose. Gain 3 Guard.",
            },
        ]
        for member in f["members"]:
            self.assertEqual(c.view(f, member)["plays"], expected)

    def test_auto_plays_keep_last_eight_through_save_and_winning_hit(self):
        f = fight("quarry", "", hero(deck=["quick"] * 12))
        for _ in range(2):
            c.act(f, "pc", {"move": "auto", "intent": "attack"})
        f = json.loads(json.dumps(f))
        self.assertEqual([p["seq"] for p in f["plays"]], list(range(3, 11)))
        self.assertEqual(auto(f), "won")
        plays = c.view(f, "pc")["plays"]
        self.assertEqual([p["seq"] for p in plays], list(range(4, 12)))
        self.assertEqual(plays[-1]["cardId"], "quick")
        self.assertEqual(plays[-1]["target"], "Saltbound")
        self.assertEqual(plays[-1]["round"], 3)
        self.assertEqual(plays[-1]["cost"], 0)

    def test_older_fight_starts_recording_on_next_card(self):
        f = fight("mine", "rescue")
        del f["plays"]
        f["allies"][0]["hand"] = ["strike"]
        c.act(f, "pc", {"move": "listen"})
        self.assertEqual(c.view(f, "pc")["plays"], [])
        play(f, "winch")
        self.assertEqual(f["plays"][0]["seq"], 1)

    def test_blood_debt_is_explicit_and_does_not_change_the_draw(self):
        normal = fight(lore={"hard": True, "debt": 8})
        harder = fight(hard=True)
        normal_view, hard_view = [c.view(f, "pc") for f in (normal, harder)]
        self.assertFalse(normal_view["hard"])
        self.assertTrue(hard_view["hard"])
        self.assertIn("Blood Debt", hard_view["hint"])
        self.assertEqual(normal_view["hand"], hard_view["hand"])
        self.assertEqual(normal_view["enemies"][0]["hp"], 33)
        self.assertEqual(hard_view["enemies"][0]["hp"], 41)
        self.assertEqual(hard_view["enemies"][0]["damage"], 9)
        with self.assertRaises(ValueError):
            fight(hard=1)
        # A player cannot turn the challenge off mid-fight.
        c.act(harder, "pc", {"move": "end", "hard": False, "debt": 0})
        self.assertEqual(harder["debt"], 2)
        self.assertEqual(harder["enemies"][0]["damage"], 19)
        self.assertIn("Blood Debt +2", c.view(harder, "pc")["enemies"][0]["tags"])

    def test_blood_debt_stacks_next_round_only_and_a_clean_round_clears_it(self):
        f = fight("road", "", hero(level=30), hard=True)
        p = f["allies"][0]
        first = c.view(f, "pc")["me"]["danger"]
        end(f)
        # The first connecting strike cannot increase the second one early.
        self.assertEqual(p["max_hp"] - p["hp"], first)
        self.assertEqual(f["debt"], 4)
        restored = json.loads(json.dumps(f))
        end(restored)
        end(restored)
        self.assertEqual(restored["debt"], 8)
        # Cover both strikes and incoming burn. A full reset is possible.
        p["hand"] = ["interpose", "interpose", "interpose"]
        for _ in range(3):
            play(f, "pc")
        end(f)
        self.assertEqual(f["debt"], 0)
        self.assertEqual(f["enemies"][0]["damage"], 9)

    def test_burn_is_not_a_strike_and_rescue_mechanisms_are_unchanged(self):
        f = fight(hard=True)
        p = f["allies"][0]
        end(f)
        end(f)
        self.assertEqual(f["debt"], 4)
        p["burn"] = 3
        previous = p["hp"]
        end(f)  # quarry's rest round
        self.assertEqual(previous - p["hp"], 3)
        self.assertEqual(f["debt"], 0)
        mine = fight("mine", "rescue", hard=True)
        self.assertEqual(mine["enemies"][0]["damage"], 9)
        self.assertEqual([e["hp"] for e in mine["enemies"][1:]], [7, 11])
        self.assertEqual(mine["allies"][-1]["hp"], 8)

    def test_blood_debt_allows_tier_one_starters_to_win(self):
        for role in c.STARTERS:
            f = fight("quarry", "", hero(role), hard=True)
            self.assertEqual(auto(f), "won")

    def test_current_level_scales_starters_and_rewards(self):
        for role, deck in c.STARTERS.items():
            self.assertEqual(len(deck), 12)
            self.assertTrue(all(c.CARDS[cid]["role"] in (role, "any") for cid in deck))
        for cid in c.CARDS:
            first = c.card_info(cid, hero())
            later = c.card_info(cid, hero(level=16, upgrades={cid: 1}))
            self.assertGreater(later["power"], first["power"])
            self.assertEqual(first["power"], c.card_info(cid, hero())["power"])

    def test_dm_text_has_no_numeric_authority(self):
        f = fight(
            "mine",
            "rescue",
            lore={
                "ada": "Minna",
                "boss": "High Cleric",
                "hp": 1,
                "power": 99999,
                "tier": 8,
                "winch": 1,
                "attack": 99999,
                "approach": "bounty",
            },
        )
        base = fight("mine", "rescue")
        for side in ("allies", "enemies"):
            for actual, expected in zip(f[side], base[side], strict=True):
                for key in ("hp", "max_hp", "ap", "guard", "damage", "target"):
                    self.assertEqual(actual[key], expected[key])
        self.assertEqual(f["approach"], "rescue")
        self.assertIn("Minna", f["objective"])
        self.assertEqual(f["tier"], 1)

    def test_bad_actions_are_rejected_without_mutating_fight(self):
        f = fight()
        f["allies"][0]["hand"] = ["strike", "brace", "rope", "echo", "quick"]
        before = copy.deepcopy(f)
        for move in [
            {"move": "play", "index": 0, "target": "pc"},
            {"move": "play", "index": 1, "target": "stone"},
            {"move": "play", "index": 3, "target": "pc"},
            {"move": "play", "index": -1, "target": "stone"},
            {"move": "play", "index": False, "target": "stone"},
            {"move": "play", "index": 500, "target": "stone"},
            {"move": "auto", "intent": "silence"},
            {"move": "auto", "intent": {}},
            {"move": "listen"},
            {"move": "end", "keep": 0},
            {"move": "win"},
        ]:
            with self.assertRaises(ValueError):
                c.act(f, "pc", move)
            self.assertEqual(before, f)
        with self.assertRaises(ValueError):
            end(f, "stranger")
        c.act(
            f, "pc", {"move": "play", "index": 0, "target": "stone", "amount": 100000}
        )
        self.assertEqual(f["enemies"][0]["hp"], 27)

    def test_zero_cost_when_out_of_actions(self):
        f = fight()
        p = f["allies"][0]
        p["hand"] = ["rope", "brace", "strike", "quick"]
        play(f, "stone")
        play(f, "pc")
        self.assertEqual(p["ap"], 0)
        with self.assertRaises(ValueError):
            play(f, "stone")
        play(f, "stone", 1)
        self.assertEqual(p["ap"], 0)
        end(f, keep=0)
        self.assertEqual(p["hand"][0], "strike")
        self.assertEqual(len(p["hand"]), 5)
        self.assertFalse(p["retain"])
        self.assertEqual(p["guard"], 0)
        self.assertEqual(p["hp"], p["max_hp"])

    def test_escaping_the_lift_vs_buying_time(self):
        # The exact second-round choice in the approved design.
        f = fight("mine", "rescue", hero(flags={"whistle": True}))
        end(f)
        f["allies"][0]["hand"] = ["interpose", "rope", "hush", "backlash", "brace"]
        other = copy.deepcopy(f)
        play(f, "ada")
        play(f, "winch")
        end(f)
        self.assertEqual(f["allies"][-1]["hp"], 8)
        self.assertEqual(f["added"], 2)
        self.assertEqual(f["enemies"][0]["target"], "pc")
        self.assertEqual(f["enemies"][1]["hp"], 0)
        play(other, "ada")
        play(other, "pc", 1)
        play(other, "ada", 1)
        end(other)
        self.assertEqual(other["allies"][-1]["hp"], 8)
        self.assertEqual(other["added"], 0)
        self.assertEqual(other["enemies"][0]["target"], "ada")
        self.assertEqual(other["enemies"][0]["hp"], other["enemies"][0]["max_hp"] - 10)
        self.assertEqual(other["allies"][0]["exhausted"], ["hush"])

    def test_listen_saves_ada_without_whistle(self):
        f = fight("mine", "rescue")
        failed = copy.deepcopy(f)
        end(failed)
        self.assertEqual(failed["status"], "lost")
        self.assertTrue(c.view(f, "pc")["listen"])
        c.act(f, "pc", {"move": "listen"})
        self.assertEqual(f["allies"][0]["ap"], 2)
        self.assertFalse(c.view(f, "pc")["listen"])
        end(f)
        self.assertEqual(f["status"], "active")
        self.assertEqual(f["allies"][-1]["hp"], 8)

    def test_binder_can_move_burn_and_link_the_two_targets(self):
        f = fight("road", "", hero("binder"))
        end(f)
        p = f["allies"][0]
        self.assertEqual(p["burn"], 3)
        p["hand"] = ["transfer", "tether", "strike"]
        play(f, "pc")
        self.assertEqual(p["burn"], 0)
        self.assertEqual([e["burn"] for e in f["enemies"]], [3, 3])
        play(f, "tithe")
        play(f, "tithe")
        self.assertEqual(f["enemies"][1]["hp"], 13 - 2 - 3)
        end(f)
        self.assertEqual(f["enemies"][1]["hp"], 13 - 2 - 3 - 3)
        self.assertFalse(f["enemies"][0]["link"])

    def test_mixed_party_and_reprise_use_own_resources(self):
        f = fight("quarry", "", hero(), hero("cantor", key="singer"))
        a, b = f["allies"]
        a["hand"], b["hand"] = ["interpose"], ["echo"]
        self.assertFalse(c.view(f, "singer")["hand"][0]["playable"])
        play(f, "pc")
        end(f)
        self.assertEqual(f["round"], 1)
        self.assertTrue(a["done"])
        with self.assertRaises(ValueError):
            end(f)
        play(f, "pc", hid="singer")
        self.assertEqual(a["guard"], 18)
        self.assertEqual(b["guard"], 3)
        self.assertEqual(b["ap"], 2)
        c.act(f, "singer", {"move": "auto", "intent": "defend"})
        self.assertEqual(f["round"], 2)
        self.assertFalse(a["done"])
        self.assertEqual(a["hp"], a["max_hp"])

    def test_relics_companion_and_intent_previews(self):
        for relic, amount in [
            ("coin", 10),
            ("hook", 7),
            ("lamp", 6),
            ("seal", 6),
            ("fork", 6),
        ]:
            f = fight("quarry", "", hero(relic=relic, companion=True))
            p = f["allies"][0]
            self.assertEqual(len(p["hand"]), 6 if relic == "lamp" else 5)
            self.assertEqual(p["guard"], 5 if relic == "seal" else 0)
            p["hand"] = ["strike", "interpose", "interpose"]
            self.assertEqual(c.view(f, "pc")["hand"][0]["hits"]["stone"], amount)
            play(f, "stone")
            self.assertEqual(f["enemies"][0]["hp"], 33 - amount)
            play(f, "pc")
            play(f, "pc")
            self.assertEqual(
                p["guard"], 27 if relic == "fork" else 23 if relic == "seal" else 18
            )
            end(f)
            end(f)
            self.assertEqual(f["enemies"][0]["hp"], 33 - amount - 4)
        f = fight("mine", "bounty", hero(relic="clapper"))
        f["allies"][0]["hand"] = ["interpose"]
        play(f, "pc")
        end(f)
        self.assertTrue(f["silence"])
        end(f)
        self.assertFalse(f["silence"])
        self.assertEqual(f["added"], 0)

    def test_view_is_read_only_and_restore_survives_a_reshuffle(self):
        f = fight("mine", "expose", hero("cantor"), seed=491)
        initial = copy.deepcopy(f)
        snapshot = c.view(f, "pc")
        self.assertEqual(initial, f)
        for pile in ("draw", "discard", "exhausted"):
            self.assertEqual(snapshot[pile + "_ids"], sorted(snapshot[pile + "_ids"]))
        end(f)
        restored = json.loads(json.dumps(f))
        auto(f)
        auto(restored)
        self.assertEqual(f, restored)
        self.assertGreater(f["allies"][0]["shuffle"], 1)
        with self.assertRaises(ValueError):
            end(f)

    def test_all_cards_have_legal_play_and_preserve_deck_size(self):
        for cid in c.CARDS:
            with self.subTest(card=cid):
                f = fight("mine", "rescue", hero(deck=[cid] * 12))
                f["repeat"] = "strike"
                card = c.view(f, "pc")["hand"][0]
                self.assertTrue(card["playable"])
                play(f, card["targets"][0])
                p = f["allies"][0]
                total = Counter(p["hand"] + p["pile"] + p["discard"] + p["exhausted"])
                self.assertEqual(total, Counter({cid: 12}))

    def test_every_role_can_finish_each_path_on_ordinary_starter_health(self):
        for role in c.STARTERS:
            for site, path in [
                ("quarry", ""),
                ("road", ""),
                ("mine", "bounty"),
                ("mine", "rescue"),
                ("mine", "expose"),
            ]:
                with self.subTest(role=role, path=path, site=site):
                    self.assertTrue(
                        any(
                            auto(fight(site, path, hero(role), seed=s)) == "won"
                            for s in range(12)
                        )
                    )

    def test_outcomes_modify_enemy_mechanics_and_hard_tiers_rotate(self):
        variants = {
            fight("mine", outcome=o)["enemies"][1]["id"]
            for o in ["rescue", "bounty", "expose"]
        }
        self.assertEqual(variants, {"escort", "bell", "torch"})
        self.assertEqual(fight()["hazard"], "")
        self.assertEqual(
            {fight(tier=5, seed=i)["hazard"] for i in range(15)}, set(c.HAZARDS)
        )

    def test_a_four_player_mixed_party_can_finish(self):
        group = [
            hero(role, str(i))
            for i, role in enumerate(["warden", "binder", "cantor", "warden"])
        ]
        f = fight("mine", "rescue", *group)
        self.assertEqual(len(f["allies"]), 5)
        self.assertEqual(auto(f), "won")


def balance(hard=False):
    """Optional 1,380-battle smoke sweep via python -m tests.test_combat --balance.

    Only the Press on order is used. Each match starts with full normal HP.
    High-tier samples use a level-26 hero, +1 starters, the Fork and Pip.
    Run with --balance-hard to repeat the same seeds with Blood Debt.
    These are regression data, not performance claims about human players.
    """
    starts = [
        ("quarry", ""),
        ("road", ""),
        ("mine", "rescue"),
        ("mine", "bounty"),
        ("mine", "expose"),
    ]
    groups = ("warden", "binder", "cantor", "binder")
    results = Counter()

    def sample(roles, site, approach, n=40, whistle=False, outcome=""):
        kit = (
            {
                "level": 26,
                "upgrades": dict.fromkeys(c.CARDS, 1),
                "companion": True,
                "relic": "fork",
            }
            if outcome
            else {}
        )
        party = [
            hero(role, f"p{i}", flags={"whistle": whistle}, **kit)
            for i, role in enumerate(roles)
        ]
        tier = 10 if outcome else 1
        wins = rounds = 0
        for seed in range(n):
            f = fight(
                site, approach, *party, tier=tier, outcome=outcome, seed=seed, hard=hard
            )
            wins += auto(f) == "won"
            rounds += f["round"]
        results["wins"] += wins
        results["fights"] += n
        label = " + whistle" if whistle else " aftermath" if outcome else ""
        print(
            f"T{tier} {'/'.join(roles)} {site} {approach or outcome}{label}   {wins}/{n} wins   {rounds / n:.2f} rounds"
        )

    for role in c.STARTERS:
        for site, approach in starts:
            sample([role], site, approach)
        sample([role], "mine", "rescue", whistle=True)
    for count in range(2, 5):
        for site, approach in starts:
            sample(groups[:count], site, approach, n=20)
    for role in c.STARTERS:
        for outcome in ("bounty", "expose", "rescue"):
            sample([role], "mine", "", outcome=outcome)
    print(f"Press on won {results['wins']}/{results['fights']} encounters.")


if __name__ == "__main__":
    import sys

    if sys.argv[1:] in (["--balance"], ["--balance-hard"]):
        balance(hard=sys.argv[1] == "--balance-hard")
    else:
        unittest.main()
