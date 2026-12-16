#!/bin/bash
# Gets a Mac ready for the Forge clip studio. In Terminal, on the internet:
#   bash setup.sh                    what the studio must have
#   bash setup.sh --voice            also: his voice in front of the instruments (about 1.5 GB)
#   bash setup.sh --words            also: captions that land exactly on the word (about 2 GB)
#   bash setup.sh --voice --words    both
# It is safe to run again: what is already there is left alone.
set -e
cd "$(dirname "$0")"
stop() { printf '\nSTOP: %s\n' "$1"; exit 1; }
voice=; words=
for a in "$@"; do
  case "$a" in --voice) voice=1 ;; --words) words=1 ;; *) stop "I do not know $a. Use --voice, --words or both." ;; esac
done

[ "$(uname -s)" = Darwin ] || stop "This one is for a Mac. On Windows, run setup.ps1."
[ "$(uname -m)" = arm64 ] || stop "This Mac has an Intel chip. The studio needs an Apple chip: M1 or newer."
[ "$(sw_vers -productVersion | cut -d. -f1)" -ge 15 ] || stop "This Mac is on macOS $(sw_vers -productVersion). Update it to macOS 15 or newer first: System Settings, General, Software Update."
[ -x /opt/homebrew/bin/brew ] || stop "Homebrew is not installed. Open https://brew.sh, copy the line at the top of that page into Terminal, and follow it. Then run this again."
export PATH="/opt/homebrew/bin:$PATH"

have() { brew list --formula "$1" >/dev/null 2>&1; }
for p in ffmpeg-full uv deno; do have "$p" || brew install "$p" || stop "Installing $p did not work. Check the internet, then run this again."; done

tools="$HOME/.cache/video-editor"
room() {                                                         # room <name> <Python>: each tool keeps to its own Python
  [ -x "$tools/$1/bin/python" ] || uv venv --python "$2" "$tools/$1" || stop "Making a place for $1 did not work. Check the internet, then run this again."
}
put() { uv pip install --python "$@" || stop "That install did not work. Check the internet, then run this again."; }

room studio-venv 3.14
py="$tools/studio-venv/bin/python"
"$py" -c "import cv2, numpy, PIL, faster_whisper, yt_dlp" 2>/dev/null || put "$py" -r requirements.txt

if [ -n "$voice" ]; then
  room clearvoice-venv 3.12
  vpy="$tools/clearvoice-venv/bin/python"; place="$HOME/.cache/forge-voice"; model="$place/htdemucs.th"
  mkdir -p "$place"
  "$vpy" -c "import torch, numpy" 2>/dev/null || put "$vpy" "numpy<2" torch==2.15.0 torchaudio==2.11.1
  [ -d "$place/lib/demucs" ] || put "$vpy" --target "$place/lib" --no-deps demucs==4.0.1 dora-search==0.1.13 einops julius omegaconf openunmix==1.3.0 PyYAML retrying tqdm treetable antlr4-python3-runtime==4.9.3
  if [ ! -f "$model" ]; then
    curl -fL -o "$model.part" https://dl.fbaipublicfiles.com/demucs/hybrid_transformer/955717e8-8726e21a.th || stop "The voice file did not download. Check the internet, then run this again."
    if [ "$(shasum -a 256 "$model.part" | cut -d' ' -f1)" != 8726e21a993978c7ba086d3872e7608d7d5bfca646ca4aca459ffda844faa8b4 ]; then
      rm "$model.part"; stop "The voice file did not arrive whole. Run this again."
    fi
    mv "$model.part" "$model"
  fi
fi
if [ -n "$words" ]; then
  room whisperx-venv 3.12
  wpy="$tools/whisperx-venv/bin/python"
  "$wpy" -c "import whisperx" 2>/dev/null || put "$wpy" whisperx==3.8.6 torch==2.8.0 torchaudio==2.8.0
fi

chmod +x "Start the studio.command"                              # a copy made on Windows forgets that this can be opened
printf '\nThis Mac:\n\n'
"$py" scripts/doctor.py
