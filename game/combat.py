"""Turn-based encounters. State and the next shuffle survive a JSON round trip.

A player order calls exactly the same move functions as a manual turn. No part
of battle generation, intent selection, card resolution or autoplay calls a DM.
"""

from __future__ import annotations

import hashlib
import random
from typing import Any

State = dict[str, Any]
DEBT_RULES = (
    "Blood Debt gives foes 25% more health and +2 damage against heroes. "
    "Each strike that wounds a hero adds +2 to future strikes, up to +8. "
    "Block or prevent every strike for one round to clear the debt. Burn does not count."
)
HAZARDS = {
    "smoke": "Choking smoke applies burn every second round.",
    "mail": "Ironclad foes start odd rounds with Guard.",
    "fury": "Foes hit harder every other round.",
}
SHELL_GUARD = 7
CINDER_BURN = 7
OMENS = {
    "salt": {
        "name": "The Salt Wake",
        "rule": (
            f"Each round the foe with the most health gains {SHELL_GUARD} Guard per living hero. "
            "Hit that foe with a 2-action card to strip all its Guard before damage."
        ),
    },
    "ash": {
        "name": "Ashfall",
        "rule": (
            f"If your first card each round is not a Guard card, you gain {CINDER_BURN} Burn. "
            "Block the burn or transfer it before the round ends."
        ),
    },
    "tide": {
        "name": "The Drowned Moon",
        "rule": (
            "Finish odd rounds with at least 1 action unspent or start the next round "
            "with only 1 action. Each hero must reach safety separately."
        ),
    },
}

# id, name, cost, type, icon, target, base potency, short rules text.
# All powers come from these templates, the owner's current level and their
# persistent upgrades. A later copy of the same card has identical power.
_COMMON = [
    ("strike", "Strike", 1, "Attack", "sword", "foe", 6, "Deal {} damage."),
    (
        "brace",
        "Brace",
        1,
        "Guard",
        "shield",
        "self",
        8,
        "Gain {} Guard. Keep a card for next round.",
    ),
    (
        "rope",
        "Cut the Rope",
        2,
        "Attack",
        "chain",
        "foe",
        7,
        "Deal {} damage. Double against mechanisms.",
    ),
    (
        "interpose",
        "Interpose",
        1,
        "Guard",
        "shield",
        "ally",
        9,
        "Give any ally {} Guard.",
    ),
    (
        "hush",
        "Hush",
        1,
        "Skill",
        "bell",
        "self",
        3,
        "Gain {} Guard. Stop the next summon. Exhaust.",
    ),
    ("quick", "Quick Jab", 0, "Attack", "sword", "foe", 3, "Deal {} damage."),
]
_WARDEN = [
    (
        "backlash",
        "Backlash",
        1,
        "Skill",
        "fire",
        "ally",
        10,
        "On a full block this round, strike back for {}.",
    ),
    (
        "ram",
        "Battering Ram",
        1,
        "Attack",
        "shield",
        "foe",
        5,
        "Deal {} plus half your Guard.",
    ),
    (
        "watch",
        "Night Watch",
        1,
        "Guard",
        "eye",
        "ally",
        6,
        "Grant {} Guard. Draw a card.",
    ),
]
_BINDER = [
    (
        "tether",
        "Red Thread",
        1,
        "Arcane",
        "chain",
        "foe",
        5,
        "Deal {}. Link for this round. Hits echo at half power.",
    ),
    (
        "siphon",
        "Siphon",
        1,
        "Arcane",
        "heart",
        "foe",
        5,
        "Deal {}. Heal yourself for half the hit.",
    ),
    (
        "transfer",
        "Turn the Curse",
        1,
        "Guard",
        "spark",
        "ally",
        8,
        "Grant {} Guard. Transfer an ally’s burn to all foes.",
    ),
]
_CANTOR = [
    (
        "echo",
        "Reprise",
        1,
        "Arcane",
        "music",
        "copy",
        3,
        "Copy the last 0–1 cost play. Gain {} Guard.",
    ),
    (
        "verse",
        "First Verse",
        1,
        "Attack",
        "music",
        "foe",
        5,
        "Deal {} and draw a card.",
    ),
    (
        "refrain",
        "Refrain",
        1,
        "Guard",
        "music",
        "ally",
        6,
        "Grant {} Guard and 2 to every other ally.",
    ),
]
_REWARDS = {
    "any": [
        (
            "leech",
            "Blood Tithe",
            2,
            "Attack",
            "heart",
            "foe",
            12,
            "Deal {}. Heal for 5.",
        ),
        (
            "flash",
            "Lantern Flash",
            0,
            "Guard",
            "star",
            "ally",
            4,
            "Grant {} Guard and draw a card. Exhaust.",
        ),
        (
            "break",
            "Fracture",
            1,
            "Attack",
            "pick",
            "foe",
            6,
            "Strip all Guard, then deal {}.",
        ),
        (
            "ember",
            "Ashfall",
            2,
            "Arcane",
            "fire",
            "foe",
            8,
            "Deal {} to one foe and 5 to the others.",
        ),
    ],
    "warden": [
        (
            "bastion",
            "Bastion",
            2,
            "Guard",
            "crown",
            "ally",
            14,
            "Grant {} Guard and 10 retaliation this round.",
        ),
        (
            "wall",
            "Iron Oath",
            1,
            "Attack",
            "shield",
            "foe",
            4,
            "Deal {} and gain 5 Guard.",
        ),
        (
            "reprisal",
            "Reprisal",
            2,
            "Attack",
            "sword",
            "foe",
            11,
            "Deal {} plus your Guard. Lose all Guard.",
        ),
    ],
    "binder": [
        (
            "pyre",
            "Grave Pyre",
            1,
            "Arcane",
            "fire",
            "foe",
            4,
            "Deal {}. Apply 4 burn at round end.",
        ),
        (
            "rite",
            "Chain Rite",
            0,
            "Arcane",
            "chain",
            "foe",
            2,
            "Deal {}. Link this round. Exhaust.",
        ),
        (
            "unravel",
            "Unravel",
            2,
            "Arcane",
            "spark",
            "foe",
            13,
            "Deal {}. Deal 6 more to a linked target.",
        ),
    ],
    "cantor": [
        (
            "finale",
            "Finale",
            2,
            "Arcane",
            "music",
            "foe",
            11,
            "Deal {} plus 4 per card you played this turn.",
        ),
        (
            "chord",
            "Open Chord",
            0,
            "Skill",
            "music",
            "ally",
            3,
            "Heal {}. Draw a card. Exhaust.",
        ),
        (
            "choir",
            "Full Choir",
            2,
            "Guard",
            "users",
            "ally",
            9,
            "Grant {} Guard and heal 4 to all allies.",
        ),
    ],
}
STARTERS = {
    "warden": [
        "strike",
        "strike",
        "brace",
        "interpose",
        "interpose",
        "rope",
        "hush",
        "quick",
        "backlash",
        "ram",
        "ram",
        "watch",
    ],
    "binder": [
        "strike",
        "strike",
        "brace",
        "interpose",
        "rope",
        "hush",
        "quick",
        "tether",
        "tether",
        "siphon",
        "siphon",
        "transfer",
    ],
    "cantor": [
        "strike",
        "brace",
        "interpose",
        "rope",
        "hush",
        "quick",
        "echo",
        "echo",
        "verse",
        "verse",
        "refrain",
        "refrain",
    ],
}
CARDS: dict[str, State] = {}
for _role, _rows, _bonus in [
    ("any", _COMMON, False),
    ("warden", _WARDEN, False),
    ("binder", _BINDER, False),
    ("cantor", _CANTOR, False),
    *((role, rows, True) for role, rows in _REWARDS.items()),
]:
    for _cid, _name, _cost, _kind, _icon, _aim, _power, _template in _rows:
        CARDS[_cid] = {
            "id": _cid,
            "name": _name,
            "role": _role,
            "cost": _cost,
            "type": _kind,
            "icon": _icon,
            "aim": _aim,
            "power": _power,
            "text": _template.format(_power),
            "template": _template,
            "bonus": _bonus,
        }


