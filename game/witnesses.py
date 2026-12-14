"""Private accounts of who saw a hero act, and what each local believes.

The town can know the outcome without a daughter believing the news. Reconstruct
ordinary dealings from the same verified milestones the Table and Hunt share.
Only testimony and redeemed favors need extra state in a hero's save.
"""

from __future__ import annotations

# The NPC at a location witnesses a *tested* plan. Asking the DM is never proof.
_CONTACTS = {
    "nell": ("town", "Nell", "Miner’s daughter"),
    "keeper": ("quarry", "Tarn", "Lift keeper"),
    "clerk": ("road", "Sella", "Payroll clerk"),
    "tender": ("mine", "Ivo", "Bell tender"),
}
_AT = {site: key for key, (site, _, _) in _CONTACTS.items()}

# An answer remains the same even if another hero has a different conversation.
_ANSWERS = ("truth", "verse", "lie")

# Short lines heard at the table. Use only information the entire party saw.
# A contact's private reaction to a promise belongs in _account instead.
_RESPONSES = {
    "town": (
        "{name} taps the whistle twice against her teeth. “Show me again.”",
        "“You can have another go,” {name} whispers. “I won’t look.”",
    ),
    "quarry": (
        "{name} chalks a little star against your name on the slate.",
        "{name} points to a fresh crack in the stone.",
    ),
    "road": (
        "{name} covers a smile with the back of one ink-stained hand.",
        "{name} reaches under the bench for the red stamp.",
    ),
    "mine": (
        "{name} lifts his lantern twice in salute.",
        "{name} takes a step back from the rope.",
    ),
    "witness": (
        "The first clear sound out of {name} is a laugh.",
        "{name} leaves his slate behind in the dust.",
    ),
    "ledger": (
        "{name} turns over in her sleep. The wagon creaks.",
        "{name} hangs the key around her neck.",
    ),
}


def record_story(w, h, edge):
    """Called after the rules have resolved a legal choice."""
    if edge in _ANSWERS:
        h["flags"]["telling"] = edge


def _telling(w, flags):
    if "telling" in flags:
        return flags["telling"]
    # Before 0.3 the only record was the authored line. Match its template after
    # the complete name, so even unusual generated names cannot change the answer.
    answer = flags.get("answer", "")
    if not answer:
        return ""
    nell = w["lore"]["nell"]
    if answer.startswith(f"{nell} believes her mother is still on the road."):
        return "lie"
    if answer.startswith(f"{nell} set a cup in the sun."):
        return "verse"
    return "truth"


def _promise(w, h):
    if not h["flags"].get("promise"):
        return ""
    l = w["lore"]
    nell, ada = l["nell"], l["ada"]
    telling = _telling(w, h["flags"])
    if telling == "lie":
        return f"Broken · You let {nell} believe {ada} is still on the road."
    if telling == "verse":
        return f"Kept · You brought {ada}’s last verse home to {nell}."
    if telling == "truth":
        return f"Kept · You told {nell} what happened to {ada}."
    if w["outcome"]:
        return f"Unanswered · Return to {nell} in {l['town']}. You owe her the truth."
    return f"Promised · Find out what happened to {ada} and bring word to {nell}."


def record_plan(w, h, text, success, *, kind="advantage", method=""):
    """Snapshot actual witnesses at the roll. A future party never inherits this."""
    from .story import CHECKS

    site = h["location"]
    contact = _AT[site]
    local = w["lore"].get(contact, _CONTACTS[contact][1])
    party = w.get("parties", {}).get(h.get("party"), {})
    nearby = [
        w["heroes"][hid]["name"]
        for hid in party.get("members", ())
        if hid != h["id"] and w["heroes"][hid]["location"] == site
    ]
    purpose = CHECKS[kind][0] if kind in CHECKS else "Gain an advantage"
    if method:
        purpose += " · " + method
    memory = {
        "site": site,
        "contact": contact,
        "actor": h["name"],
        "action": text,
        "purpose": purpose,
        "success": success,
        "witnesses": [local, *nearby],
    }
    memories = h["flags"].setdefault("testimony", [])
    memories.insert(0, memory)
    # A long run at one site should never erase a different witness's account.
    matches = [i for i, item in enumerate(memories) if item["contact"] == contact]
    if len(matches) > 4:
        memories.pop(matches[-1])
    lines = _RESPONSES.get(kind, _RESPONSES[site])
    return lines[0 if success else 1].format(name=local)


