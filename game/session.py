"""Authoritative campaign state. The caller commits a successful action atomically."""

from __future__ import annotations

import copy
import math
import secrets
import time

from . import combat, economy, projects, story, witnesses, worlds

SITES = ("quarry", "road", "mine")
PATHS = ("rescue", "bounty", "expose")
ROUND_SECONDS = 105
CLAIM_SECONDS = 1800


def uid():
    return secrets.token_hex(8)


def require(ok, message):
    if not ok:
        raise ValueError(message)


def field(a, key, limit=64):
    value = a.get(key)
    require(
        isinstance(value, str) and 0 < len(value.strip()) <= limit,
        f"Choose a valid {key} (up to {limit} characters).",
    )
    return value.strip()


def code():
    return "".join(secrets.choice("ABCDEFGHJKMNPQRSTUVWXYZ23456789") for _ in range(9))


def log(h, message):
    h["log"].append({"who": "Journal", "text": message})
    del h["log"][:-120]


def current(db, pid):
    wid, hid = db.get("active", {}).get(pid, ("", ""))
    world = db.get("worlds", {}).get(wid)
    require(world and hid in world["heroes"], "Choose a hero first.")
    return world, world["heroes"][hid]


def group(w, h):
    return w["parties"].get(h.get("party"))


def heroes(w, h):
    p = group(w, h)
    return [w["heroes"][i] for i in p["members"]] if p else [h]


def public(h):
    return {k: h[k] for k in ("id", "name", "role", "level", "location")}


def claim(w):
    return next(
        (f for f in w["fights"].values() if f["approach"] and not w["outcome"]), None
    )


def token(w, h):
    p = group(w, h)
    return (
        w["id"],
        h["id"],
        w["outcome"],
        w.get("projects", {}).get("revision", 0),
        h.get("version", 0),
        h.get("party"),
        h.get("fight"),
        tuple(p["members"]) if p else None,
    )


def ask(db, pid, host, action):
    """Read-only model work. Neither an LLM nor a client can submit a state delta."""
    op = action.get("op")
    model = db.get("model", "")
    require(
        model,
        "The host can choose a local model under Settings. The written choices work offline.",
    )
    if op == "generate":
        require(host, "Only the host can create worlds.")
        return {
            "previous": [db.get("active", {}).get(pid), db.get("model")],
            "lore": story.new_lore(
                field(action, "prompt", 1200), model, theme=worlds.choose(action)
            ),
        }
    require(op == "say", "Invalid request.")
    w, h = current(db, pid)
    require(not h.get("fight"), "Finish the encounter first.")
    return {
        "token": token(w, h),
        "scene": story.narrate(w, h, field(action, "text", 1200), model),
    }


def new_hero(db, pid, w, a):
    name = field(a, "name", 24)
    role = field(a, "role")
    require(role in ("warden", "cantor", "binder"), "Choose a calling.")
    require(
        all(
            other["name"].casefold() != name.casefold()
            for other in w["heroes"].values()
        ),
        "A hero already has that name here.",
    )
    require(len(w["heroes"]) < 4, "This world has four heroes already.")
    h = {
        "id": uid(),
        "name": name,
        "role": role,
        "location": "town",
        "flags": {},
        "log": [],
    }
    economy.init_hero(h)
    w["heroes"][h["id"]] = h
    seat = [w["id"], h["id"]]
    db["active"][pid] = seat
    db["roster"].setdefault(pid, []).append(seat)
    return "Welcome to " + w["lore"]["town"] + "."


def leave(w, h):
    p = group(w, h)
    if not p:
        return
    p["members"].remove(h["id"])
    p.pop("vote", None)
    if len(p["members"]) < 2:
        for hid in p["members"]:
            w["heroes"][hid].pop("party", None)
        del w["parties"][h["party"]]
    h.pop("party", None)


