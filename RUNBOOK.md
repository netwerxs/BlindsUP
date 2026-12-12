# RUNBOOK

## Update the music volume helper (Ubuntu machine)
The app's **Game → Update** does not update the helper. Only needed when something in `helper/` changed.
- First time: `sudo apt install git pulseaudio-utils`, then `git clone https://github.com/netwerxs/BlindsUP.git`
- Later: `cd BlindsUP && git pull && sh helper/install.sh` (safe to re-run; restarts the service)
- Check: `systemctl --user status blindsup-volume`, then with music playing `~/.local/bin/blindsup-volume.py --list`
- Don't update on a Poker Night.
