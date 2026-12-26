#!/bin/bash
# groundcover recorder v2. Uses the Playwright + Chromium already installed in ~/.gc-recorder by v1.
cd "$(dirname "$0")" || exit 1
V="$HOME/.gc-recorder/venv"
if [ ! -x "$V/bin/python" ]; then
  python3 -m venv "$V" && "$V/bin/pip" install -q --upgrade pip && "$V/bin/pip" install -q playwright imageio-ffmpeg \
    && "$V/bin/python" -m playwright install chromium || { echo "Install failed"; exit 1; }
fi
# Playwright may have been updated without its browser: fetch the matching Chromium (a no-op when it is already there)
"$V/bin/python" -m playwright install chromium || { echo "Chromium download failed"; exit 1; }
exec "$V/bin/python" recorder.py "$@"
