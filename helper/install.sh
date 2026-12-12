#!/bin/sh
# Installs the BlindsUP music volume helper for the current user (no sudo).
set -e

command -v pactl >/dev/null || { echo "pactl not found: sudo apt install pulseaudio-utils"; exit 1; }
command -v python3 >/dev/null || { echo "python3 not found"; exit 1; }

BROWSER=$(command -v chromium || command -v chromium-browser || true)
[ -n "$BROWSER" ] || { echo "chromium not found"; exit 1; }

# A snap Chromium can only write inside its own folder.
case "$BROWSER" in
  /snap/*) PROFILE="$HOME/snap/chromium/common/blindsup-music" ;;
  *)       PROFILE="$HOME/.config/blindsup-music" ;;
esac

SRC=$(cd "$(dirname "$0")" && pwd)
install -D -m 755 "$SRC/blindsup-volume.py" "$HOME/.local/bin/blindsup-volume.py"

mkdir -p "$HOME/.config/systemd/user" "$HOME/.local/share/applications"

cat > "$HOME/.config/systemd/user/blindsup-volume.service" <<EOF
[Unit]
Description=BlindsUP music volume helper

[Service]
ExecStart=/usr/bin/env python3 $HOME/.local/bin/blindsup-volume.py
Restart=on-failure

[Install]
WantedBy=default.target
EOF

cat > "$HOME/.local/share/applications/blindsup-music.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=BlindsUP Music
Comment=YouTube Music with its own volume slider in BlindsUP
Exec=$BROWSER --user-data-dir=$PROFILE --no-first-run --app=https://music.youtube.com
Icon=multimedia-audio-player
Terminal=false
Categories=AudioVideo;
EOF

systemctl --user daemon-reload
systemctl --user enable blindsup-volume.service
systemctl --user restart blindsup-volume.service

echo "Done. Open 'BlindsUP Music' from the app menu and sign in to YouTube Music,"
echo "then press Update in BlindsUP's Game menu."
