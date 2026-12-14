"""Progression, personal rewards and loadouts.

All grants come from a completed server-side objective. Inventories only contain
card IDs, so a starter and last night's drop always scale alike.
"""

from __future__ import annotations

import math
import random
import time
from collections import Counter

from . import combat

LEVEL_CAP = 30
MASTERY = (0, 1, 3, 5, 8, 11, 14, 18, 22, 27)
COPY_LIMIT = 3
COMMISSION = 8
GATHER_SECONDS = 20
PIP_COST = 20
# Gold and ore per rank. Improving one pattern improves all its copies.
TEMPER = ((22, 2), (55, 6))
# The smith charges less when a hero can supply a pattern to copy.
NEW_PATTERN = (60, 8)
EXTRA_COPY = (35, 4)
RELICS = {
    "seal": {
        "name": "Saltwork Seal",
        "site": "quarry",
        "icon": "shield",
        "text": "Start each battle with 5 Guard.",
    },
    "hook": {
        "name": "Rigger’s Hook",
        "site": "quarry",
        "icon": "chain",
        "text": "Deal 3 extra damage to mechanisms and 1 extra to enemies.",
    },
    "lamp": {
        "name": "Watchlight",
        "site": "road",
        "icon": "eye",
        "text": "Draw an extra card in your opening hand.",
    },
    "coin": {
        "name": "Ferryman’s Coin",
        "site": "road",
        "icon": "coin",
        "text": "Your first attack each battle deals 4 extra damage.",
    },
    "clapper": {
        "name": "Clapper of Saint Orra",
        "site": "mine",
        "icon": "bell",
        "text": "Once per battle, a full block silences the next summon.",
    },
    "fork": {
        "name": "Choirmaster’s Fork",
        "site": "mine",
        "icon": "music",
        "text": "Repeat the first Guard card you play each battle.",
    },
}
SITES = ("quarry", "road", "mine")
SPECIALTY = {"quarry": "Guard", "road": "Attack", "mine": "Arcane"}


def _pool(role: str) -> list[str]:
    return [k for k, v in combat.CARDS.items() if v.get("role", "any") in ("any", role)]


def init_hero(h: dict) -> None:
    starter = list(combat.STARTERS[h["role"]])
    reserve = [cid for cid in _pool(h["role"]) if cid not in starter]
    # Let a new player tailor the deck before ever earning a reward.
    reserve.sort(key=lambda cid: combat.CARDS[cid].get("role") != h["role"])
    h.update(
        level=1,
        xp=0,
        gold=10,
        ore=1,
        marks=0,
        deck=starter,
        collection=starter + reserve[:2],
        upgrades={},
        relics=[],
        relic="",
        offers=[],
        companion=False,
        hired=False,
        loadouts={},
        mastery=dict.fromkeys(SITES, 0),
        mining=1,
        gathers=0,
        gather_at=0,
    )


def _tier(clears: int) -> int:
    return sum(clears >= threshold for threshold in MASTERY)


def tier_for(hero: dict, site: str) -> int:
    """Return the highest unlocked difficulty without building a gear preview."""
    return _tier(hero["mastery"][site])


def _purse(tier: int) -> dict:
    return {
        "xp": 35 + 4 * (tier - 1),
        "gold": 15 + 3 * (tier - 1),
        "chance": 16 + 2 * (tier - 1),
    }


def _offer(h: dict, rng: random.Random, site: str) -> list[str]:
    """One class pick, one site specialty and one wild pick, if available."""
    pool = _pool(h["role"])
    copies = Counter(h["collection"])
    picks = []
    for key, value in (("role", h["role"]), ("type", SPECIALTY[site]), (None, None)):
        if not pool:
            break
        # Always favor a useful copy over a capped one, even across specialities.
        available = [cid for cid in pool if copies[cid] < COPY_LIMIT] or pool
        preferred = [cid for cid in available if combat.CARDS[cid].get(key) == value]
        subset = preferred or available
        pick = rng.choice([cid for cid in subset if not copies[cid]] or subset)
        picks.append(pick)
        pool.remove(pick)
    return picks


