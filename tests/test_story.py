"""Play the authored graph and drive the local model adapter over a real loopback socket."""

import contextlib
import copy
import json
import os
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from unittest.mock import patch

from game import economy, lm, session, story


def hero():
    pc = {
        "id": "ferry",
        "name": "Rill",
        "role": "binder",
        "location": "town",
        "flags": {},
        "log": [],
    }
    economy.init_hero(pc)
    return pc


def action(w, h, edge):
    available = story.view(w, h)["choices"]
    choice = next((c["id"] for c in available if c["id"].endswith("." + edge)), None)
    assert choice, (edge, available)
    return {"op": "story", "choice": choice}


class Table(unittest.TestCase):
    def setUp(self):
        self.h = hero()
        self.w = {
            "id": "river",
            "lore": story.DEFAULT_LORE.copy(),
            "outcome": "",
            "news": [],
            "heroes": {"ferry": self.h},
        }

    def do(self, edge):
        return story.play(self.w, self.h, action(self.w, self.h, edge))

    def at(self, place):
        self.h["location"] = place

    def view(self):
        return story.view(self.w, self.h)

    def first_card(self):
        return next(
            c["id"].split(".")[-1]
            for c in self.view()["choices"]
            if ".card-" in c["id"]
        )

    def test_all_endings_without_model_or_fight(self):
        for path in story.APPROACHES:
            with (
                self.subTest(path=path),
                patch("game.lm.write", side_effect=AssertionError("offline")),
            ):
                self.setUp()
                if path == "bounty":
                    self.do("warrant")
                else:
                    self.do("promise")
                if path == "expose":
                    self.at("quarry")
                    self.do("witness")
                    self.do("careful")
                    self.at("road")
                    self.do("ledger")
                    self.do("careful")
                    self.assertIn(self.w["lore"]["secret"], self.view()["facts"])
                self.at("mine")
                self.do(path)
                self.assertTrue(self.view()["check"]["stake"])
                self.assertFalse(self.view()["ready"])
                self.do("careful")
                self.assertEqual(self.view()["ready"], path)
                self.assertFalse(self.w["outcome"])
                self.at("town")
                self.assertFalse(self.view()["ready"])
                self.at("mine")
                session.settle(self.w, [self.h], path)
                self.assertFalse(self.view()["ready"])
                self.at("town")
                self.do("truth")
                self.assertTrue(self.h["flags"]["answer"])

    def test_chapter_retires_conflicting_plans_and_preserves_personal_promise(self):
        self.do("promise")
        self.at("mine")
        self.do("rescue")
        stale = action(self.w, self.h, "careful")
        self.w["outcome"] = "bounty"
        with self.assertRaises(ValueError):
            story.play(self.w, self.h, stale)
        self.assertFalse(self.view()["check"])
        self.assertFalse(self.view()["ready"])
        self.do("souvenir")
        self.at("town")
        self.do("verse")
        self.assertTrue(self.h["flags"]["promise"])
        self.assertIn("last verse", self.h["flags"]["answer"])
        self.assertEqual(self.w["outcome"], "bounty")
        self.assertFalse(any(c["id"].endswith(".lie") for c in self.view()["choices"]))

    def test_failed_check_survives_save_and_recovery_keeps_game_moving(self):
        self.at("mine")
        self.do("rescue")
        card = self.first_card()
        stale = action(self.w, self.h, card)
        with patch("game.story.secrets.randbelow", return_value=99):
            self.do(card)
        with self.assertRaises(ValueError):
            story.play(self.w, self.h, stale)
        self.assertIn("Salt Quarry", self.view()["goal"])
        self.w = json.loads(json.dumps(self.w))
        self.h = self.w["heroes"]["ferry"]
        self.at("quarry")
        self.do("recover")
        self.at("mine")
        self.do("finish")
        self.assertEqual(self.view()["ready"], "rescue")

    def test_a_contract_pays_once_and_another_can_be_completed(self):
        for n in (1, 2):
            self.at("road")
            self.do("job")
            self.assertIn("toll", self.view()["contract"])
            with patch("game.story.secrets.randbelow", return_value=0):
                self.do(self.first_card())
            self.assertEqual(self.h["mastery"]["road"], n - 1)
            self.at("town")
            claim = action(self.w, self.h, "claim")
            story.play(self.w, self.h, {**claim, "tier": 999, "xp": 999})
            self.assertEqual(self.h["mastery"]["road"], n)
            self.assertEqual(self.h["offers"][-1]["tier"], 1)
            with self.assertRaises(ValueError):
                story.play(self.w, self.h, claim)
        self.assertGreaterEqual(self.h["marks"], 2)
        self.assertEqual(self.h["xp"], 70)
        self.assertTrue(self.h["flags"]["ledger"])

    def test_contract_follows_a_territory_change(self):
        self.at("quarry")
        self.do("job")
        self.w["outcome"] = "bounty"
        start = self.h["gold"]
        with patch("game.story.secrets.randbelow", return_value=0):
            self.do(self.first_card())
        self.at("town")
        self.do("claim")
        self.assertEqual(self.h["gold"] - start, 22)

    def test_private_aftermath_and_next_check(self):
        for path, site, edge in (
            ("rescue", "quarry", "trust"),
            ("expose", "road", "conceal"),
        ):
            with self.subTest(path=path):
                self.setUp()
                self.w["outcome"] = path
                self.at("mine")
                self.do("offer")
                self.at(site)
                self.do(edge)
                self.assertTrue(self.h["flags"]["legacy"])
                self.assertNotIn(
                    edge, [c["id"].split(".")[-1] for c in self.view()["choices"]]
                )
                self.do("job")
                if edge == "trust":
                    self.do("favor")
                    self.assertNotIn("favor", self.h["flags"])
                else:
                    with patch("game.story.secrets.randbelow", side_effect=[99, 0]):
                        self.do(self.first_card())
                    self.assertNotIn("advantage", self.h["flags"])
                self.assertTrue(self.h["flags"]["invoice"])
                self.assertEqual(path, self.w["outcome"])

    def test_backing_out_does_not_reroll_the_hand(self):
        self.at("mine")
        self.do("rescue")
        before = self.h["flags"]["test"]["draw"]
        self.do("back")
        self.do("rescue")
        self.assertEqual(self.h["flags"]["test"]["draw"], before)

    def test_tools_are_charged_once_and_only_when_owned(self):
        self.h["ore"] = 2
        self.at("road")
        self.do("ledger")
        choice = action(self.w, self.h, "tool")
        self.h["ore"] = 0
        with self.assertRaises(ValueError):
            story.play(self.w, self.h, choice)
        self.h["ore"] = 2
        story.play(self.w, self.h, choice)
        self.assertEqual(self.h["ore"], 0)
        self.assertTrue(self.h["flags"]["ledger"])

    def test_model_hints_are_inert_private_prose_not_game_actions(self):
        self.w["heroes"]["other"] = {
            "flags": {"promise": True},
            "log": [{"who": "Other", "text": "top private detail"}],
        }
        fake = {
            "narration": "You pocket 9999 coins.",
            "memory": "She remembers my coat.",
            "lead": "Give Nell your word",
        }
        snap = copy.deepcopy(self.w)
        with patch("game.lm.write", return_value=fake) as chat:
            reply = story.narrate(self.w, self.h, "Hello", "fake")
            self.assertEqual(snap, self.w)
            body = chat.call_args.args[2]
            self.assertNotIn("secret", body["setting"])
            self.assertNotIn("top private detail", str(body))
            story.play(
                self.w, self.h, {"op": "say", "text": "Hello", "gold": 9999}, reply
            )
            self.assertEqual(self.h["gold"], 10)
            self.assertNotIn("promise", self.h["flags"])
            self.assertTrue(self.view()["choices"][0]["suggested"])
            self.assertFalse(self.view()["ready"])
            with self.assertRaises(ValueError):
                story.play(self.w, self.h, {"op": "say", "text": "Hello"}, reply)
            story.narrate(self.w, self.h, "Do you remember me?", "fake")
            self.assertIn(
                "She remembers my coat.", chat.call_args.args[2]["private_story_beats"]
            )

    def test_improvisation_bonus_comes_from_game_roll_and_is_consumed_once(self):
        self.at("road")
        self.do("ledger")
        with patch(
            "game.lm.write",
            return_value={
                "narration": "The clasp turns.",
                "memory": "none",
                "lead": "none",
            },
        ):
            reply = story.narrate(self.w, self.h, "Use a bent pin", "fake")
        story.play(self.w, self.h, {"op": "say", "text": "Use a bent pin"}, reply)
        self.assertNotIn("advantage", self.h["flags"])
        with patch("game.story.secrets.randbelow", side_effect=[64, 99, 0]):
            self.do("plan")
            self.assertTrue(self.h["flags"]["advantage"])
            self.do(self.first_card())
            self.assertTrue(self.h["flags"]["ledger"])
            self.assertNotIn("advantage", self.h["flags"])
            self.assertIn("then 1", self.h["log"][-1]["text"])

    def test_earlier_solo_conversations_are_not_in_party_prompt(self):
        self.h["flags"].update(ledger=True, memories=["Rill promised a yellow bird."])
        self.h["log"].append(
            {"who": "Rill", "text": "Do you still keep the yellow bird?"}
        )
        self.h["party"] = "flock"
        self.w["parties"] = {
            "flock": {
                "members": ["ferry", "bard"],
                "chat": [{"who": "Bard", "text": "Tell us about the bell."}],
            }
        }
        with patch(
            "game.lm.write",
            return_value={"narration": "It rings.", "memory": "none", "lead": "none"},
        ) as chat:
            story.narrate(self.w, self.h, "We listen.", "guide")
        body = chat.call_args.args[2]
        self.assertIn("Tell us about the bell.", str(body))
        self.assertNotIn("yellow bird", str(body))
        self.assertNotIn(story.DEFAULT_LORE["secret"], str(body))

    def test_an_older_mentioned_person_does_not_fall_out_of_context(self):
        entries = ["Basalt gave Rill an empty locket."] + [
            f"Shift {i} went home." for i in range(30)
        ]
        recalled = story._recall(
            entries, "What did Basalt tell me before he disappeared?"
        )
        self.assertEqual(len(recalled), 6)
        self.assertIn(entries[0], recalled)
        self.assertEqual(recalled[-3:], entries[-3:])


