# Character and card artwork

## Try it with a friend

1. Outside combat, click your portrait or go to **Settings → My artwork**. In **Character**, select **Portrait**. Choose **Upload image** or drop a still JPEG, PNG or WebP onto the editor.
2. Drag to frame the crop and adjust the zoom. The arrow keys move it, + and − zoom, and Home resets the crop. Choose **Save crop**. Have a friend open **Party** and click your portrait or name.
3. Select **Cards** and choose a card. Give it a picture or a custom name of up to 24 printable characters. **Save name** also works without an image. The original name stays visible during play. The card’s cost, rules and upgrades stay the same.
4. Join a party and play the card. Your friend can inspect it in recent plays, even when it ends a fight. Try giving the same card two different looks on two heroes.

The browser accepts still pictures up to 16 MiB and 32 megapixels, with a maximum of 10,000 pixels on either side. Pick a larger source for a sharp crop. The browser sends the finished pixels to the game host and keeps the original file and its metadata on your device.

## Where each picture appears

| Picture | Crop in pixels | Who can see it |
| --- | --- | --- |
| Portrait | 384 × 384 | Players in your world, including on the map and in battle |
| Full portrait | 400 × 600 | Players inspecting you. It doubles as your portrait if you leave that slot empty. |
| Profile banner | 768 × 256 | Players opening your party profile |
| Card back | 300 × 420 | Players on your profile and at the battle table |
| Pip or a relic | 320 × 320 | You in the Forge and others viewing your profile |
| Card illustration | 480 × 320 | You and players who see the card played in your fight |
| Background | 960 × 540 | Only you, in this browser profile on this game address |

The host can review all assigned pictures and names for moderation. Other players receive card art and custom names for the last eight plays in their battle and on its results screen. This keeps unplayed cards out of the shared view. A picture reused in a public profile slot is visible on that profile.

To use the default visuals and names for everyone else, turn off **Show other players’ artwork and card names** in Settings. This browser will keep showing your own customizations.

## Reuse, restore or move your artwork

- **Saved art** lets you reuse a cropped picture from any hero you control on this host. For a different framing, start from the original file.
- **Restore default** clears the selected picture and any custom name on that card. The picture remains in Saved art. To delete it, unassign it from all slots on that hero, open Saved art as that hero and confirm **Delete**.
- **Import / export → Export pack** downloads an `appearance.lastclaim.json` file with your assigned crops and custom names. It excludes the personal background, unused pictures, original files, character progress, invitations and login information. Anyone with the file can see the pictures and names.
- On the destination hero, choose **Import pack**. Review the preview, select the changes you want, then choose **Apply selected**. Incompatible cards are skipped. The size limit is 32 MiB. Each change saves separately. If interrupted, review what was saved before retrying.

## Host controls and privacy

From the host PC, open **Settings → Host controls** outside battle. Each world starts with uploads enabled and a limit of 48 distinct pictures per hero. You can set a limit from 1 to 100. Lowering it leaves earlier pictures in place. Pausing uploads blocks new pictures and custom names. To take an existing picture or name off a profile or card, choose **Remove** and confirm. The owner keeps their saved copy.

Use the game with people you trust on a [private network](HOSTING.md). The host saves cropped pictures in the local game database and sends them on demand to authorized browsers. They do not go to GitHub or the Dungeon Master. The person running the host has access to the database. Deleting artwork cannot retract copies already saved in browsers, appearance packs or backups. Clearing browser data can also remove your personal background and disconnect your seat.