def card_info(card_id: str, hero: State) -> State:
    info = CARDS[card_id].copy()
    upgrade = hero.get("upgrades", {}).get(card_id, 0)
    info["power"] += (hero.get("level", 1) - 1) // 3 + 2 * upgrade
    info["text"] = info.pop("template").format(info["power"])
    info["upgrade"] = upgrade
    return info


def _unit(key, name, hp, kind, role=""):
    return {
        "id": key,
        "name": name,
        "hp": hp,
        "max_hp": hp,
        "kind": kind,
        "role": role,
        "guard": 0,
        "burn": 0,
        "link": False,
        "counter": 0,
        "ap": 0,
        "done": False,
        "intent": "",
        "target": "",
        "damage": 0,
        "plan": "",
    }


def _alive(units):
    return [u for u in units if u["hp"] > 0]


def _targets(f, aim, p):
    if aim == "foe":
        return _alive(f["enemies"])
    if aim == "ally":
        return _alive(f["allies"])
    return [p]


def _player(f, hid):
    for p in f["allies"]:
        if p["id"] == hid and p["kind"] == "hero":
            return p
    raise ValueError("You aren’t in this fight.")


def _log(f, message):
    f["log"].append(message)
    del f["log"][:-55]


def _draw(f, p, n):
    for _ in range(n):
        if not p["pile"]:
            p["pile"], p["discard"] = p["discard"], []
            random.Random(f"{f['seed']}/{p['id']}/{p['shuffle']}").shuffle(p["pile"])
            p["shuffle"] += 1
        if not p["pile"] or len(p["hand"]) >= 8:
            break
        p["hand"].append(p["pile"].pop())


def _spawn(f, key, name, base, kind, *, shared=True):
    n = len(f["members"]) if shared else 1
    growth = 1 + (f["tier"] - 1) * 0.18 + max(0, f["tier"] - 5) * 0.17
    # Cooperative bosses face several hands of coordinated interrupts.
    party_factor = 0.17 if kind == "boss" else 0.04
    hp = round(base * n * growth * (1 + (n - 1) * party_factor))
    if f.get("hard") and kind not in ("winch", "bell"):
        hp = round(hp * 1.25)
    f["enemies"].append(_unit(key, name, hp, kind))