def change_world(db, pid, host, a, reply):
    op = a["op"]
    if pid in db["active"]:
        old, h = current(db, pid)
        for other in old["heroes"].values():
            if other.get("invited") == h["id"]:
                other.pop("invited", None)
        require(
            not h.get("fight") and not group(old, h),
            "Finish the fight or leave the party before switching heroes.",
        )
        h.pop("invited", None)
    if op == "switch":
        seat = next(
            (seat for seat in db["roster"].get(pid, []) if seat[1] == a.get("id")), None
        )
        require(seat, "That hero belongs to another player.")
        db["active"][pid] = seat
        return "Adventure resumed."
    if op == "join":
        supplied = field(a, "code").upper()
        w = next((w for w in db["worlds"].values() if w["invite"] == supplied), None)
        require(w, "That invitation is invalid or already used.")
        require(
            all(wid != w["id"] for wid, _ in db["roster"].get(pid, [])),
            "Use your existing hero here.",
        )
        w["invite"] = code()
    else:
        require(host, "Ask the host for a code to join a world.")
        theme = worlds.choose(a)
        if op == "generate":
            require(reply and "lore" in reply, "World generation is incomplete.")
            lore = reply["lore"]
        else:
            lore = copy.deepcopy(worlds.SETTINGS[theme])
        w = {
            "id": uid(),
            "name": lore["title"],
            "theme": theme,
            "lore": lore,
            "invite": code(),
            "news": [],
            "heroes": {},
            "parties": {},
            "fights": {},
            "outcome": "",
        }
        db["worlds"][w["id"]] = w
    return new_hero(db, pid, w, a)


def party_action(w, h, a):
    op = a["op"]
    p = group(w, h)
    if op == "leave":
        leave(w, h)
        return "You keep your spoils and journal."
    if op == "decline":
        h.pop("invited", None)
        return "Invitation declined."
    if op == "invite":
        require(
            not p or p["members"][0] == h["id"],
            "Only the leader can invite another hero.",
        )
        other = w["heroes"].get(field(a, "id"))
        require(
            other
            and other != h
            and not other.get("party")
            and not other.get("fight")
            and other["location"] == h["location"],
            "Meet another available hero on this tile.",
        )
        other["invited"] = h["id"]
        return "Invited " + other["name"] + "."
    leader = w["heroes"].get(h.get("invited"))
    require(
        not p
        and leader
        and not leader.get("fight")
        and leader["location"] == h["location"],
        "That party is no longer here.",
    )
    p = group(w, leader)
    if not p:
        leader["party"] = uid()
        p = w["parties"][leader["party"]] = {"members": [leader["id"]]}
    require(
        not p.get("vote") and p["members"][0] == leader["id"] and len(p["members"]) < 4,
        "That party is already committed.",
    )
    h["party"] = leader["party"]
    p["members"].append(h["id"])
    h.pop("invited", None)
    return "Party formed."


def travel(w, team, site):
    require(site in ("town", *SITES), "Unknown destination.")
    for member in team:
        if member["location"] != site:
            member["location"] = site
            member.pop("invited", None)
            member["version"] = member.get("version", 0) + 1
            member.setdefault("seen", [])
            if site not in member["seen"]:
                member["seen"].append(site)


def settle(w, team, path):
    require(path in PATHS and not w["outcome"], "This chapter has closed.")
    lore = w["lore"]
    change = {
        "rescue": f"{lore['ada']} escaped. A rich seam is open, and collectors are coming.",
        "bounty": f"{lore['ada']} is dead. {lore['company']} now pays a premium for deliveries.",
        "expose": f"{lore['boss']} was exposed. The miners now run the lift.",
    }[path]
    w["outcome"] = path
    for p in w.get("parties", {}).values():
        if p.get("vote", {}).get("plan", {}).get("approach"):
            p.pop("vote")
    w["news"].append(" & ".join(h["name"] for h in team) + " • " + change)
    for h in w["heroes"].values():
        h["flags"].pop("ready", None)
    for h in team:
        h["flags"]["witnessed"] = path
        log(h, change)
    return change


def award(w, h, site, tier, bonus=False, hard=False):
    summary = economy.grant(h, site, tier, secrets.randbits(52), bonus=bonus)
    if hard:
        h["marks"] += 1
        summary += " Blood Debt +1 mark."
    if site == "road" and not h["flags"].get("ledger"):
        h["flags"]["ledger"] = True
        summary += " You found the payroll ledger."
    if site == "quarry" and not h["flags"].get("whistle"):
        h["flags"]["whistle"] = True
        summary += " You learned the miners’ song."
    if w["outcome"] == "bounty":
        h["gold"] += 7
        summary += " Company premium +7 gold."
    elif w["outcome"] == "rescue" and site == "mine":
        h["ore"] += 2
        summary += " Rich seam +2 ore."
    elif w["outcome"] == "expose" and site == "mine":
        h["marks"] += 1
        summary += " Council +1 mark."
    log(h, w["lore"][site] + " · " + summary)
    return summary


