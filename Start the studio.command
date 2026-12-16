#!/bin/bash
# Double-click this on a Mac. On Windows, use "Start the studio.cmd".
cd "$(dirname "$0")" || exit 1
py="$HOME/.cache/video-editor/studio-venv/bin/python"
wait_for_key() { printf '\nPress any key to close. '; read -r -n 1; }
if [ ! -x "$py" ]; then
  echo 'This Mac is not set up yet. Read "docs/church-laptop.md", then run setup.sh.'
  wait_for_key; exit 1
fi
if ! "$py" -c "import cv2, numpy, PIL, faster_whisper" 2>/dev/null; then
  "$py" scripts/doctor.py
  printf '\nPut the lines marked MUST FIX right, then open the studio again.\n'
  wait_for_key; exit 1
fi
"$py" studio/server.py --open
printf '\nThe studio has closed. Anything that was being cut carries on when you open it again.\n'
wait_for_key
