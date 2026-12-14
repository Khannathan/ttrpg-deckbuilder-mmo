"""Private cropped artwork. The database stores normalized PNGs, never source files."""

from __future__ import annotations

import base64
import binascii
import hashlib
import re
import struct
import zlib

from . import economy, session

SIZES = {
    "portrait": (384, 384),
    "full": (400, 600),
    "banner": (768, 256),
    "back": (300, 420),
    "pip": (320, 320),
    "card": (480, 320),
    "relic": (320, 320),
}
MAX_BODY = max(w * h for w, h in SIZES.values()) * 4 + 4096
DEFAULT_POLICY = {"enabled": True, "limit": 48}
FIELDS = {
    "upload": {"slot", "pixels", "alias"},
    "alias": {"slot", "alias"},
    "reset": {"slot"},
    "delete": {"id"},
    "policy": {"enabled", "limit"},
    "moderate": {"target", "slot"},
}


def initialize(db):
    db.execute(
        "CREATE TABLE IF NOT EXISTS artwork (id TEXT PRIMARY KEY, png BLOB NOT NULL)"
    )
    db.execute(
        "CREATE TABLE IF NOT EXISTS gallery (world TEXT NOT NULL, hero TEXT NOT NULL, "
        "id TEXT NOT NULL, slot TEXT NOT NULL, width INTEGER NOT NULL, height INTEGER NOT NULL, "
        "PRIMARY KEY(world, hero, id))"
    )
    db.execute("CREATE INDEX IF NOT EXISTS art_uses ON gallery(id)")


def _chunk(kind, data):
    return (
        struct.pack(">I", len(data))
        + kind
        + data
        + struct.pack(">I", binascii.crc32(kind + data))
    )


def _encode_pixels(value, width, height):
    # Three bytes per pixel means base64 always has exactly four characters per pixel.
    if not isinstance(value, str) or len(value) != width * height * 4:
        raise ValueError("The crop does not fit this picture slot.")
    try:
        rgb = base64.b64decode(value, validate=True)
    except (ValueError, binascii.Error):
        raise ValueError(
            "Invalid image data. Select a picture and crop again."
        ) from None
    pitch = width * 3
    if len(rgb) != pitch * height:
        raise ValueError("Invalid crop size.")
    header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    digest = hashlib.sha256(header + rgb).hexdigest()
    rows = b"".join(b"\x00" + rgb[i : i + pitch] for i in range(0, len(rgb), pitch))
    png = (
        b"\x89PNG\r\n\x1a\n"
        + _chunk(b"IHDR", header)
        + _chunk(b"IDAT", zlib.compress(rows, 3))
        + _chunk(b"IEND", b"")
    )
    return digest, png


def _dimensions(hero, slot):
    if isinstance(slot, str):
        kind, dot, item = slot.partition(".")
        if kind == "card" and item in economy.view(hero)["cards"]:
            return SIZES["card"]
        if kind == "relic" and item in economy.RELICS:
            return SIZES["relic"]
        if not dot and kind not in ("card", "relic") and kind in SIZES:
            return SIZES[kind]
    raise ValueError("Choose a valid slot for this hero.")


def _alias(hero, slot, text):
    if not slot.startswith("card.") or not isinstance(text, str):
        raise ValueError("Only cards can have a custom name.")
    label = text.strip()
    if len(label) > 24 or (label and not label.isprintable()):
        raise ValueError("Use up to 24 printable characters for a card name.")
    if label:
        hero.setdefault("aliases", {})[slot] = label
    else:
        hero.get("aliases", {}).pop(slot, None)


def _delete(db, world, hero, key):
    if not isinstance(key, str) or not re.fullmatch(r"[a-f0-9]{64}", key):
        raise ValueError("Select a saved picture.")
    if key in hero.get("art", {}).values():
        raise ValueError(
            "This picture is still assigned. Reset or replace it in every slot first."
        )
    db.execute("PRAGMA secure_delete=ON")
    removed = db.execute(
        "DELETE FROM gallery WHERE world=? AND hero=? AND id=?",
        (world["id"], hero["id"], key),
    )
    if not removed.rowcount:
        raise ValueError("That picture does not belong to this hero.")
    db.execute(
        "DELETE FROM artwork WHERE id=? AND NOT EXISTS (SELECT 1 FROM gallery WHERE id=?)",
        (key, key),
    )


