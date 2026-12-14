"""Starting stories and optional regional challenges. All rewards are game rules."""

from . import combat, projects, story

# All can be played with the narrator offline. Keep the same role keys as a
# generated adventure so the investigation, witnesses and lift can use either.
SETTINGS = {
    "salt": story.DEFAULT_LORE,
    "ash": {
        "title": "The Cinder Tithe",
        "town": "Gloambridge",
        "road": "The Pyre Steps",
        "mine": "The Red Choir",
        "quarry": "Glasscut",
        "ada": "Senna",
        "nell": "Rue",
        "boss": "Calder",
        "company": "The Votive Guild",
        "quarry_foe": "Glass Penitent",
        "road_foe": "Censer Bearer",
        "intro": "The priests swear the city furnace feeds on prayers. Last night the ashes learned to beg.",
        "premise": "The guild burns salt from the tombs to keep the city warm. The dead have come to collect the wages that bought the fire.",
        "hook": "Rue cups a soot-black whistle in her hands. “They put my mother in the furnace. Why can I hear her singing when they open the door?”",
        "secret": "Calder forged the miners’ signatures on the fuel orders. Every toll of the bell draws another shift from the ashes, and every bounty buys the guild a new winter.",
    },
    "tide": {
        "title": "Low Water",
        "town": "Last Harbour",
        "road": "The Drowned Mile",
        "mine": "Saint Silt",
        "quarry": "Whalefall",
        "ada": "Enid",
        "nell": "Kit",
        "boss": "Morrow",
        "company": "The Sounding House",
        "quarry_foe": "Brine Widow",
        "road_foe": "Wreck Collector",
        "intro": "At low water the whole town can see the mine below the bay. The lamps are still lit. The windows have been opening, one by one.",
        "premise": "The company keeps a lift running to the flooded seams. For each drowned worker delivered to the weighhouse, the sea gives up a strip of land.",
        "hook": "Kit plays a tin whistle down a drain. From under the cobbles comes a wet, impatient voice. “Again, love. Slower this time.”",
        "secret": "Morrow put the crew’s names on the deeds to the seabed. The bell calls the drowned to work off a debt that grows with every yard of land the company takes.",
    },
}
BONUSES = {
    "salt": ("ore", 2, "+2 ore"),
    "ash": ("gold", 12, "+12 gold"),
    "tide": ("marks", 1, "+1 mark"),
}


def choose(action):
    key = action.get("theme", "salt")
    if not isinstance(key, str) or key not in SETTINGS:
        raise ValueError("Choose a valid world.")
    return key


def preview(key):
    lore = SETTINGS[key]
    return {
        "id": key,
        **projects.THEMES[key],
        "title": lore["title"],
        "intro": lore["intro"],
        "omen": {**combat.OMENS[key], "bonus": BONUSES[key][2]},
    }


def pay_omen(hero, key):
    resource, amount, label = BONUSES[key]
    hero[resource] += amount
    return f"{combat.OMENS[key]['name']} {label}."