def new_fight(
    heroes: list[State],
    site: str,
    tier: int,
    approach: str,
    lore: State,
    outcome: str,
    seed: int,
    *,
    hard: bool = False,
    omen: str = "",
) -> State:
    if type(hard) is not bool:
        raise ValueError("Hard mode must be on or off.")
    if not isinstance(omen, str) or (omen and omen not in OMENS):
        raise ValueError("Choose an available omen.")
    if omen and hard:
        raise ValueError("Choose either an omen or Blood Debt.")
    if omen and (
        approach or (site == "mine" and outcome not in ("bounty", "rescue", "expose"))
    ):
        raise ValueError("Omens only affect regular hunts.")
    if not 1 <= len(heroes) <= 4 or type(tier) is not int or not 1 <= tier <= 10:
        raise ValueError("Invalid party size or danger tier.")
    if site != "mine" and approach:
        raise ValueError("Only the mine has a decisive encounter.")
    if len({h["id"] for h in heroes}) != len(heroes):
        raise ValueError("Party contains duplicate heroes.")
    if site not in ("quarry", "road", "mine") or approach not in (
        "",
        "bounty",
        "rescue",
        "expose",
    ):
        raise ValueError("Unknown encounter.")
    f = {
        "id": hashlib.sha256(str(seed).encode()).hexdigest()[:20],
        "seed": seed,
        "status": "active",
        "round": 1,
        "site": site,
        "tier": tier,
        "hard": hard,
        "omen": omen,
        "debt": 0,
        "approach": approach,
        "members": [h["id"] for h in heroes],
        "allies": [],
        "enemies": [],
        "log": [],
        "plays": [],
        "repeat": "",
        "silence": False,
        "listen": False,
        "added": 0,
        "outcome": outcome,
        "title": lore.get(site, site.title()),
        "objective": "Defeat all foes.",
        "hint": "",
    }
    if hard:
        _log(f, DEBT_RULES)
    if omen:
        _log(f, OMENS[omen]["rule"])
    for h in heroes:
        role = h["role"]
        relic = h.get("relic", "")
        p = _unit(
            h["id"],
            h["name"],
            {"warden": 36, "binder": 33, "cantor": 33}[role]
            + (h.get("level", 1) - 1) * 2,
            "hero",
            role,
        )
        p.update(
            pile=[],
            hand=[],
            discard=list(h.get("deck", STARTERS[role])),
            shuffle=0,
            exhausted=[],
            played=0,
            relic=relic,
            used=False,
            retain=False,
            level=h.get("level", 1),
            upgrades=h.get("upgrades", {}).copy(),
            companion=bool(h.get("companion")),
            guard=5 if relic == "seal" else 0,
        )
        f["allies"].append(p)
    if site == "quarry":
        _spawn(f, "stone", lore.get("quarry_foe", "Saltbound"), 33, "quarry")
        f["hint"] = "Guard the heavy swing. The quarry beast rests after it strikes."
    elif site == "road":
        _spawn(f, "tithe", lore.get("road_foe", "Tithe Collector"), 26, "road")
        _spawn(f, "torch", "Lantern bearer", 13, "add")
        f["hint"] = "The lantern bearer inflicts burn. Stop it early or move the curse."
    elif approach == "rescue":
        ada = lore.get("ada", "Ada")
        boss = lore.get("boss", "Foreman Voss")
        _spawn(f, "overseer", boss, 49, "boss")
        _spawn(f, "winch", "Cage winch", 7, "winch")
        _spawn(f, "bell", "Shift bell", 11, "bell", shared=False)
        f["allies"].append(_unit("ada", ada, 8 + 2 * (tier - 1), "ada"))
        f["listen"] = not any(h.get("flags", {}).get("whistle") for h in heroes)
        f["objective"] = f"Save {ada}. Break the winch and defeat {boss}."
        f["hint"] = (
            "Listen for 1 action to delay the first strike on the cage."
            if f["listen"]
            else f"The whistle draws attention away from {ada} for one round."
        )
        if not f["listen"]:
            _log(f, f"{ada} taps back the missing beat. The cage is safe this round.")
    elif approach == "expose":
        _spawn(f, "overseer", lore.get("boss", "Foreman Voss"), 45, "boss")
        _spawn(f, "ledger", "Company censor", 15, "road")
        f["objective"] = "Defeat both officials to release the ledger to the workers."
        f["hint"] = "The ledger shocks the foreman into losing the first attack."
    elif approach == "bounty":
        _spawn(f, "returned", lore.get("ada", "Ada"), 46, "boss")
        _spawn(f, "bell", "Mourning bell", 11, "bell", shared=False)
        f["objective"] = "Defeat the returned singer to take the company's bounty."
        f["hint"] = (
            "Destroy the bell or silence its call. The singer is the only required target."
        )
    else:
        name, escort = {
            "bounty": ("Salt revenant", "Widow’s grief"),
            "rescue": ("Debt collector", "Company bailiff"),
            "expose": ("Strikebreaker", "Blackleg"),
        }.get(outcome, ("Mine warden", "Pit guard"))
        _spawn(f, "foreman", name, 45, "boss")
        if outcome == "bounty":
            _spawn(f, "bell", escort, 14, "bell")
            f["hint"] = (
                "The mourning bell still calls the dead. Silence it or destroy it."
            )
        elif outcome == "expose":
            _spawn(f, "torch", escort, 14, "add")
            f["hint"] = "The strikebreakers bring fire. Guard or transfer their burn."
        else:
            _spawn(f, "escort", escort, 14, "add")
            f["hint"] = "The bailiff shields the collector each round until defeated."

    # Repeated, high-tier hunts rotate one visible modifier. No level scaling
    # to the player. A familiar tier remains easier as a hero improves.
    f["hazard"] = random.Random(seed).choice(list(HAZARDS)) if tier >= 3 else ""
    if f["hazard"]:
        _log(f, HAZARDS[f["hazard"]])
    if len(heroes) > 1 and site == "mine":
        _log(
            f,
            "Boss attacks scorch other heroes each round. Block or transfer the burn.",
        )
    _start_round(f)
    return f


