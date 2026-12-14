"""Exercise shared repairs, pressure and site bonuses independently of loot RNG."""

import copy
import json
import unittest

from game import projects, story


def crew():
    return {
        hid: {
            "id": hid,
            "name": name,
            "ore": 3,
            "gold": 0,
            "marks": 0,
            "location": "town",
            "log": [],
        }
        for hid, name in [("first", "Rill"), ("second", "Sable"), ("third", "Mint")]
    }


class PublicWorks(unittest.TestCase):
    def setUp(self):
        self.world = {
            "lore": {**story.DEFAULT_LORE, "quarry": "West Pit", "ada": "Alba"},
            "outcome": "",
            "news": ["The mine was settled."],
            "heroes": crew(),
        }
        self.a, self.b, self.c = self.world["heroes"].values()

    def board(self):
        return projects.view(self.world, self.a)

    def clear(self, site="quarry", team=None, times=1):
        for _ in range(times):
            line = projects.complete(self.world, team or [self.a], site)
        return line

    def test_old_world_is_read_only_until_first_objective(self):
        old = copy.deepcopy(self.world)
        initial = self.board()
        self.assertEqual(initial["theme"]["id"], "salt")
        self.assertIsNone(initial["event"])
        self.assertTrue(all(row["progress"] == 0 for row in initial["sites"].values()))
        self.assertEqual(old, self.world)
        self.clear(times=3)
        fresh = projects.view(json.loads(json.dumps(self.world)), self.b)
        self.assertEqual(self.board(), fresh)
        self.assertEqual(fresh["event"]["site"], "quarry")
        self.assertEqual(self.a["ore"], 3)  # Restoration pays from the next clear.
        self.assertEqual(self.a["marks"], 0)

    def test_supply_cost_staleness_and_one_shipment_per_site(self):
        preview = self.board()["sites"]["quarry"]
        request = {"op": "contribute", "site": "quarry", "progress": 0}
        self.c["ore"] = preview["cost"] - 1
        self.assertFalse(
            projects.view(self.world, self.c)["sites"]["quarry"]["canDonate"]
        )
        with self.assertRaises(ValueError):
            projects.contribute(self.world, self.c, request)
        old = copy.deepcopy(self.world)
        for forged in (
            {"heroId": "second"},
            {"cost": 0},
            {"progress": False},
            {"progress": 0.0},
            {"site": ["road"]},
            {"site": "town"},
            {"progress": -1},
            {"gold": 200},
        ):
            with self.subTest(forged=forged), self.assertRaises(ValueError):
                projects.contribute(self.world, self.a, {**request, **forged})
        self.assertEqual(self.world, old)
        self.clear()
        with self.assertRaises(ValueError):
            projects.contribute(self.world, self.a, request)
        request["progress"] = 1
        projects.contribute(self.world, self.a, request)
        self.assertEqual(self.a["ore"], 3 - preview["cost"])
        self.assertEqual(self.b["ore"], 3)
        self.assertFalse(self.board()["sites"]["quarry"]["canDonate"])
        for progress in (1, 2):
            with self.assertRaises(ValueError):
                projects.contribute(
                    self.world, self.b, {**request, "progress": progress}
                )
        self.clear(team=[self.b])
        self.assertEqual(self.b["ore"], 3)
        self.assertEqual(self.world["projects"]["revision"], 3)

    def test_party_work_counts_once_and_benefits_late_arrivals(self):
        self.clear(team=[self.a, self.b], times=3)
        finished = self.board()["sites"]["quarry"]
        self.assertEqual(finished["progress"], 3)
        self.assertEqual(
            finished["contributors"],
            [{"name": "Rill", "count": 3}, {"name": "Sable", "count": 3}],
        )
        self.assertIn("Rill & Sable", self.world["news"][-1])
        self.clear(team=[self.c, self.b])
        self.assertEqual((self.a["ore"], self.b["ore"], self.c["ore"]), (3, 5, 5))
        self.assertEqual(self.board()["event"]["progress"], 1)
        self.clear(team=[self.a])
        self.assertEqual(self.board()["event"]["progress"], 0)
        self.assertIn("Mint & Sable & Rill", self.world["news"][-1])

    def test_busy_heroes_cannot_ship_and_donations_do_not_advance_pressure(self):
        self.clear(times=3)
        active = self.board()["event"]
        request = {"op": "contribute", "site": "road", "progress": 0}
        self.a["fight"] = "fight"
        self.a["party"] = "crew"
        self.world["parties"] = {"crew": {"vote": {"id": "vote"}}}
        for busy in ("fight", "party"):
            self.assertFalse(self.board()["sites"]["road"]["canDonate"])
            with self.assertRaises(ValueError):
                projects.contribute(self.world, self.a, request)
            del self.a[busy]
        projects.contribute(self.world, self.a, request)
        self.assertEqual(active, self.board()["event"])

    def test_pressure_pays_the_preview_then_expires_without_removing_work(self):
        for theme, unit, maximum in [
            ("salt", "ore", 3),
            ("ash", "gold", 12),
            ("tide", "marks", 2),
        ]:
            with self.subTest(theme=theme):
                world = copy.deepcopy(self.world)
                world["theme"] = theme
                h = world["heroes"]["second"]
                for site in ("road", "road", "road", "quarry", "quarry"):
                    projects.complete(world, [h], site)
                event = projects.view(world, h)["event"]
                self.assertEqual(event["pressure"], 2)
                self.assertEqual(event["reward"], f"+{maximum} {unit}")
                before = h[unit]
                projects.complete(world, [h], "road")
                self.assertEqual(
                    h[unit] - before, maximum + (4 if unit == "gold" else 0)
                )
                earned = h[unit]
                projects.complete(world, [h], "quarry")
                fresh = projects.view(world, h)
                self.assertEqual(h[unit], earned)
                self.assertTrue(fresh["sites"]["road"]["complete"])
                self.assertEqual(fresh["event"]["site"], "quarry")
                self.assertEqual(fresh["event"]["pressure"], 0)
                self.assertIn("withdrew", world["news"][-1])

    def test_mine_reward_alternates_and_watch_history_is_bounded(self):
        self.clear("mine", times=3)
        first = self.board()["event"]
        self.clear("mine")
        self.assertEqual(self.a["marks"], 0)
        self.assertIn("next in 1", self.board()["sites"]["mine"]["benefit"])
        self.clear("mine")
        self.assertEqual(self.a["marks"], 1)
        self.assertNotEqual(first["name"], self.board()["event"]["name"])
        self.clear("mine", times=100)
        self.assertEqual(self.a["marks"], 51)
        self.assertEqual(len(self.world["news"]), 10)
        self.assertEqual(self.world["news"][0], "The mine was settled.")
        self.assertIn("restored", self.world["news"][1])

    def test_public_brief_uses_current_outcome_and_public_names_only(self):
        self.a.update(location="mine", flags={"memories": ["secret plan"]})
        self.clear("mine", times=3)
        before = projects.brief(self.world, self.a)
        self.assertNotIn("Alba", str(before))
        self.world["outcome"] = "rescue"
        after = projects.brief(self.world, self.a)
        self.assertIn("Alba", after["here"])
        self.assertNotIn("secret plan", str(after))
        self.assertNotIn(self.world["lore"]["secret"], str(after))
        self.assertNotIn("first", str(after))
        self.assertEqual(len(after["restored"]), 1)


if __name__ == "__main__":
    unittest.main()