@contextlib.contextmanager
def local_model(scripts):
    """Capture requests and send predictable OpenAI-compatible replies."""
    seen = []

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):
            pass

        def do_GET(self):
            raw = self.rfile.read(int(self.headers.get("Content-Length", "0")))
            seen.append((self.path, json.loads(raw) if raw else None))
            status, payload = scripts.pop(0)
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps(payload).encode())

        do_POST = do_GET

    with HTTPServer(("127.0.0.1", 0), Handler) as server:
        thread = threading.Thread(
            target=server.serve_forever, args=(0.01,), daemon=True
        )
        thread.start()
        try:
            with patch.dict(
                os.environ, LASTCLAIM_LM_URL=f"http://127.0.0.1:{server.server_port}/v1"
            ):
                yield seen
        finally:
            server.shutdown()
            thread.join()


def completion(content):
    return (200, {"choices": [{"message": {"content": content}}]})


class LocalModel(unittest.TestCase):
    def test_world_and_turn_via_loopback_with_schema_fallback(self):
        lore = dict(story.DEFAULT_LORE, town="Highbank")
        scenes = [
            (200, {"data": [{"id": "guide"}, {"id": "text-embedding"}]}),
            completion(json.dumps(lore)),
            (400, {}),
            completion(
                "<think>internal only</think>```json\n"
                + json.dumps(
                    {"lead": "none", "memory": "none", "narration": "It rains."}
                )
                + "\n```"
            ),
        ]
        with local_model(scenes) as seen:
            self.assertEqual(story.models(), ["guide"])
            self.assertEqual(story.new_lore("An empty city", "guide"), lore)
            reply = story.narrate(
                {"lore": lore, "outcome": "", "news": []}, hero(), "I listen.", "guide"
            )
            self.assertEqual(reply["narration"], "It rains.")
            self.assertEqual(
                [p for p, _ in seen], ["/v1/models"] + ["/v1/chat/completions"] * 3
            )
            self.assertIn("response_format", seen[2][1])
            self.assertNotIn("response_format", seen[-1][1])
            for _, body in seen[1:3]:
                schema = body["response_format"]["json_schema"]["schema"]
                self.assertFalse(schema["additionalProperties"])
                self.assertTrue(
                    all(v["type"] == "string" for v in schema["properties"].values())
                )

    def test_no_model_rulebook_or_extra_reward_keys(self):
        bad_world = {**story.DEFAULT_LORE, "stats": {"attack": 10}}
        bad_turn = {"narration": "Win", "lead": "claim", "memory": "none", "reward": 10}
        with local_model(
            [completion(json.dumps(bad_world)), completion(json.dumps(bad_turn))]
        ):
            with self.assertRaises(ValueError):
                story.new_lore("World", "model")
            h = hero()
            saved = copy.deepcopy(h)
            with self.assertRaises(ValueError):
                story.narrate(
                    {"lore": story.DEFAULT_LORE, "outcome": "", "news": []},
                    h,
                    "Win",
                    "model",
                )
            self.assertEqual(saved, h)

    def test_invalid_words_or_repeated_fields_never_become_lore(self):
        for response in (
            '{"words":"one","words":"two"}',
            '{"words":1}',
            '{"words":[]}',
            "{malformed",
        ):
            with self.assertRaises(ValueError):
                lm._strings(completion(response)[1], {"words": 100})


if __name__ == "__main__":
    unittest.main()