def finish(w, fid, retreat=False):
    f = w["fights"].pop(fid)
    team = [w["heroes"][i] for i in f["members"]]
    won = f["status"] == "won" and not retreat
    practice = f.get("practice", False)
    change = (
        settle(w, team, f["approach"]) if won and f["approach"] and not practice else ""
    )
    # One shared advance per victory regardless of party size. Each seat still
    # receives its personal payout. Practice never touches the world or rewards.
    progress = projects.complete(w, team, f["site"]) if won and not practice else ""
    for h in team:
        h.pop("fight", None)
        site = f["site"]
        if practice:
            detail = (
                "Practice complete. The town’s history and your rewards are unchanged."
            )
        elif won:
            detail = award(
                w, h, site, f["tier"], f.get("bonus", False), f.get("hard", False)
            )
            if f.get("omen"):
                extra = worlds.pay_omen(h, f["omen"])
                detail += " · " + extra
                log(h, extra)
            if not f.get("bonus") and f["tier"] < 10 and not f["approach"]:
                h["push"] = {
                    "site": site,
                    "tier": f["tier"] + 1,
                    "hard": f.get("hard", False),
                    "omen": bool(f.get("omen")),
                }
        else:
            detail = "Your previous rewards are safe. Adjust your deck or try another tactic."
            log(h, "Withdrew from " + w["lore"][site] + ".")
        if progress:
            log(h, progress)
        h["result"] = {
            "practice": practice,
            "won": won,
            "site": site,
            "tier": f["tier"],
            "text": detail,
            "change": change,
            "progress": progress,
            "last": list(f.get("log", []))[-4:],
            "plays": f.get("plays", []),
        }
        h["version"] = h.get("version", 0) + 1


def request_run(w, h, a):
    """Build a minimal, revalidated proposal, never reuse untrusted client action data."""
    team = heroes(w, h)
    if a["op"] == "resolve":
        path = story.view(w, h).get("ready")
        require(
            path in PATHS
            and h["location"] == "mine"
            and not w["outcome"]
            and not claim(w),
            "No resolution is ready yet.",
        )
        return {"op": "resolve", "site": "mine", "tier": 1, "approach": path}
    if a["op"] == "push":
        push = h.get("push")
        require(
            push and all(m.get("push") == push for m in team),
            "This bonus run has expired.",
        )
        return {"op": "push", **push, "approach": ""}
    site = field(a, "site")
    require(site in SITES, "Choose a hunt site.")
    tier = a.get("tier", 1)
    require(
        type(tier) is int and 1 <= tier <= min(economy.tier_for(m, site) for m in team),
        "Everyone needs to unlock this tier.",
    )
    hard = a.get("hard", False)
    require(type(hard) is bool, "Select a valid hunt difficulty.")
    omen = a.get("omen", False)
    require(type(omen) is bool, "Choose a valid omen.")
    require(not (omen and hard), "Choose one challenge at a time.")
    path = a.get("approach", "")
    if a["op"] == "practice":
        require(not omen, "Omens are unavailable in practice.")
        require(
            site == "mine" and w["outcome"] and path in PATHS,
            "Complete the mine first to unlock practice.",
        )
        return {
            "op": "practice",
            "site": site,
            "tier": tier,
            "approach": path,
            "hard": hard,
        }
    if site == "mine" and not w["outcome"]:
        require(not omen, "Settle the lift before challenging an omen there.")
        require(not claim(w), "Another party is deciding the fate of the lift.")
        require(path in PATHS, "Decide how to face the foreman.")
        if path == "expose":
            require(
                any(m["flags"].get("ledger") for m in team),
                "Find the payroll ledger on the road first.",
            )
    else:
        require(path == "", "The fate of the mine is settled.")
    proposal = {
        "op": "hunt",
        "site": site,
        "tier": tier,
        "approach": path,
        "hard": hard,
    }
    if omen:
        proposal["omen"] = True
    return proposal


def run(w, h, proposal):
    require(
        request_run(w, h, proposal) == proposal,
        "The situation has changed. Choose a new course.",
    )
    team = heroes(w, h)
    site = proposal["site"]
    for m in team:
        m.pop("result", None)
        if proposal["op"] != "practice":
            m.pop("push", None)
    if proposal["op"] == "resolve":
        change = settle(w, team, proposal["approach"])
        progress = projects.complete(w, team, "mine")
        for m in team:
            m["result"] = {
                "won": True,
                "site": "mine",
                "tier": 1,
                "text": award(w, m, "mine", 1),
                "change": change,
                "last": [],
                "progress": progress,
            }
            if progress:
                log(m, progress)
        return "Chapter complete."
    if proposal["op"] != "practice":
        travel(w, team, site)
    f = combat.new_fight(
        team,
        site,
        proposal["tier"],
        proposal["approach"],
        w["lore"],
        w["outcome"],
        secrets.randbits(52),
        hard=proposal.get("hard", False),
        omen=w.get("theme", "salt") if proposal.get("omen") else "",
    )
    fid = uid()
    w["fights"][fid] = f
    f["bonus"] = proposal["op"] == "push"
    f["practice"] = proposal["op"] == "practice"
    if f["practice"]:
        f["title"] = "Practice · " + f["title"]
    f["deadline"] = time.time() + ROUND_SECONDS
    f["expires"] = time.time() + CLAIM_SECONDS
    for m in team:
        m["fight"] = fid
        m.pop("invited", None)
    return ""


