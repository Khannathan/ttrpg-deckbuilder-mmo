"""Public works and travelling incidents. Progress follows paid objectives.

The session commits one complete() per verified encounter or claimed invoice,
inside the same transaction as personal rewards. A whole party moves the clock
once. Nothing here takes a payout, party list or time value from a client.
"""

from __future__ import annotations

from .economy import SITES

TARGET = 3
ORE_COST = 3
RESPONSES = 2
LIMIT = 3

THEMES = {
    "salt": {
        "name": "The Salt Wake",
        "threat": "A white crust seals living people inside statues of their dead.",
        "reward": "Recover ore from the shells.",
    },
    "ash": {
        "name": "Ashfall",
        "threat": "Cinder storms carry sparks that seek out a human voice.",
        "reward": "Collect gold for rescuing stranded crews.",
    },
    "tide": {
        "name": "The Drowned Moon",
        "threat": "The moon pulls a buried sea up through the shafts.",
        "reward": "Earn maker’s marks for holding back the flood.",
    },
}

# The last scene changes with the fate of the lift, even for places restored
# before that decision. Until then, nobody publicly knows the hidden motive.
WORKS = {
    "quarry": (
        "Cutter’s cradle",
        (
            "A snapped cable leaves a basket of ore swinging above the cutters.",
            "The crew has hauled the basket in. The guide rope still hangs loose.",
            "The guide rope is taut. The cradle needs its last iron pin.",
        ),
        {
            "": "The cradle carries ore uphill and warm bread back down.",
            "rescue": "The cutters move ore from the hidden seam under sacks of flour.",
            "bounty": "The cradle carries ore by day. At night it brings up sealed coffins.",
            "expose": "The council sends the first basket of ore to the widows’ forge.",
        },
    ),
    "road": (
        "Lantern mile",
        (
            "The last lamp went out when a pay wagon struck the post.",
            "New posts line the road. The glass has yet to arrive.",
            "The lamps are glazed. Only the last wick is missing.",
        ),
        {
            "": "At dusk the lamps spell out a safe path through the tolls.",
            "rescue": "When collectors approach, the lamplighters turn every third light red.",
            "bounty": "Brass plates on every lamp thank {company} for the oil.",
            "expose": "The lamps stay lit all night. The toll collectors have gone.",
        },
    ),
    "mine": (
        "Return cage",
        (
            "A second cage lies on its side. Its doors have rusted shut.",
            "The crew has freed the doors. The drum still turns the wrong way.",
            "The drum turns true. Someone must fit the emergency brake.",
        ),
        {
            "": "The spare cage can bring a stranded crew back to the surface.",
            "rescue": "{ada} teaches the new crew how to call the cage without a bell.",
            "bounty": "A black ribbon hangs where the crew used to chalk {ada}’s name.",
            "expose": "The council issues a brake key to every worker who rides the cage.",
        },
    ),
}

# Two incidents at each site keep the watch moving in worlds with just one
# finished project. No clock runs while players are offline or talking.
INCIDENTS = {
    "salt": {
        "quarry": (
            (
                "White knuckles",
                "Salt seals the cutters to the rope. Cut them free before the basket drops.",
            ),
            (
                "The second face",
                "A dead face grows over each cutter’s mouth. Tap the living ones out.",
            ),
        ),
        "road": (
            (
                "The bridal train",
                "A wedding party turns to salt beneath the lamps. Break the crust before the vows end.",
            ),
            (
                "False milestones",
                "Hands reach from the mileposts. Find which travellers are still breathing.",
            ),
        ),
        "mine": (
            (
                "The white shift",
                "The cage rises full of statues. Listen for the knock of a living hand.",
            ),
            (
                "Borrowed skin",
                "The rope starts to whiten. The cage keeper can no longer let go.",
            ),
        ),
    },
    "ash": {
        "quarry": (
            (
                "The last shout",
                "The rescue crew calls into the cut. Every echo draws another tongue of fire.",
            ),
            (
                "Red glass",
                "Cinders fuse the sand into glass. Bring the cutters out without a word.",
            ),
        ),
        "road": (
            (
                "Lantern fever",
                "A child sings in a wagon. Sparks leap from the glass towards her voice.",
            ),
            (
                "The mute patrol",
                "The storm follows hoofbeats. Lead the patrol off the stones and into the grass.",
            ),
        ),
        "mine": (
            (
                "Furnace breath",
                "Cinders ride the updraft. Signal the trapped crew with the rope.",
            ),
            (
                "The red chorus",
                "The bell is singing in a human voice. Smother it before the storm hears.",
            ),
        ),
    },
    "tide": {
        "quarry": (
            (
                "High water",
                "The lowest cut fills with black water. Bring the stranded cutters up by basket.",
            ),
            (
                "The undertow",
                "A tide runs backwards through the drains. Pin the gates shut.",
            ),
        ),
        "road": (
            (
                "The inland reef",
                "The water reaches the lamp glass. Lead the wagons across the submerged ridge.",
            ),
            (
                "The salt ford",
                "A sea has opened under the bridge. Mark the last sound stones for the ferryman.",
            ),
        ),
        "mine": (
            (
                "Moon pool",
                "The night crew sees a moon beneath the cage. Raise them before the reflection touches their feet.",
            ),
            (
                "Air pocket",
                "Bubbles rise through the shaft. Follow them to the last pocket of air.",
            ),
        ),
    },
}


