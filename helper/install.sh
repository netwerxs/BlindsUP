#!/bin/sh
# Installs the BlindsUP music volume helper for the current user (no sudo).
set -e

command -v pactl >/dev/null || { echo "pactl not found: sudo apt install pulseaudio-utils"; exit 1; }
command -v python3 >/dev/null || { echo "python3 not found"; exit 1; }

BROWSER=$(command -v chromium || command -v chromium-browser || true)
[ -n "$BROWSER" ] || { echo "chromium not found"; exit 1; }

# A snap Chromium can only write inside its own folder.
case "$BROWSER" in
  /snap/*) BASE="$HOME/snap/chromium/common" ;;
  *)       BASE="$HOME/.config" ;;
esac
PROFILE="$BASE/blindsup-music"
EXT="$BASE/blindsup-yt-volume"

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

# YouTube Music starts its own slider low, under the one in BlindsUP. This
# extension, loaded only by BlindsUP Music, holds it at 100%. It also presses
# thumbs-up when BlindsUP's like button asks the helper to.
mkdir -p "$EXT"
cat > "$EXT/manifest.json" <<'EOF'
{
  "manifest_version": 3,
  "name": "BlindsUP: YouTube Music volume and like",
  "version": "1.1",
  "host_permissions": ["http://127.0.0.1:8765/*"],
  "background": { "service_worker": "background.js" },
  "content_scripts": [
    { "matches": ["https://music.youtube.com/*"], "js": ["volume.js"], "world": "MAIN" },
    { "matches": ["https://music.youtube.com/*"], "js": ["like.js"] }
  ]
}
EOF
cat > "$EXT/volume.js" <<'EOF'
setInterval(() => {
  const player = document.getElementById('movie_player');
  if (player?.getVolume && player.getVolume() !== 100) player.setVolume(100);
  // The knob keeps its own value: move it as a drag would, so YouTube Music
  // saves 100 too. The second line is for its older player bar.
  const knob = document.querySelector('input[type="range"][aria-label="Volume"]');
  if (knob && Number(knob.value) !== 100) {
    Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set.call(knob, '100');
    for (const type of ['input', 'change']) knob.dispatchEvent(new Event(type, { bubbles: true }));
  }
  const bar = document.querySelector('ytmusic-player-bar');
  if (Number(bar?.querySelector('#volume-slider')?.value ?? 100) !== 100) bar.updateVolume?.(100);
}, 1000);
EOF

cat > "$EXT/like.js" <<'EOF'
// Tells the helper whether the song showing is liked, and likes it when asked.
setInterval(() => {
  const thumbs = document.querySelector('ytmusic-player-bar ytmusic-like-button-renderer');
  const status = thumbs?.getAttribute('like-status') || 'none';
  chrome.runtime.sendMessage({ status }, reply => {
    if (chrome.runtime.lastError || !reply?.like || status === 'LIKE') return;
    thumbs?.querySelector('#button-shape-like button, .like')?.click();
  });
}, 1000);
EOF
cat > "$EXT/background.js" <<'EOF'
// Only the extension's own process may call the helper, not the page's scripts.
chrome.runtime.onMessage.addListener(({ status }, sender, respond) => {
  fetch('http://127.0.0.1:8765/ext?status=' + encodeURIComponent(status), { method: 'POST' })
    .then(r => r.json()).then(respond)
    .catch(() => respond({}));
  return true;
});
EOF

cat > "$HOME/.local/share/applications/blindsup-music.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=BlindsUP Music
Comment=YouTube Music with its own volume slider in BlindsUP
Exec=$BROWSER --user-data-dir=$PROFILE --no-first-run --load-extension=$EXT --app=https://music.youtube.com
Icon=multimedia-audio-player
Terminal=false
Categories=AudioVideo;
EOF
# A copy of the icon on the desktop gets the same command.
if [ -f "$HOME/Desktop/blindsup-music.desktop" ]; then
  cp "$HOME/.local/share/applications/blindsup-music.desktop" "$HOME/Desktop/blindsup-music.desktop"
fi

systemctl --user daemon-reload
systemctl --user enable blindsup-volume.service
systemctl --user restart blindsup-volume.service

echo "Done. Open 'BlindsUP Music' from the app menu and sign in to YouTube Music,"
echo "then press Update in BlindsUP's Game menu."