def vote(w, h, a):
    p = group(w, h)
    v = p and p.get("vote")
    require(v and v["id"] == a.get("id"), "That proposal is no longer active.")
    if a.get("yes") is not True:
        p.pop("vote")
        return "Proposal withdrawn."
    if h["id"] not in v["yes"]:
        v["yes"].append(h["id"])
    if set(v["yes"]) == set(p["members"]):
        p.pop("vote")
        return run(w, w["heroes"][p["members"][0]], v["plan"])
    return "Waiting for the party."


def apply(db, pid, host, action, reply=None):
    for key in ("worlds", "active", "roster"):
        db.setdefault(key, {})
    a = action
    op = field(a, "op")
    if op == "model":
        require(host, "Only the host can change the model.")
        db["model"] = field(a, "model", 240) if a.get("model") else ""
        return "Narrator updated."
    if op in ("join", "create", "generate", "switch"):
        if op == "generate":
            require(
                reply
                and reply.get("previous") == [db["active"].get(pid), db.get("model")],
                "The current campaign changed. Please retry.",
            )
        return change_world(db, pid, host, a, reply)
    w, h = current(db, pid)
    if "heroId" in a:
        require(a["heroId"] == h["id"], "The selected hero changed. Refresh the game.")
    p = group(w, h)
    team = heroes(w, h)
    leader = team[0] == h
    if op == "rotate":
        require(host, "Only the host can renew invitations.")
        w["invite"] = code()
        return "A new one-use invitation is ready."
    if op == "chat":
        require(p, "Form a party first.")
        p.setdefault("chat", []).append(
            {"who": h["name"], "text": field(a, "text", 500)}
        )
        p["chat"] = p["chat"][-40:]
        return ""
    if h.get("fight"):
        fid = h["fight"]
        f = w["fights"][fid]
        require(
            a.get("fightId", f["id"]) == f["id"]
            and a.get("round", f["round"]) == f["round"],
            "That turn is over.",
        )
        require(
            a.get("turnSeq", h.get("turnSeq", 0)) == h.get("turnSeq", 0),
            "Your hand changed. Try again.",
        )
        if op == "retreat":
            require(leader, "The party leader can withdraw.")
            finish(w, fid, retreat=True)
            return ""
        require(op == "battle", "Finish the fight first.")
        before = f["round"]
        combat.act(f, h["id"], a)
        h["turnSeq"] = h.get("turnSeq", 0) + 1
        f["expires"] = time.time() + CLAIM_SECONDS
        if f["status"] != "active":
            finish(w, fid)
        elif f["round"] != before:
            f["deadline"] = time.time() + ROUND_SECONDS
        return ""
    if op == "vote":
        return vote(w, h, a)
    if op in ("accept", "decline", "leave", "invite"):
        return party_action(w, h, a)
    require(not (p and p.get("vote")), "Respond to the party proposal first.")
    if op == "dismiss":
        h.pop("result", None)
        if a.get("bank"):
            h.pop("push", None)
        return ""
    if op in ("hunt", "practice", "resolve", "push", "travel"):
        require(leader, "The party leader chooses the destination.")
        if op == "travel":
            travel(w, team, a.get("site"))
            return ""
        proposal = request_run(w, h, a)
        if p:
            p["vote"] = {
                "id": uid(),
                "plan": proposal,
                "yes": [h["id"]],
                "expires": time.time() + 120,
            }
            return "Proposed to the party."
        return run(w, h, proposal)
    if op == "manage":
        h["version"] = h.get("version", 0) + 1
        return economy.manage(h, a, w["outcome"])
    if op in ("visit", "contribute"):
        if op == "visit":
            message = witnesses.visit(w, h, field(a, "contact", 40))
        else:
            message = projects.contribute(w, h, a)
        h["version"] = h.get("version", 0) + 1
        return message
    if op in ("story", "say", "plan"):
        if op == "say":
            require(
                reply and reply.get("token") == token(w, h),
                "Your scene changed while the DM was writing. Please try again.",
            )
        elif op == "plan":
            field(a, "text", 1200)
        else:
            field(a, "choice", 150)
        previous = h["log"][-1] if h["log"] else None
        tip = story.play(w, h, a, reply["scene"] if op == "say" else None)
        h["version"] = h.get("version", 0) + 1
        if p:
            chat = p.setdefault("chat", [])
            # Journal length is capped. Count from the previous entry so a
            # rotation never leaks private lines and never drops the speaker.
            first = next(
                (i + 1 for i, line in enumerate(h["log"]) if line is previous), 0
            )
            for entry in h["log"][first:]:
                if entry["who"] != "Journal":
                    chat.append({"who": entry["who"], "text": entry["text"]})
            p["chat"] = chat[-40:]
        return tip or ""
    raise ValueError("Unknown action.")