def grant(h: dict, site: str, tier: int, seed: int, *, bonus: bool = False) -> str:
    """Pay one verified victory or completed contract. Caller handles deduplication."""
    if site not in SITES or type(tier) is not int or not 1 <= tier <= len(MASTERY):
        raise ValueError("Unknown reward source.")
    number = sum(h["mastery"].values()) + 1
    rng = random.Random(f"{seed}|{h['id']}|{number}|{site}")
    purse = _purse(tier)
    rate = 2 if bonus else 1
    xp, gold = purse["xp"] * rate, purse["gold"] * rate
    start_level = h["level"]
    if start_level < LEVEL_CAP:
        levels, h["xp"] = divmod(h["xp"] + xp, 100)
        h["level"] = min(LEVEL_CAP, start_level + levels)
        if h["level"] == LEVEL_CAP:
            h["xp"] = 0

    h["gold"] += gold
    h["marks"] += rate
    h["ore"] += rate
    h["mastery"][site] += 1
    lines = [
        f"+{gold} gold",
        f"+{rate} mark" + ("s" if rate > 1 else ""),
        f"+{rate} ore",
    ]
    if start_level < LEVEL_CAP:
        lines.insert(0, f"+{xp} XP")
    if start_level < h["level"]:
        lines.append(f"Reached level {h['level']}")
    if h["mastery"][site] in MASTERY:
        lines.append(f"Tier {_tier(h['mastery'][site])} open")

    if rng.randrange(100) < purse["chance"] * rate:
        relic = rng.choice([k for k, v in RELICS.items() if v["site"] == site])
        name = RELICS[relic]["name"]
        if relic in h["relics"]:
            h["ore"] += 3
            h["marks"] += 1
            lines.append(f"Spare {name} salvaged for 3 ore and 1 mark")
        else:
            h["relics"].append(relic)
            lines.append(f"Found {name}")
    h["offers"].append(
        {"id": str(number), "site": site, "tier": tier, "cards": _offer(h, rng, site)}
    )
    return " · ".join(lines)


def _spend(h: dict, gold: int, ore: int = 0) -> None:
    if h["gold"] < gold or h["ore"] < ore:
        raise ValueError("You lack the gold or ore for that.")
    h["gold"] -= gold
    h["ore"] -= ore


def _choose(h: dict, a: dict) -> str:
    if not h["offers"] or h["offers"][0]["id"] != a.get("offer"):
        raise ValueError("That reward is no longer available.")
    offer = h["offers"][0]
    cid = a.get("card")
    if cid == "salvage":
        h["gold"] += 10
        h["ore"] += 2
        result = "Salvaged for 10 gold and 2 ore."
    else:
        if cid not in offer["cards"]:
            raise ValueError("Choose a card from this offer.")
        if h["collection"].count(cid) >= COPY_LIMIT:
            raise ValueError(
                "You own every copy. Choose another card or salvage the offer."
            )
        h["collection"].append(cid)
        result = f"{combat.CARDS[cid]['name']} added to your reserve."
    h["offers"].pop(0)
    return result


def _gather(h: dict, outcome: str) -> str:
    if h["location"] not in ("quarry", "mine"):
        raise ValueError("Travel to the quarry or mine to dig.")
    now = time.time()
    if h["gather_at"] > now:
        raise ValueError("Let the dust settle before mining again.")
    rich = outcome == "rescue" and h["location"] == "mine"
    qty = 2 + (h["mining"] - 1) // 3 + (2 if rich else 0)
    h["ore"] += qty
    h["gathers"] += 1
    h["gather_at"] = now + GATHER_SECONDS
    rank_up = h["gathers"] % 4 == 0 and h["mining"] < 10
    if rank_up:
        h["mining"] += 1
    result = (
        f"Mined {qty} ore."
        if not rich
        else f"Mined {qty} ore from the rescued crew’s seam."
    )
    return result + (f" Mining rank {h['mining']}." if rank_up else "")