def apply(db, state, pid, host, action):
    world, hero = session.current(state, pid)
    if action.get("heroId") != hero["id"]:
        raise ValueError("Your selected hero changed. Refresh and try again.")
    op = action["op"]
    if op not in FIELDS or set(action) - FIELDS[op] - {"heroId", "op"}:
        raise ValueError("Invalid artwork request.")
    if op in ("moderate", "policy"):
        if not host:
            raise ValueError("Only the host may manage this world's artwork.")
    elif hero.get("fight"):
        raise ValueError("Finish the fight before changing artwork.")
    if op == "policy":
        enabled, limit = action.get("enabled"), action.get("limit")
        if type(enabled) is not bool or type(limit) is not int or not 1 <= limit <= 100:
            raise ValueError("Choose a limit of 1 to 100 pictures per hero.")
        world["artPolicy"] = {"enabled": enabled, "limit": limit}
        return "Artwork settings saved for this world."
    if op == "delete":
        _delete(db, world, hero, action.get("id"))
        return "Picture removed from this hero’s library."
    if op == "moderate":
        target = action.get("target")
        if not isinstance(target, str) or target not in world["heroes"]:
            raise ValueError("Choose a hero in this world.")
        hero = world["heroes"][target]
    slot = action.get("slot")
    width, height = _dimensions(hero, slot)
    if op in ("reset", "moderate"):
        hero.get("art", {}).pop(slot, None)
        hero.get("aliases", {}).pop(slot, None)
        return "Original appearance restored."
    policy = world.get("artPolicy", DEFAULT_POLICY)
    if not policy["enabled"] and (
        op == "upload" or str(action.get("alias", "")).strip()
    ):
        raise ValueError("The host has paused uploads and custom names in this world.")
    if op == "alias" or "alias" in action:
        _alias(hero, slot, action.get("alias"))
    if op == "alias":
        return "Card name updated."
    key, png = _encode_pixels(action.get("pixels"), width, height)
    seat = (world["id"], hero["id"])
    if not db.execute(
        "SELECT 1 FROM gallery WHERE world=? AND hero=? AND id=?", (*seat, key)
    ).fetchone():
        count = db.execute(
            "SELECT COUNT(*) FROM gallery WHERE world=? AND hero=?", seat
        ).fetchone()[0]
        if count >= policy["limit"]:
            raise ValueError(
                "Picture limit reached. Delete an unused picture from this hero’s library."
            )
        db.execute("INSERT OR IGNORE INTO artwork VALUES (?,?)", (key, png))
        db.execute(
            "INSERT INTO gallery VALUES (?,?,?,?,?,?)",
            (*seat, key, slot, width, height),
        )
    hero.setdefault("art", {})[slot] = key
    return "Picture saved and equipped."


def decorate(db, state, pid, host, view):
    """Load only metadata for the current browser's roster, never image bytes."""
    if "me" not in view:
        return
    gallery = []
    for wid, hid in state.get("roster", {}).get(pid, []):
        rows = db.execute(
            "SELECT id,slot,width,height FROM gallery WHERE world=? AND hero=? ORDER BY rowid DESC",
            (wid, hid),
        )
        gallery.extend(
            {"id": key, "slot": slot, "width": w, "height": h, "heroId": hid}
            for key, slot, w, h in rows
        )
    view.update(artLibrary=gallery, artPolicy={**DEFAULT_POLICY, "used": 0})
    if not view["me"]:
        return
    world, hero = session.current(state, pid)
    view["me"] = {"art": {}, "aliases": {}, **view["me"]}
    view["artPolicy"] = {
        **world.get("artPolicy", DEFAULT_POLICY),
        "used": sum(item["heroId"] == hero["id"] for item in gallery),
    }
    if host:
        view["artModeration"] = {
            hid: {"art": h.get("art", {}), "aliases": h.get("aliases", {})}
            for hid, h in world["heroes"].items()
        }


def fetch(db, state, pid, host, key):
    """A digest alone never grants read access, even for a local host."""
    if not re.fullmatch("[a-f0-9]{64}", key):
        return None
    seats = {tuple(pair) for pair in state.get("roster", {}).get(pid, [])}
    if not seats:
        return None
    owners = db.execute("SELECT world,hero FROM gallery WHERE id=?", (key,))
    if not any(row in seats for row in owners):
        if pid not in state.get("active", {}):
            return None
        world, viewer = session.current(state, pid)
        visible = world["heroes"] if host else session.shared_art(world, viewer)
        if not any(key in h.get("art", {}).values() for h in visible.values()):
            return None
    row = db.execute("SELECT png FROM artwork WHERE id=?", (key,)).fetchone()
    return row[0] if row else None