def _enemy(f, key):
    return next((e for e in _alive(f["enemies"]) if e["id"] == key), None)


def _harm(u, damage):
    absorbed = min(damage, u["guard"])
    u["guard"] -= absorbed
    u["hp"] = max(0, u["hp"] - damage + absorbed)
    return damage - absorbed


def _resolve(f):
    if not _alive([p for p in f["allies"] if p["kind"] == "hero"]) or any(
        a["kind"] == "ada" and a["hp"] <= 0 for a in f["allies"]
    ):
        f["status"] = "lost"
    elif f["approach"] in ("bounty", "rescue"):
        if not any(e["kind"] in ("boss", "winch") for e in _alive(f["enemies"])):
            f["status"] = "won"
    elif not _alive(f["enemies"]):
        f["status"] = "won"
    if f["status"] != "active":
        _log(f, "Victory." if f["status"] == "won" else "The party withdraws.")
        return True
    return False


def _aim(f, e, target, amount):
    burn = " + 3 burn if hit" if e["id"] == "torch" else ""
    e.update(
        plan="hit",
        intent=f"Strike {target['name']} for {amount}{burn}",
        damage=amount,
        target=target["id"],
    )


def _omen_hint(f, hero):
    omen = f.get("omen")
    if not omen:
        return ""
    if omen == "salt":
        foe = _enemy(f, f["shell"])
        if not foe or not foe["guard"]:
            return "Salt shell broken this round."
        return f"{foe['name']} · Use a 2-action hit to break {foe['guard']} Guard."
    if not hero["hp"]:
        return "Your companions face the omen."
    if omen == "ash":
        if not hero["played"] and not hero["done"]:
            return f"Open with a Guard card or gain {CINDER_BURN} Burn."
        return (
            f"{hero['burn']} Burn before strikes."
            if hero["burn"]
            else "Clear of the cinders."
        )
    if f["round"] % 2 == 0:
        return (
            "High tide · Started with 1 action."
            if hero["swept"]
            else "High tide · Safe."
        )
    if hero["done"]:
        return (
            "Swept away · 1 action next round."
            if hero["swept"]
            else "Safe · Full actions next round."
        )
    if not hero["ap"]:
        return "Swept away · 1 action next round."
    return "Keep 1 action unspent or start next round with just 1."


def _start_round(f):
    r = f["round"]
    for unit in f["allies"] + f["enemies"]:
        unit.update(counter=0, link=False, target="", plan="", damage=0, intent="")
    if _resolve(f):
        return
    heroes = [p for p in _alive(f["allies"]) if p["kind"] == "hero"]
    for p in heroes:
        actions = 3
        if f.get("omen") == "tide" and r % 2 == 0 and p["swept"]:
            actions = 1
            _log(f, f"High water costs {p['name']} two actions.")
        p.update(ap=actions, done=False, played=0, retain=False)
        _draw(f, p, 5 - len(p["hand"]) + int(r == 1 and p["relic"] == "lamp"))
    if f.get("omen") == "salt":
        foe = max(_alive(f["enemies"]), key=lambda e: e["hp"])
        f["shell"] = foe["id"]
        bonus = SHELL_GUARD * len(heroes)
        foe["guard"] += bonus
        _log(f, f"Salt encases {foe['name']} in {bonus} Guard.")
    # Rotate pressure rather than multiplying a single blow by party size.
    scale = f["tier"] - 1
    if f["hazard"] == "smoke" and r % 2 == 0:
        for p in heroes:
            p["burn"] += 2 + scale // 2
    if f["hazard"] == "mail" and r % 2 == 1:
        for e in _alive(f["enemies"]):
            e["guard"] += 2 + scale // 2
    if _enemy(f, "escort") and _enemy(f, "foreman"):
        _enemy(f, "foreman")["guard"] += 3 + scale // 2
    for i, e in enumerate(_alive(f["enemies"])):
        target = heroes[(r + i - 1) % len(heroes)]
        kind = e["kind"]
        if kind == "winch":
            e["intent"] = "Keeps the cage exposed"
        elif kind == "bell":
            if r % 2 == 0:
                e.update(plan="summon", intent="Summon reinforcements")
            else:
                e.update(plan="charge", intent="Summon next round")
        elif kind == "quarry" and r % 3 == 0:
            e.update(plan="shield", intent="Rest and gain 5 Guard")
        elif kind == "quarry":
            _aim(f, e, target, (7 if r % 3 == 1 else 15) + scale * 2)
        elif kind == "road":
            _aim(f, e, target, (7 if r % 2 else 11) + scale * 2)
        elif kind == "add":
            _aim(f, e, target, 4 + scale)
        elif f["approach"] == "expose" and r == 1:
            e["intent"] = "Stunned by the evidence"
        elif f["approach"] == "rescue" and r == 1 and not f["listen"]:
            e["intent"] = "Distracted by the whistle"
        elif f["approach"] == "rescue" and _enemy(f, "winch"):
            _aim(f, e, f["allies"][-1], 9 + scale * 2)
        else:
            _aim(f, e, target, (16 if r % 3 == 0 else 9) + scale * 2)
    # Allies in a group can afford more defense. Scale by number of
    # living heroes and keep the actual target's damage on the intent.
    for e in _alive(f["enemies"]):
        if e["damage"] and e["target"] != "ada":
            target = _player(f, e["target"])
            boost = 3 + scale if f["hazard"] == "fury" and r % 2 == 0 else 0
            strike = round((e["damage"] + boost) * (1 + 0.42 * (len(heroes) - 1)))
            # Lock damage when the intent is shown. A hit cannot unexpectedly
            # boost a second enemy during the same resolution phase.
            if f.get("hard"):
                strike += 2 + f["debt"]
            _aim(f, e, target, strike)
    if len(heroes) > 1:
        # A boss's off-target pressure keeps a large party involved. The
        # incoming points are already visible (and transferable) before play.
        for e in _alive(f["enemies"]):
            if e["kind"] == "boss" and e["damage"]:
                for h in heroes:
                    if h["id"] != e["target"]:
                        h["burn"] += 9 + scale
    if r >= 12:
        for e in _alive(f["enemies"]):
            if e["damage"]:
                target = next(a for a in f["allies"] if a["id"] == e["target"])
                _aim(f, e, target, e["damage"] + 4 * (r - 11))
        _log(
            f,
            "Enemy attacks grow stronger each round. The party withdraws after round 24.",
        )


