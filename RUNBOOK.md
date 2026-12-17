# RUNBOOK

## Update the music volume helper (Ubuntu machine)
The app's **Game → Update** does not update the helper. Only needed when something in `helper/` changed.
- First time: `sudo apt install git pulseaudio-utils`, then `git clone https://github.com/netwerxs/BlindsUP.git`
- Later: `cd BlindsUP && git pull && sh helper/install.sh` (safe to re-run; restarts the service)
- Check: `systemctl --user status blindsup-volume`, then with music playing `~/.local/bin/blindsup-volume.py --list`
- Over SSH (UBNT-NUC): `ssh -i ~/.ssh/id_ed25519_murray55 murray@192.168.53.55` (not the `nuc2` alias), then the "Later" line. No `curl` on that machine.
- Over SSH (`pokertimer`): `ssh -i ~/.ssh/id_ed25519_murray55 blindsup@192.168.53.54`; `scp` `helper/install.sh` and `helper/blindsup-volume.py` to `~/blindsup-setup/helper/`, strip CRs (`sed -i "s/\r$//"`), run `sh install.sh`.
- Don't update on a Poker Night.
