# Play locally or host up to four heroes

## Start on Windows

1. Extract the game into a writable folder. Keep the folder separate from your other games. Install Python 3.11 or newer with the Python launcher or the option to add Python to PATH.
2. Double-click **start.bat** for solo play. **host.bat** allows friends to connect. Both open the same saved worlds and run the same edition of the game. Run only one launcher at a time.
3. Leave the terminal open. If the page does not open, use [the local game](http://127.0.0.1:8787/) in a normal browser window.
4. Use Ctrl+C in the terminal to stop. Friends can play only while the host is running.

On macOS or Linux use `python3 server.py` in the extracted folder. Add `--host` for private group play or `--no-browser` to skip opening a browser. If port 8787 is occupied, launch with `--port 8790` and keep using that port. No package installation, game account or cloud server is required.

## Give a friend a seat

1. The host runs **host.bat** and opens the loopback address above. Create or resume the desired world.
2. Use a trusted private network. For remote play, have everyone join a private Tailscale network. Friends enter the host's **numeric IPv4 address** and game port, for example `http://100.101.102.103:8787/`. The terminal lists likely addresses. On Windows, use `ipconfig` if the desired address is missing. A guest's own 127.0.0.1 address points to the guest's PC.
3. Share the current world invitation with one friend privately. They choose Join, enter the invitation and create a hero. A successful join replaces the invitation, so send the new one to the next person. The host and up to three friends can play in one world.
4. Travel to the same location to form a party. Each person uses a separate browser profile or computer. Tabs in one browser profile control the same hero.

The host uses loopback to manage local models and create worlds. Other network addresses are treated as players. The server accepts direct IPv4 connections from localhost, private LAN addresses and the Tailscale address range. The game uses plain HTTP. Use it only on a trusted private network or over an encrypted private tunnel. Keep your firewall enabled. Do not forward the game port to the public internet, put a reverse proxy in front of it, or expose the model server to friends. Anyone with direct access to the host PC can administer the game.

## Local model

The authored choices and card battles work offline. For generated worlds and improvised dialogue, start the LM Studio server on the host and load a chat model. Use the game's model selection on the host. The default address is `http://127.0.0.1:1234`. Generated scenes use relevant lore, recent dialogue and current events. Model output is constrained to words. Local game rules calculate every mechanical result.

For an alternate trusted endpoint, set `LASTCLAIM_LM_URL` to the base URL on the host before launch. Set `LASTCLAIM_LM_KEY` in the host process environment if the endpoint requires authentication. Keep credentials out of the game folder, screenshots and shared archives. If the model is unavailable, retry after starting the service or continue with the written actions. Other players can still make moves during a model request.

## Continue a game

The browser stores an HttpOnly session cookie. Return with the **same browser profile, host address and port**. Keep site cookies enabled and avoid private browsing. Clearing site data or switching from a LAN address to a Tailscale address can disconnect a player from their hero. Try the previous address and profile first.

The host saves successful actions in **data/lastclaim.sqlite3** next to the launcher. The folder contains the whole party’s characters, personal journals, invitations, session records and saved artwork. The [artwork guide](ARTWORK.md) explains player visibility, host moderation and image limits. Keep it private. Use `LASTCLAIM_DATA` before launch if you want a different save folder. Keep saves outside the web folder and keep using the same folder across updates.

## Reconnect a lost browser profile

The host can transfer one existing hero without resetting the world. Anyone with this one-use code can take the selected seat, so share it privately with the original player only.

1. On the host PC, open a second terminal in the game folder. Run `py -3 server.py --recover` on Windows or `python3 server.py --recover` on macOS or Linux. Use the same save directory as the running server.
2. Choose the matching world and hero by number. The command writes a code in **data/RECOVERY.txt**. It lasts 15 minutes. Creating a new code invalidates the previous one.
3. Give the player the code and delete the text file. Deleting the file does not cancel the code.
4. The player opens the normal game address in a browser profile with no heroes and enters the recovery code in **Join**. Existing name, deck, inventory and progress carry over. Any name or class selected on that screen is ignored for recovery.
5. Access to that hero moves from the old browser to the new one when the code is redeemed. Other seats in the old profile stay where they were.

## Back up or restore a world

- On the first launch each day with existing progress, the server copies the database to **data/backups/YYYY-MM-DD.sqlite3**. It retains seven launch-day copies. A day when you never launch the game produces no new copy.
- For a manual backup, stop the server and copy the complete data folder to a safe location. Back up before installing an update or moving to a new PC.
- To restore, stop the game and preserve the entire current folder elsewhere. Create a clean data folder and copy the chosen snapshot into it under the name **lastclaim.sqlite3**. Restart using the normal launcher and the same browser profile.
- Restoring a snapshot rolls everyone and all worlds back together, including the invitation, browser assignments and artwork from that day. Earlier backups may still contain images that players deleted later.

If an action appears to stall, refresh the page before trying it again. A response can be interrupted after a move is already saved.