def tick(db):
    """Advance abandoned multiplayer turns on demand. Solo hunts pause indefinitely."""
    now = time.time()
    changed = False
    for w in db.get("worlds", {}).values():
        for p in w["parties"].values():
            if p.get("vote") and p["vote"]["expires"] <= now:
                p.pop("vote")
                changed = True
        for fid, f in list(w["fights"].items()):
            if (
                f["approach"]
                and not f.get("practice")
                and f["expires"] <= now
                and len(w["heroes"]) > len(f["members"])
            ):
                finish(w, fid, True)
                changed = True
            elif len(f["members"]) > 1 and f["deadline"] <= now:
                before = f["round"]
                for hid in f["members"]:
                    if f["round"] != before or f["status"] != "active":
                        break
                    me = combat.view(f, hid)["me"]
                    if me["hp"] > 0 and not me["done"]:
                        combat.act(
                            f, hid, {"op": "battle", "move": "auto", "intent": "defend"}
                        )
                if f["status"] != "active":
                    finish(w, fid)
                else:
                    f["deadline"] = now + ROUND_SECONDS
                changed = True
    return changed


def shared_art(w, viewer):
    """Show profile art throughout the world and only cards witnessed in play."""
    fight = w["fights"].get(viewer.get("fight"))
    recent = fight or viewer.get("result") or {}
    revealed = {(p["heroId"], "card." + p["cardId"]) for p in recent.get("plays", [])}
    shared = {}
    for hid, hero in w["heroes"].items():
        public_art = {
            slot: image
            for slot, image in hero.get("art", {}).items()
            if not slot.startswith("card.") or (hid, slot) in revealed
        }
        aliases = {
            slot: alias
            for slot, alias in hero.get("aliases", {}).items()
            if (hid, slot) in revealed
        }
        if public_art or aliases:
            shared[hid] = {"art": public_art, "aliases": aliases}
    return shared


def view(db, pid, host):
    roster = []
    for wid, hid in db.get("roster", {}).get(pid, []):
        w = db["worlds"][wid]
        roster.append({**public(w["heroes"][hid]), "world": w["name"]})
    data = {
        "host": host,
        "themes": [worlds.preview(k) for k in worlds.SETTINGS] if host else [],
        "model": db.get("model", "") if host else "",
        "online": bool(db.get("model")),
        "roster": roster,
        "me": None,
        "invite": "",
        "battle": None,
        "party": [],
        "vote": None,
    }
    if pid not in db.get("active", {}):
        return data
    w, h = current(db, pid)
    p = group(w, h)
    here = heroes(w, h)
    f = w["fights"].get(h.get("fight"))
    invitation = w["heroes"].get(h.get("invited"))
    data.update(
        me=h,
        artPublic=shared_art(w, h),
        world=w["id"],
        lore={k: v for k, v in w["lore"].items() if k != "secret"},
        outcome=w["outcome"],
        news=w["news"][-20:],
        invite=w["invite"] if host else "",
        party=[public(m) for m in here] if p else [],
        others=[
            {**public(m), "free": not m.get("party") and not m.get("fight")}
            for m in w["heroes"].values()
            if m not in here
        ],
        vote=p.get("vote") if p else None,
        chat=p.get("chat", []) if p else [],
        invited=public(invitation) if invitation else None,
        story=story.view(w, h),
        projects=projects.view(w, h),
        witnesses=witnesses.view(w, h),
        omen=worlds.preview(w.get("theme", "salt"))["omen"],
        economy=economy.view(h),
        reserved=bool(claim(w) and not f),
        ledger=any(m["flags"].get("ledger") for m in here),
        maxTier={site: min(economy.tier_for(m, site) for m in here) for site in SITES},
        battle=combat.view(f, h["id"]) if f else None,
        seconds=max(0, math.ceil(f["deadline"] - time.time())) if f and p else None,
    )
    return data
