# The Last Claim

*The night shift walked home this morning. The undertaker recognized all eleven miners. She buried them last winter.*

This is a first playable chapter for one to four people. A single character can spend the night talking to a local Dungeon Master, playing cards, or moving between the two. The company wants a bounty collected. A girl with a tin whistle wants her mother back.

## Launch on Windows

1. Extract the whole archive to its own writable folder. You need **Python 3.11 or newer** and a current browser. No package installation is needed. If Python is missing, use the [Windows installer](https://www.python.org/downloads/windows/) with the launcher or PATH option.
2. Double-click **start.bat**. Leave the terminal open. If the browser stays closed, open [the game](http://127.0.0.1:8787/).
3. Name a hero and choose a calling. **Enter the Table** starts the mystery. **Start a Hunt** opens the battle selector. Both work immediately with no model running.
4. Use **Ctrl+C** in the terminal to stop. Restart in the same browser profile to continue. Saves and automatic backups live in the **data** folder.

For Linux or macOS, run `python3 server.py` in this folder. The web page needs the game server. Opening the HTML file by itself will not start the game.

## A first evening

I recommend a **Warden**. Give Nell your word, then open **The Hunt**. Clear the Salt Quarry or take on Tithe Road. Claim a card from the star at the top and try swapping it into your deck. Bring the whistle to Eleven Bells. Watch the enemies' first intentions and decide what you can afford to ignore. If you would prefer to solve the mystery through conversation, visit Eleven Bells from **The Table** or the map.

- [Playing guide](docs/PLAYING.md) covers builds, loot, party decisions and a way to compare both playstyles.
- [Hosting and recovery](docs/HOSTING.md) covers LAN play, LM Studio, backups and reconnecting a lost seat.
- For co-op, use **host.bat** instead of start.bat. Share the private address and one-use code from **Party** with a trusted friend. Keep the host running. Each player needs a separate device or browser profile.
- For unscripted dialogue, load a chat model in LM Studio and start its local server. Use the gear icon, **Find models**, select a model and **Save model**. Leave the model ID blank to play with only the written choices. **Create world** uses the model to recast the mystery in a setting you describe.

## What this build covers

Version 0.1.0 contains one region, four destinations, three callings, 28 card designs across those callings, six relics, a companion and ten tiers at each hunt site. It supports three permanent endings with different rematches and follow-up work. Additional worlds use the same map layout, artwork, progression and underlying mystery. The local DM improvises within that framework. The game owns dice, stats, checks, costs, combat and loot. There is no option to delegate those numbers to the model.

This is a private, host-run game. There is no public matchmaking, persistent online service, full MMO economy or migration of saves from the older game. The host PC must be running for friends to play. Difficulty, reward pacing and DM quality need human playtesting.

## Source and verification

The project is independent of [Khannathan's original TTRPG](https://github.com/Khannathan/ttrpg-llm-dm/tree/60742c3be99c6bd65a3495625c1eca0594c6c6a6). Its design owes the two playstyles, local Dungeon Master and shared-world premise to that project and the supplied feature inventory. This build has its own code, artwork, launcher and database. The illustrations were generated for this game. DM Sans and Fraunces are bundled under the SIL Open Font License with notices in **web/fonts**.

From the project directory run the following commands with your Python interpreter.

```sh
python -m unittest discover -v
python -m tests.test_combat --balance
python -m tests.test_combat --balance-hard
```

The test suite uses temporary saves and a scripted model. Each balance command runs 1,380 encounters with fixed seeds and the Press on order. The samples mix different levels, parties, objectives and equipment. These results help compare rules and do not predict a person's win rate.

## Optional private GitHub repository

The download is an independent Git checkout on **main**, with no remote. You can play without Git or GitHub. To publish this initial version to your own account, install Git and GitHub CLI, then sign in to **Khannathan** with `gh auth login`. Run **publish-private.bat** once from the extracted checkout. It requests a new private repository named **Khannathan/ttrpg-deckbuilder-mmo**. It pushes committed history only and never stages saves. If the folder already has a remote or the name is taken, it stops. The game launchers never invoke publishing.