def _account(w, h, key):
    """Return the belief, the contact's own words and any outstanding trust task."""
    f, lore, path = h["flags"], w["lore"], w["outcome"]
    clears = h.get("mastery", {})
    if key == "nell":
        telling = _telling(w, f)
        if telling == "lie":
            return (
                "She believes the cart was empty and her mother is still on the road.",
                "“I put a stone on the sill for every wagon. I’m running out of sill.”",
                "You left her waiting. She has no favor to offer.",
            )
        if telling == "verse":
            return (
                "She knows how her mother wanted to be remembered.",
                "“I put her cup in the sun. It’s warm on the side she used to hold.”",
                "",
            )
        if telling == "truth":
            if path == "bounty":
                return (
                    "She knows her mother died. She remembers who told her.",
                    "“I wish someone else had opened that door. I’m glad you did.”",
                    "",
                )
            return (
                "She knows her mother came back alive.",
                "“We played it wrong together this morning. She laughed so hard she had to sit down.”",
                "",
            )
        if f.get("promise"):
            return (
                "She is waiting for you to keep your word.",
                "“I heard what they said in the square. I want to hear it from you.”"
                if path
                else "“I’ll keep the last note for her. You remember the rest.”",
                "Bring her an honest answer about her mother.",
            )
        return (
            "She has heard rumors, but has no account from you."
            if path
            else "She thinks she heard her mother answer the whistle.",
            "“People look down at their boots when they pass me. What did they see?”"
            if path
            else "“Nobody else gets the rest in the middle quite right.”",
            "Bring her an honest answer about her mother.",
        )

    if key == "keeper":
        if f.get("witness"):
            return (
                f"He will testify against {lore['boss']}."
                if not path
                else "He remembers you gave him his voice back.",
                "“You stayed for my name. Most folk only wait for the key.”",
                "",
            )
        if clears.get("quarry"):
            return (
                "The cutters told him who kept their shift alive.",
                "He writes on his slate. “Tonight the right number of boots came home.”",
                "",
            )
        return (
            "He counts the people riding the lift. The totals never match.",
            "He shows you two rows of chalk strokes. The second runs off the slate.",
            "Complete a quarry hunt or contract."
            if path
            else "Help the keeper or complete a quarry hunt or contract.",
        )

    if key == "clerk":
        if clears.get("road"):
            return (
                "She credits you with getting traffic through the toll again.",
                "“One wagon got through with no stamp at all. I seem to have misplaced my ink.”",
                "",
            )
        if f.get("ledger"):
            return (
                "She has noticed the broken seal, but doesn't know who read the payroll.",
                "“Best put the case back just as it was. Especially the dust.”",
                "Complete a road hunt or contract to win her help.",
            )
        return (
            "She suspects the same wages are being paid over and over.",
            "“If you see your own name twice, shut the book.”",
            "Complete a road hunt or contract to win her help.",
        )

    if not path:
        return (
            "He hears two rhythms in the shaft. Only one comes from the bell.",
            "“I let go of the rope an hour ago. Look at my hands. Still shaking.”",
            "Settle the mine at the Table or on a Hunt.",
        )
    participated = f.get("witnessed") == path or clears.get("mine")
    belief, line = {
        "rescue": (
            f"He saw {lore['ada']} leave the cage alive.",
            "“She asked if the stars were still there. I took her out the back way.”",
        ),
        "bounty": (
            "He heard the bell fall silent when the bounty was paid.",
            "“I still lower the lamp when I hear a cough. There’s no one down there.”",
        ),
        "expose": (
            "The crew now lets him decide when it is safe to ring.",
            "“I called a halt this morning. Nobody docked my pay.”",
        ),
    }[path]
    return belief, line, "" if participated else "Complete a mine hunt or contract."


def _contact(w, h, key):
    site, name, role = _CONTACTS[key]
    name = w["lore"].get(key, name)
    here = h["location"] == site
    flags = h["flags"]
    belief, reaction, task = _account(w, h, key)
    earned = not task
    claimed = key in flags.get("favored_by", ())
    eligible = earned and not claimed and not flags.get("favor")
    if claimed:
        help_text = "Crew favor claimed."
    elif not earned:
        help_text = task
    elif flags.get("favor"):
        help_text = "Your favor is waiting. Spend the one you hold first."
    elif not here:
        help_text = f"Visit {name} at {w['lore'][site]} for a crew favor."
    else:
        help_text = "A crew favor guarantees a check when offered. You can hold one."
    return {
        "id": key,
        "name": name,
        "role": role,
        "site": site,
        "here": here,
        "standing": "Trusted"
        if earned
        else "Waiting"
        if key == "nell"
        else "Acquainted"
        if site in h.get("seen", ()) or here
        else "Unmet",
        "belief": belief,
        "reaction": reaction,
        "earned": earned,
        "claimed": claimed,
        "canClaim": bool(eligible and here and not h.get("fight")),
        "help": help_text,
    }


def view(w, h):
    return {
        "contacts": [_contact(w, h, key) for key in _CONTACTS],
        "promise": _promise(w, h),
        "memories": h["flags"].get("testimony", []),
    }


def brief(w, h):
    """Keep even an unintentional party request free of one hero's confidences."""
    if h.get("party"):
        return {}
    key = _AT[h["location"]]
    local = _contact(w, h, key)
    context = {k: local[k] for k in ("name", "role", "belief", "standing", "reaction")}
    account = next(
        (m for m in h["flags"].get("testimony", ()) if m["contact"] == key), None
    )
    if account:
        context["witnessed_attempt"] = {**account, "action": account["action"][:240]}
    return context


def visit(w, h, contact_id):
    """Redeem help through the existing one-use crew favor mechanic."""
    if not isinstance(contact_id, str) or contact_id not in _CONTACTS:
        raise ValueError("Choose a known contact.")
    local = _contact(w, h, contact_id)
    if not local["here"]:
        raise ValueError("Travel to this contact first.")
    if h.get("fight"):
        raise ValueError("Finish the encounter first.")
    if not local["canClaim"]:
        raise ValueError(local["help"])
    flags = h["flags"]
    flags.setdefault("favored_by", []).append(contact_id)
    flags["favor"] = True
    line = f"{local['name']} · {local['reaction']} You earned a crew favor."
    h["log"].append({"who": "Journal", "text": line})
    del h["log"][:-120]
    return line