def _name(w, hid):
    return w["heroes"][hid]["name"]


def _benefit(site, row):
    if site == "quarry":
        return "ore", 1, "+1 ore per clear"
    if site == "road":
        return "gold", 4, "+4 gold per clear"
    due = row.get("clears", 0) % 2
    return "marks", due, f"+1 mark every other clear · next in {2 - due}"


def _bounty(theme, pressure):
    return {
        "salt": ("ore", 1 + pressure),
        "ash": ("gold", 6 + 3 * pressure),
        "tide": ("marks", 1 + pressure // 2),
    }[theme]


def _bonus(resource, amount):
    unit = "mark" if resource == "marks" and amount == 1 else resource
    return f"+{amount} {unit}"


def _event(w):
    works = w.get("projects", {})
    event = works.get("event")
    if not event:
        return None
    site, pressure = event["site"], event["pressure"]
    theme = w.get("theme", "salt")
    variants = INCIDENTS[theme][site]
    name, scene = variants[works["sites"][site].get("past", 0) % len(variants)]
    reward = _bonus(*_bounty(theme, pressure))
    left = LIMIT - pressure
    if left == 1:
        risk = "One more clear elsewhere ends this incident."
    elif theme == "tide" and pressure == 0:
        peak = _bonus(*_bounty(theme, LIMIT - 1))
        risk = f"Two clears elsewhere raise the reward to {peak}. A third ends this incident."
    else:
        next_bonus = _bonus(*_bounty(theme, pressure + 1))
        risk = f"Next clear elsewhere raises the reward to {next_bonus}. This incident ends in {left} off-site clears."
    return {
        "id": event["id"],
        "site": site,
        "name": name,
        "scene": scene,
        "reward": reward,
        "progress": event["progress"],
        "target": RESPONSES,
        "pressure": pressure,
        "limit": LIMIT,
        "risk": risk,
    }


def _site(w, h, site):
    row = w.get("projects", {}).get("sites", {}).get(site, {})
    progress = row.get("progress", 0)
    done = progress == TARGET
    name, work, opened = WORKS[site]
    scene = opened[w.get("outcome", "")].format(**w["lore"]) if done else work[progress]
    donated = row.get("donated", False)
    reason = ""
    if done:
        reason = "Restored."
    elif donated:
        reason = "Supplies delivered. Finish through hunts or contracts."
    elif h.get("fight"):
        reason = "Finish the fight before sending supplies."
    elif w.get("parties", {}).get(h.get("party"), {}).get("vote"):
        reason = "Settle the party vote first."
    elif h.get("ore", 0) < ORE_COST:
        reason = f"Requires {ORE_COST} ore."
    return {
        "site": site,
        "name": name,
        "scene": scene,
        "benefit": _benefit(site, row)[2],
        "progress": progress,
        "target": TARGET,
        "complete": done,
        "contributors": [
            {"name": _name(w, hid), "count": count}
            for hid, count in row.get("contributors", {}).items()
        ],
        "cost": ORE_COST,
        "donated": donated,
        "canDonate": not reason,
        "reason": reason,
    }


def view(w, h):
    """A read-only preview for both old and new worlds."""
    theme = w.get("theme", "salt")
    return {
        "theme": {"id": theme, **THEMES[theme]},
        "sites": {s: _site(w, h, s) for s in SITES},
        "event": _event(w),
    }


def brief(w, h):
    """Public, present-tense facts only. No unrevealed quest text or private stats."""
    board = view(w, h)
    sites, event = board["sites"], board["event"]
    result = {
        "theme": board["theme"]["name"],
        "threat": board["theme"]["threat"],
        "restored": [x["name"] for x in sites.values() if x["complete"]],
    }
    if h.get("location") in sites:
        result["here"] = sites[h["location"]]["scene"]
    if event:
        result["incident"] = w["lore"][event["site"]] + " — " + event["scene"]
    return result


def _next_watch(works, site, number):
    works["event"] = {
        "site": site,
        "id": number,
        "progress": 0,
        "pressure": 0,
        "crew": [],
    }


def _advance(w, site, team, *, donation=False):
    """Record one repair step. A contribution is public, the donor's purse is private."""
    works = w["projects"]
    row = works["sites"].setdefault(site, {"progress": 0, "contributors": {}})
    row["progress"] += 1
    if donation:
        row["donated"] = True
    members = row["contributors"]
    for h in team:
        members[h["id"]] = members.get(h["id"], 0) + 1
    name = WORKS[site][0]
    if row["progress"] < TARGET:
        return f"{name} {row['progress']}/{TARGET}."
    names = " & ".join(_name(w, hid) for hid in members)
    report = f"{names} restored {name} at {w['lore'][site]}."
    w["news"].append(report)
    if not works.get("event"):
        _next_watch(works, site, 1)
    return report + " " + _benefit(site, row)[2] + "."


def _rotate(w, incident, event):
    works = w["projects"]
    site = event["site"]
    resolved = event["progress"] == RESPONSES
    names = " & ".join(_name(w, hid) for hid in event["crew"])
    ending = f"contained by {names}" if resolved else "the watch withdrew"
    report = f"{w['lore'][site]} · {incident['name']} · {ending}."
    # Keep a rolling history of the watch without removing the original chapter
    # decision or the three permanent restorations from the town chronicle.
    reports = works.setdefault("reports", [])
    if len(reports) >= 8:
        oldest = reports.pop(0)
        if oldest in w["news"]:
            w["news"].remove(oldest)
    w["news"].append(report)
    reports.append(report)
    works["sites"][site]["past"] = works["sites"][site].get("past", 0) + 1
    opened = [s for s in SITES if works["sites"].get(s, {}).get("progress") == TARGET]
    following = opened[(opened.index(site) + 1) % len(opened)]
    _next_watch(works, following, event["id"] + 1)
    return f"{incident['name']} {'contained' if resolved else 'passed'}. Next watch at {w['lore'][following]}."


def _pay(team, resource, amount):
    for hero in team:
        hero[resource] += amount
    return _bonus(resource, amount)


def complete(w, team, site):
    """One verified clear. Pay the bonuses that were public before the clear."""
    if site not in SITES or not team or len({h["id"] for h in team}) != len(team):
        raise ValueError("Invalid public work.")
    works = w.setdefault("projects", {"revision": 0, "sites": {}})
    works["revision"] += 1
    row = works["sites"].get(site, {})
    event, incident = works.get("event"), _event(w)
    lines = []
    if row.get("progress") == TARGET:
        resource, amount, _ = _benefit(site, row)
        row["clears"] = row.get("clears", 0) + 1
        if amount:
            lines.append(f"{WORKS[site][0]} {_pay(team, resource, amount)}.")
    else:
        lines.append(_advance(w, site, team))
    if event:
        if event["site"] == site:
            bonus = _pay(team, *_bounty(w.get("theme", "salt"), event["pressure"]))
            event["progress"] += 1
            for h in team:
                if h["id"] not in event["crew"]:
                    event["crew"].append(h["id"])
            lines.append(
                f"{incident['name']} {event['progress']}/{RESPONSES} · {bonus}."
            )
        else:
            event["pressure"] += 1
        if event["progress"] == RESPONSES or event["pressure"] == LIMIT:
            lines.append(_rotate(w, incident, event))
    return " ".join(lines)


def contribute(w, h, action):
    """One optional supply shipment per project, validated against the preview."""
    site = action.get("site")
    if site not in SITES or set(action) - {"op", "site", "progress", "heroId"}:
        raise ValueError("Choose a public work.")
    if action.get("heroId", h["id"]) != h["id"]:
        raise ValueError("Your active hero changed. Open the project again.")
    preview = _site(w, h, site)
    progress = action.get("progress")
    if type(progress) is not int or progress != preview["progress"]:
        raise ValueError(
            "Work has moved on. Check the latest progress before donating."
        )
    if not preview["canDonate"]:
        raise ValueError(preview["reason"])
    works = w.setdefault("projects", {"revision": 0, "sites": {}})
    works["revision"] += 1
    h["ore"] -= ORE_COST
    line = f"Supplied {ORE_COST} ore. " + _advance(w, site, [h], donation=True)
    h["log"].append({"who": "Journal", "text": line})
    del h["log"][:-120]
    return line
