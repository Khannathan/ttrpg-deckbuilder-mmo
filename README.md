# The Last Claim

*The night shift walked home this morning. The undertaker recognized all eleven miners. She buried them last winter.*

This is a first playable chapter for one to four people. A single character can spend the night talking to a local Dungeon Master, playing cards, or moving between the two. The company wants a bounty collected. A girl with a tin whistle wants her mother back.

**Version 0.3.0** · [Download the latest ZIP](https://github.com/Khannathan/ttrpg-deckbuilder-mmo/archive/refs/heads/main.zip) · [Share character and card artwork](docs/ARTWORK.md) · [Original playable version](https://github.com/Khannathan/ttrpg-deckbuilder-mmo/tree/20e6fa74ec8feca3cb47d29e04894c7fd10c7d89)

## New in 0.3 · A world that remembers

In **The Cinder Tithe**, the ashes of the city furnace have learned to beg. In **Low Water**, people can see the lamps of a working mine below the bay. Pick either from **New adventure** or return to Greyhaven. All three work offline.

- On **The Table**, start a check and choose **Try my own plan**. Combine cards, call in a favor or risk a setback. Open **Journal → People** to see who witnessed your attempt and what they believe.
- In **The Hunt**, opt into a regional omen. Break a salt shell, open with Guard against a cinder storm or save an action for high tide.
- In **Journal → Public works**, see what your friends repaired while you were away. A contract at the Table can finish the work a friend started on a hunt.

[Try a short playthrough and learn the new rules](docs/LIVING-WORLD.md) · [Development roadmap](docs/ROADMAP.md)

## Launch on Windows

1. Extract the whole archive to its own writable folder. You need **Python 3.11 or newer** and a current browser. No package installation is needed. If Python is missing, use the [Windows installer](https://www.python.org/downloads/windows/) with the launcher or PATH option.
2. Double-click **start.bat**. Leave the terminal open. If the browser stays closed, open [the game](http://127.0.0.1:8787/).
3. Name a hero and choose a calling. **Enter the Table** starts the mystery. **Start a Hunt** opens the battle selector. Both work immediately with no model running.
4. Use **Ctrl+C** in the terminal to stop. Restart in the same browser profile to continue. Saves and automatic backups live in the **data** folder.

For Linux or macOS, run `python3 server.py` in this folder. The web page needs the game server. Opening the HTML file by itself will not start the game.

## Upgrading from The Last Claim 0.1 or 0.2

1. Stop the old server with **Ctrl+C**. Keep that installation as a backup.
2. Extract the new ZIP into a **fresh folder**. Before launching, copy the entire **data** folder from the old game into the new folder beside **start.bat**. If you set `LASTCLAIM_DATA`, back up that folder and continue using the same location.
3. Run **start.bat** or **host.bat** from the new folder. Return with the same browser profile, address and port. Friends can refresh their existing tabs. If you see the new-hero screen unexpectedly, check the data path and [recover your seat](docs/HOSTING.md#reconnect-a-lost-browser-profile) before creating a new hero.

Existing campaigns, including previously generated worlds, use The Salt Wake. Your heroes, artwork, previous choices and unfinished battles carry over. The game uses existing milestones for trust. Project progress and witness records of new plans start with this update. To try a different setting, choose **Settings → New adventure**. Switch back through **Settings → Campaigns**.

Only the host needs to install updates. The game lives in [this public repository](https://github.com/Khannathan/ttrpg-deckbuilder-mmo). You can skip Git, GitHub CLI and the old publishing script. Keep saves and personal artwork private.

## Make a hero your own

Click your **portrait** outside battle or use **Settings → My artwork**. Drop in a picture, adjust the crop, and save. In **Deck**, choose a card and click **Customize card** to give your copy a different picture or name. A teammate can use the same card with a completely different look. During the fight, open recent plays to see each hero’s version.

The host stores cropped pictures with the game save. Friends receive them as needed. You can turn off other players’ artwork, review someone’s profile in **Party**, or export your look to another world. See the [artwork guide](docs/ARTWORK.md) for visibility, host controls and file limits.

## A first evening

I recommend a **Warden**. Give Nell your word, then open **The Hunt**. Clear the Salt Quarry or take on Tithe Road. Claim a card from the star at the top and try swapping it into your deck. Bring the whistle to Eleven Bells. Watch the enemies' first intentions and decide what you can afford to ignore. If you would prefer to solve the mystery through conversation, visit Eleven Bells from **The Table** or the map.

- [Playing guide](docs/PLAYING.md) covers builds, loot, party decisions and a way to compare both playstyles.
- [Hosting and recovery](docs/HOSTING.md) covers LAN play, LM Studio, backups and reconnecting a lost seat.
- For co-op, use **host.bat** instead of start.bat. Share the private address and one-use code from **Party** with a trusted friend. Keep the host running. Each player needs a separate device or browser profile.
- For unscripted dialogue, load a chat model in LM Studio and start its local server. Use the gear icon, **Find models**, select a model and **Save model**. Leave the model ID blank to play with only the written choices. **Create world** uses the model to recast the mystery in a setting you describe.

## What this build covers

Version 0.3.0 offers three starting adventures with one region each, four destinations, three callings, 28 card designs across those callings, six relics, a companion and ten tiers at each hunt site. It supports three permanent endings with different rematches and follow-up work. Additional worlds share the map layout, progression and underlying mystery. Each uses the art and incidents of its chosen theme. The local DM improvises within that framework. The game owns dice, stats, checks, costs, combat and loot. There is no option to delegate those numbers to the model.

This is a private, host-run game. There is no public matchmaking, persistent online service, full MMO economy or migration of saves from ttrpg-llm-dm. The host PC must be running for friends to play. Difficulty, reward pacing and DM quality need human playtesting.

## Source and verification

The project is independent of [Khannathan's original TTRPG](https://github.com/Khannathan/ttrpg-llm-dm/tree/60742c3be99c6bd65a3495625c1eca0594c6c6a6). Its design owes the two playstyles, local Dungeon Master and shared-world premise to that project and the supplied feature inventory. This build has its own code, artwork, launcher and database. The illustrations were generated for this game. DM Sans and Fraunces are bundled under the SIL Open Font License with notices in **web/fonts**.

From the project directory run the following commands with your Python interpreter.

```sh
python -m unittest discover -v
python -m tests.test_combat --balance
python -m tests.test_combat --balance-hard
python -m tests.test_omens --balance
```

The test suite uses temporary saves and a scripted model. Each test_combat balance command runs 1,380 encounters with fixed seeds and the Press on order. The samples mix different levels, parties, objectives and equipment. The omen comparison runs 3,600 fights across the normal rules and the three omens. These results help compare rules and do not predict a person's win rate.