def manage(h: dict, action: dict, outcome: str = "") -> str:
    """Handle an out-of-battle request using prices and ownership in the save."""
    move = action.get("move")
    cid = action.get("card")
    rid = action.get("relic")
    if move == "choose":
        return _choose(h, action)
    if move == "gather":
        return _gather(h, outcome)
    if move == "swap":
        old = action.get("out")
        if old not in h["deck"] or cid not in h["collection"]:
            raise ValueError("Pick an active card and a card from your reserve.")
        if h["collection"].count(cid) <= h["deck"].count(cid):
            raise ValueError("Every copy of that card is already in play.")
        h["deck"][h["deck"].index(old)] = cid
        return f"Replaced {combat.CARDS[old]['name']} with {combat.CARDS[cid]['name']}."
    if move == "upgrade":
        if cid not in h["collection"]:
            raise ValueError("You have not learned this pattern.")
        rank = h["upgrades"].get(cid, 0)
        if (
            rank >= len(TEMPER)
            or type(action.get("rank")) is not int
            or rank != action["rank"]
        ):
            raise ValueError("Check the current card rank before upgrading.")
        _spend(h, *TEMPER[rank])
        h["upgrades"][cid] = rank + 1
        return f"Every {combat.CARDS[cid]['name']} is now +{rank + 1}."
    if move == "craft":
        if cid not in _pool(h["role"]):
            raise ValueError("That card does not belong to your calling.")
        copies = h["collection"].count(cid)
        if (
            copies >= COPY_LIMIT
            or type(action.get("copies")) is not int
            or copies != action["copies"]
        ):
            raise ValueError("Check your current copies before crafting.")
        _spend(h, *(EXTRA_COPY if copies else NEW_PATTERN))
        h["collection"].append(cid)
        return f"Crafted {combat.CARDS[cid]['name']} for your reserve."
    if move == "commission":
        if not isinstance(rid, str) or rid not in RELICS or rid in h["relics"]:
            raise ValueError("Choose a relic you do not own.")
        if h["marks"] < COMMISSION:
            raise ValueError(f"A commission takes {COMMISSION} maker’s marks.")
        h["marks"] -= COMMISSION
        h["relics"].append(rid)
        return f"Forged {RELICS[rid]['name']}. Equip it to use its effect."
    if move == "equip":
        if rid != "" and rid not in h["relics"]:
            raise ValueError("That relic is not in your pack.")
        h["relic"] = rid
        return f"Equipped {RELICS[rid]['name']}." if rid else "Removed your relic."
    if move == "companion":
        if not h["hired"]:
            _spend(h, PIP_COST)
            h["hired"] = True
        h["companion"] = not h["companion"]
        return "Pip joins the next fight." if h["companion"] else "Pip stays in camp."
    if move in ("save", "load"):
        slot = action.get("slot")
        if slot not in ("1", "2", "3"):
            raise ValueError("Unknown loadout slot.")
        if move == "save":
            h["loadouts"][slot] = {"deck": list(h["deck"]), "relic": h["relic"]}
            return f"Deck and relic saved to slot {slot}."
        saved = h["loadouts"].get(slot)
        if not saved:
            raise ValueError("Save a loadout first.")
        h.update(deck=list(saved["deck"]), relic=saved["relic"])
        return f"Equipped loadout {slot}."
    raise ValueError("Unknown equipment action.")


def view(h: dict) -> dict:
    cards = {}
    owned = Counter(h["collection"])
    for cid in _pool(h["role"]):
        rank = h["upgrades"].get(cid, 0)
        entry = dict(combat.card_info(cid, h), rank=rank, upgrade=None)
        if owned[cid] < COPY_LIMIT:
            gold, ore = EXTRA_COPY if owned[cid] else NEW_PATTERN
            entry["craft"] = {"gold": gold, "ore": ore, "copies": owned[cid]}
        if rank < len(TEMPER):
            future = {**h, "upgrades": {**h["upgrades"], cid: rank + 1}}
            preview = combat.card_info(cid, future)
            gold, ore = TEMPER[rank]
            entry["upgrade"] = {"gold": gold, "ore": ore, "text": preview["text"]}
        cards[cid] = entry

    sites = {}
    for site, count in h["mastery"].items():
        tier = _tier(count)
        sites[site] = dict(
            tier=tier,
            **_purse(tier),
            next=MASTERY[tier] if tier < len(MASTERY) else None,
            relics=[k for k, v in RELICS.items() if v["site"] == site],
        )
    return {
        "sites": sites,
        "purses": [_purse(tier) for tier in range(1, len(MASTERY) + 1)],
        "relics": {k: dict(v) for k, v in RELICS.items()},
        "cards": cards,
        "commission": COMMISSION,
        "copy_limit": COPY_LIMIT,
        "level_cap": LEVEL_CAP,
        "pip_cost": PIP_COST,
        "gather_in": max(0, math.ceil(h["gather_at"] - time.time())),
    }