def _companion(f):
    if f["round"] % 2:
        return
    for p in _alive(f["allies"]):
        if p.get("companion"):
            victims = _alive(f["enemies"])
            if not victims:
                break
            enemy = min(victims, key=lambda e: (e["kind"] == "bell", e["hp"]))
            dealt = _harm(enemy, 4)
            _log(f, f"Pip assists {p['name']} against {enemy['name']} for {dealt}.")


def _end_round(f):
    _companion(f)
    if _resolve(f):
        return
    # Burn can be removed, transferred or guarded during the player's turn.
    for u in _alive(f["allies"] + f["enemies"]):
        if u["burn"]:
            dealt = _harm(u, u["burn"])
            _log(
                f,
                f"{u['name']} suffers {dealt} burn."
                if dealt
                else f"{u['name']} blocks the burn.",
            )
            u["burn"] = 0
    if _resolve(f):
        return
    wounds = 0
    for e in _alive(f["enemies"]):
        e["guard"] = 0
        if e["plan"] == "shield":
            e["guard"] = 5
        elif e["plan"] == "hit":
            target = next(u for u in f["allies"] if u["id"] == e["target"])
            if not target["hp"]:
                continue
            dealt = _harm(target, e["damage"])
            if dealt:
                if target["kind"] == "hero":
                    wounds += 1
                _log(f, f"{e['name']} hits {target['name']} for {dealt}.")
                if e["id"] == "torch" and target["hp"]:
                    target["burn"] = 3
            else:
                _log(f, f"{target['name']} blocks {e['name']}.")
                if target["counter"]:
                    _harm(e, target["counter"])
                    _log(f, f"Backlash hits {e['name']} for {target['counter']}.")
                if (
                    target.get("relic") == "clapper"
                    and not target["used"]
                    and not f["silence"]
                ):
                    f["silence"] = True
                    target["used"] = True
                    _log(f, "Orra’s Clapper will silence the next call.")
        elif e["plan"] == "summon":
            if f["silence"]:
                f["silence"] = False
                _log(f, "The bell tolls soundlessly.")
            else:
                for _ in range(min(2, 4 - len(_alive(f["enemies"])))):
                    f["added"] += 1
                    _spawn(
                        f,
                        "add" + str(f["added"]),
                        f"Warden {f['added']}",
                        7,
                        "add",
                        shared=False,
                    )
                    _log(f, "Another warden answers the call.")
        if _resolve(f):
            return
    if f.get("hard"):
        if wounds:
            f["debt"] = min(8, f["debt"] + 2 * wounds)
            _log(f, f"Blood Debt adds +{f['debt']} damage to future strikes.")
        elif f["debt"]:
            f["debt"] = 0
            _log(f, "No strike drew blood. The debt clears.")
    for u in f["allies"]:
        u["guard"] = 0
    f["listen"] = False
    f["round"] += 1
    if f["round"] > 24:
        f["status"] = "lost"
        _log(f, "The roof gives way. The party falls back.")
        return
    _start_round(f)


def _end(f, p, keep=None):
    if keep is not None and (
        not p["retain"] or type(keep) is not int or not 0 <= keep < len(p["hand"])
    ):
        raise ValueError("Play Brace and choose a remaining card to keep.")
    p["discard"].extend(c for i, c in enumerate(p["hand"]) if i != keep)
    p["hand"] = [] if keep is None else [p["hand"][keep]]
    if f.get("omen") == "tide" and f["round"] % 2:
        p["swept"] = not p["ap"]
    p.update(done=True, ap=0)
    if all(a["done"] or not a["hp"] for a in f["allies"] if a["kind"] == "hero"):
        _end_round(f)


