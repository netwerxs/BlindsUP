# RUNBOOK

## Update the music volume helper (Ubuntu machine)
The app's **Game → Update** does not update the helper. Only needed when something in `helper/` changed.
- First time: `sudo apt install git pulseaudio-utils`, then `git clone https://github.com/netwerxs/BlindsUP.git`
- Later: `cd BlindsUP && git pull && sh helper/install.sh` (safe to re-run; restarts the service)
- Check: `systemctl --user status blindsup-volume`, then with music playing `~/.local/bin/blindsup-volume.py --list`
- Over SSH (UBNT-NUC): `ssh -i ~/.ssh/id_ed25519_murray55 murray@192.168.53.56` (address changes; see below; not the `nuc2` alias), then the "Later" line. No `curl` on that machine.
- If an address stops answering (they are DHCP): scan 192.168.53.1-254 for port 22 and try the key as `murray` / `blindsup`; `hostname` says which (UBNT-NUC = murray, pokertimer = blindsup).
- Over SSH (`pokertimer`): `ssh -i ~/.ssh/id_ed25519_murray55 blindsup@192.168.53.54`; `scp` `helper/install.sh` and `helper/blindsup-volume.py` to `~/blindsup-setup/helper/`, strip CRs (`sed -i "s/\r$//"`), run `sh install.sh`.
- If `install.sh` changed the extension (like button, YouTube Music volume), close and reopen the BlindsUP Music window afterwards.
- Don't update on a Poker Night.

## "Poker Night" desktop icon (both Ubuntu machines)
Sets system volume 100% and the BlindsUP slider 45%, shuffle-plays the BlindsUP playlist with Autoplay on (done by the extension `install.sh` writes, so run that first), opens BlindsUP.
- Script: `helper/blindsup-poker.py`, installed as `~/.local/bin/blindsup-poker.py` (not by `install.sh`): `scp` it over and `install -m 755` it.
- The playlist id is the argument on the `Exec=` line of `~/Desktop/blindsup-poker.desktop`; change it there if the playlist is replaced (it is the `list=` part of the playlist's address).