def _listen(f, p):
    if not f["listen"] or not p["ap"] or not _enemy(f, "overseer"):
        raise ValueError("The tune cannot be played now.")
    p["ap"] -= 1
    f["listen"] = False
    f["hint"] = "The missing beat distracts the overseer this round."
    boss = _enemy(f, "overseer")
    if boss and boss["target"] == "ada":
        boss.update(plan="", damage=0, target="", intent="Distracted by the tune")
    _log(f, f"{p['name']} finds the missing beat. The cage is safe this round.")


def _damage(p, cid, power, target):
    amount = power
    if cid == "rope" and target["kind"] in ("winch", "bell"):
        amount *= 2
    elif cid == "ram":
        amount += p["guard"] // 2
    elif cid == "reprisal":
        amount += p["guard"]
    elif cid == "finale":
        amount += p["played"] * 4
    elif cid == "unravel" and target["link"]:
        amount += 6
    if p["relic"] == "hook":
        amount += 3 if target["kind"] in ("winch", "bell") else 1
    if p["relic"] == "coin" and not p["used"]:
        amount += 4
    return amount


def _effect(f, p, cid, target):
    info = card_info(cid, p)
    power = info["power"]
    if info["aim"] == "foe":
        amount = _damage(p, cid, power, target)
        if p["relic"] == "coin":
            p["used"] = True
        if cid == "break":
            target["guard"] = 0
        if cid == "reprisal":
            p["guard"] = 0
        if cid in ("tether", "rite"):
            target["link"] = True
        if cid == "pyre":
            target["burn"] += 4
        dealt = _harm(target, amount)
        _log(f, f"{info['name']} hits {target['name']} for {dealt}.")
        if target["link"] and dealt:
            # With no other enemy the thread coils back into the marked foe.
            echo = next((e for e in _alive(f["enemies"]) if e != target), target)
            echoed = _harm(echo, dealt // 2)
            _log(f, f"Red Thread echoes {echoed} to {echo['name']}.")
        if cid == "ember":
            for e in _alive(f["enemies"]):
                if e != target:
                    _harm(e, 5)
        if cid in ("siphon", "leech"):
            heal = 5 if cid == "leech" else dealt // 2
            p["hp"] = min(p["max_hp"], p["hp"] + heal)
        if not target["hp"] and target["kind"] == "winch":
            _log(
                f, "The cage opens. Survive this round to escape the overseer’s reach."
            )
    elif cid == "backlash":
        target["counter"] += power
    elif cid == "chord":
        target["hp"] = min(target["max_hp"], target["hp"] + power)
    elif cid == "choir":
        for a in _alive(f["allies"]):
            a["guard"] += power
            a["hp"] = min(a["max_hp"], a["hp"] + 4)
    else:
        target["guard"] += power
    if cid == "transfer" and target["burn"]:
        for e in _alive(f["enemies"]):
            e["burn"] += target["burn"]
        target["burn"] = 0
    if cid == "refrain":
        for other in _alive(f["allies"]):
            if other is not target:
                other["guard"] += 2
    if cid == "hush":
        f["silence"] = True
    if cid == "bastion":
        target["counter"] += 10
    if cid == "wall":
        p["guard"] += 5
    if cid == "brace":
        p["retain"] = True
    if cid in ("verse", "watch", "chord", "flash"):
        _draw(f, p, 1)


def _hand(f, p):
    result = []
    for i, cid in enumerate(p["hand"]):
        info = card_info(cid, p)
        chosen = f["repeat"] if cid == "echo" else cid
        aim = CARDS[chosen]["aim"] if chosen else ""
        targets = [u["id"] for u in _targets(f, aim, p)] if chosen else []
        reason = ""
        if f["status"] != "active" or not p["hp"] or p["done"]:
            reason = "Your turn is over."
        elif p["ap"] < info["cost"]:
            reason = "Not enough actions."
        elif not targets:
            reason = "Play a card costing 0 or 1 before Reprise."
        elif cid == "echo":
            info["text"] = (
                f"Repeat {CARDS[chosen]['name']}. Gain {info['power']} Guard."
            )
        hits = {}
        if aim == "foe":
            power = card_info(chosen, p)["power"]
            # Reprise grants Guard before the copied Battering Ram hits.
            source = {**p, "guard": p["guard"] + info["power"]} if cid == "echo" else p
            hits = {
                e["id"]: _damage(source, chosen, power, e) for e in _alive(f["enemies"])
            }
        result.append(
            {
                **info,
                "index": i,
                "targets": targets,
                "hits": hits,
                "playable": not reason,
                "reason": reason,
            }
        )
    return result


def _play(f, p, index, target_id):
    if type(index) is not int or not 0 <= index < len(p["hand"]):
        raise ValueError("Choose a card from the current hand.")
    info = _hand(f, p)[index]
    if not info["playable"]:
        raise ValueError(info["reason"])
    if target_id not in info["targets"]:
        raise ValueError("Choose a valid target.")
    target = next(u for u in f["allies"] + f["enemies"] if u["id"] == target_id)
    cid = p["hand"].pop(index)
    p["ap"] -= info["cost"]
    chosen = f["repeat"] if cid == "echo" else cid
    _log(f, f"{p['name']} plays {info['name']} on {target['name']}.")
    if (
        f.get("omen") == "salt"
        and target_id == f["shell"]
        and info["cost"] == 2
        and target["guard"]
    ):
        target["guard"] = 0
        _log(f, f"The salt shell around {target['name']} shatters.")
    if f.get("omen") == "ash" and not p["played"] and info["type"] != "Guard":
        p["burn"] += CINDER_BURN
        _log(f, f"Cinders catch on {p['name']} for {CINDER_BURN} Burn.")
    if cid == "echo":
        p["guard"] += info["power"]
    elif info["cost"] <= 1:
        f["repeat"] = cid
    _effect(f, p, chosen, target)
    if CARDS[chosen]["type"] == "Guard" and p["relic"] == "fork" and not p["used"]:
        p["used"] = True
        _log(f, "The Choirmaster’s Fork repeats the Guard.")
        _effect(f, p, chosen, target)
    p["played"] += 1
    p["exhausted" if cid in ("hush", "flash", "rite", "chord") else "discard"].append(
        cid
    )
    # Record the card spent, once, even for Reprise or a Fork repeat. The
    # last entry carries the counter through saves and history truncation.
    plays = f.setdefault("plays", [])
    plays.append(
        {
            "seq": plays[-1]["seq"] + 1 if plays else 1,
            "heroId": p["id"],
            "cardId": cid,
            "name": info["name"],
            "who": p["name"],
            "target": target["name"],
            "round": f["round"],
            "cost": info["cost"],
            "text": info["text"],
        }
    )
    del plays[:-8]
    _resolve(f)


def _incoming(f, a):
    return (
        sum(e["damage"] for e in _alive(f["enemies"]) if e["target"] == a["id"])
        + a["burn"]
    )


def _danger(f, a):
    return max(0, _incoming(f, a) - a["guard"])


def _orders(f):
    orders = [
        ("attack", "Press on", "Prioritize the objective and lethal damage."),
        ("defend", "Hold fast", "Shield allies against incoming damage, then strike."),
    ]
    if _enemy(f, "bell"):
        orders.append(
            ("silence", "Quiet the bell", "Stop the next summon or destroy the bell.")
        )
    if f["approach"] == "rescue" and (
        _enemy(f, "winch") or _danger(f, f["allies"][-1])
    ):
        ada = f["allies"][-1]["name"]
        orders.append(
            ("protect", "Protect " + ada, f"Shield {ada} and break the winch.")
        )
    return orders


def _best_move(f, p, intent):
    if p["done"] or not p["hp"] or f["status"] != "active":
        return {}
    picks = []
    if f["listen"] and p["ap"] and _danger(f, f["allies"][-1]):
        score = 240 if intent == "protect" else 150
        picks.append((score, {"move": "listen", "preview": "Listen to the work song"}))
    units = {u["id"]: u for u in f["allies"] + f["enemies"]}
    # Reserve one action for high tide unless a hero may fall or we can
    # finish a foe. The order preview and actual turn use the same rule.
    reserve = (
        f.get("omen") == "tide"
        and f["round"] % 2
        and not any(_danger(f, ally) >= ally["hp"] for ally in _alive(f["allies"]))
    )
    for card in _hand(f, p):
        if not card["playable"]:
            continue
        cid = f["repeat"] if card["id"] == "echo" else card["id"]
        power = card_info(cid, p)["power"]
        for key in card["targets"]:
            target = units[key]
            if (
                reserve
                and card["cost"] == p["ap"] > 0
                and card["hits"].get(key, 0) < target["hp"] + target["guard"]
            ):
                continue
            score = 0
            if CARDS[cid]["aim"] == "foe":
                amount = card["hits"][key]
                score = amount / max(1, card["cost"]) + (
                    6 if cid in ("rite", "tether") else 0
                )
                if cid == "verse":
                    score += 3
                if target["kind"] == "add" and not f["approach"]:
                    score += 8
                guard = target["guard"]
                if (
                    f.get("omen") == "salt"
                    and key == f["shell"]
                    and (card["cost"] == 2 or cid == "break")
                ):
                    score += guard
                    guard = 0
                if amount >= target["hp"] + guard:
                    score += 18
                if target["kind"] in ("bell", "add") and f["approach"] in (
                    "rescue",
                    "bounty",
                ):
                    score -= 20
                if (
                    target["kind"] == "bell"
                    and intent == "silence"
                    and not f["silence"]
                ):
                    score += 65
                if target["kind"] == "winch":
                    score += 100 if intent == "protect" else 28
            else:
                need = _danger(f, target)
                if cid == "backlash":
                    if not need and any(
                        e["target"] == key and e["damage"] for e in _alive(f["enemies"])
                    ):
                        score = power + 1
                elif cid == "chord":
                    score = 4 + min(power, target["max_hp"] - target["hp"])
                else:
                    if need:
                        score = min(power, need) * (2 if intent == "defend" else 0.7)
                        if need >= target["hp"]:
                            score += 80
                        if key == "ada":
                            score += (
                                (140 if power >= need else 45)
                                if intent == "protect"
                                else 28
                            )
                        if cid == "watch":
                            score += 4
                    if cid == "hush" and intent == "silence" and not f["silence"]:
                        score += 140
                if card["id"] == "echo":
                    score += min(_danger(f, p), card["power"])
            if f.get("omen") == "ash" and not p["played"] and card["type"] == "Guard":
                score += CINDER_BURN
            if card["cost"] == 0:
                score += 10
            if score > 0:
                picks.append(
                    (
                        score,
                        {
                            "move": "play",
                            "target": key,
                            "index": card["index"],
                            "preview": f"{card['name']} → {target['name']}",
                        },
                    )
                )
    return max(picks, key=lambda item: item[0])[1] if picks else {}


def act(fight: State, hero_id: str, action: State) -> None:
    f = fight
    p = _player(f, hero_id)
    if f["status"] != "active" or p["done"] or not p["hp"]:
        raise ValueError("It isn’t your turn.")
    move = action.get("move")
    if move == "play":
        _play(f, p, action.get("index"), action.get("target"))
    elif move == "end":
        _end(f, p, action.get("keep"))
    elif move == "listen":
        _listen(f, p)
    elif move == "auto":
        intent = action.get("intent")
        orders = {key: label for key, label, _ in _orders(f)}
        if not isinstance(intent, str) or intent not in orders:
            raise ValueError("Choose an available order.")
        _log(f, f"{p['name']} orders {orders[intent]}.")
        for _ in range(20):
            pick = _best_move(f, p, intent)
            if not pick:
                break
            act(f, hero_id, pick)
        if f["status"] == "active":
            _end(f, p)
    else:
        raise ValueError("Unknown battle action.")


def _public(f, u):
    out = {
        k: u[k]
        for k in (
            "id",
            "name",
            "hp",
            "max_hp",
            "kind",
            "role",
            "guard",
            "intent",
            "target",
            "damage",
            "ap",
            "done",
        )
    }
    tags = []
    for key, name in (("burn", "Burn"), ("counter", "Backlash")):
        if u[key]:
            tags.append(f"{name} {u[key]}")
    if f.get("hard") and u["kind"] in ("quarry", "road", "add", "boss"):
        tags.append(f"Blood Debt +{f['debt']}" if f["debt"] else "Blood Debt")
    if f.get("omen") == "salt" and u["id"] == f["shell"] and u["guard"]:
        tags.append("Salt shell")
    if f.get("omen") == "tide" and u["kind"] == "hero" and u["hp"]:
        if f["round"] % 2:
            if u["done"]:
                tags.append("Swept" if u["swept"] else "Safe")
            elif not u["ap"]:
                tags.append("Swept")
        elif u["swept"]:
            tags.append("Swept")
    if u["link"]:
        tags.append("Linked")
    if u["kind"] == "ada":
        tags.append(
            "Responds to music"
            if _enemy(f, "winch")
            else "Escaping"
            if _danger(f, u)
            else "Freed"
        )
    if u["kind"] == "bell" and f["silence"]:
        out["intent"] = "Next summon silenced"
    if u.get("companion"):
        tags.append("Pip +4" if f["round"] % 2 == 0 else "Pip rests")
    if u.get("relic") in ("clapper", "fork", "coin") and not u["used"]:
        tags.append(u["relic"].title() + " ready")
    out["incoming"] = _incoming(f, u)
    out["danger"] = _danger(f, u)
    out["tags"] = tags
    return out


def view(fight: State, hero_id: str) -> State:
    f = fight
    p = _player(f, hero_id)
    pass_preview = (
        "End turn with an action in reserve for high tide."
        if f.get("omen") == "tide" and f["round"] % 2 and p["ap"]
        else "End turn. No helpful play remains."
    )
    orders = []
    for key, name, text in _orders(f):
        move = _best_move(f, p, key)
        orders.append(
            {
                "id": key,
                "name": name,
                "text": text,
                "preview": move.get("preview", pass_preview),
            }
        )
    out = {
        k: f[k]
        for k in (
            "id",
            "status",
            "round",
            "site",
            "tier",
            "approach",
            "title",
            "objective",
            "hint",
            "log",
        )
    }
    if f["approach"] == "rescue" and not f["listen"]:
        if _danger(f, f["allies"][-1]):
            out["hint"] = (
                "Guard the captive until the end of the round you break the winch."
            )
        elif not _enemy(f, "winch"):
            out["hint"] = "The cage is open. Finish the overseer."
        elif f["round"] > 1:
            out["hint"] = "Break the winch to release the captive."
    if f["hazard"]:
        out["hint"] += " " + HAZARDS[f["hazard"]]
    out["hard"] = f.get("hard", False)
    out["debt"] = f.get("debt", 0)
    if out["hard"]:
        out["hint"] = DEBT_RULES + " " + out["hint"]
    out["omen"] = f.get("omen", "")
    out["omenHint"] = _omen_hint(f, p)
    if out["omen"]:
        out["hint"] = OMENS[out["omen"]]["rule"] + " " + out["hint"]
    for src, dest in (
        ("pile", "draw"),
        ("discard", "discard"),
        ("exhausted", "exhausted"),
    ):
        out[dest] = len(p[src])
        out[dest + "_ids"] = sorted(CARDS[k]["name"] for k in p[src])
    return dict(
        **out,
        me=_public(f, p),
        allies=[_public(f, a) for a in f["allies"]],
        enemies=[_public(f, e) for e in _alive(f["enemies"])],
        hand=_hand(f, p),
        plays=[play.copy() for play in f.get("plays", ())],
        orders=orders,
        repeat=CARDS[f["repeat"]]["name"] if f["repeat"] else "",
        listen=bool(f["listen"] and _enemy(f, "overseer")),
        can_keep=p["retain"],
    )
