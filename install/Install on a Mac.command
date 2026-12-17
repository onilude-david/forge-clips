#!/bin/bash
# Installs the Forge clip studio on a Mac (macOS 15 or newer, Apple or Intel chip). Double-click it.
# It is safe to run again: what is already there is left alone, and the studio is brought up to date.
here="$(cd "$(dirname "$0")" && pwd)"
root="${FORGE_ROOT:-$HOME}"                                      # where "The Forge" goes; only a test gives another place
repo="$root/The Forge/projects/forge-clips"
stop() { printf '\nSTOP: %s\n\nPress any key to close. ' "$1"; read -r -n 1; exit 1; }

printf '\nThe Forge clip studio\n\n'
[ "$(uname -s)" = Darwin ] || stop 'This one is for a Mac. On Windows, open "Install on Windows.cmd".'
[ -f "$here/church/church.json" ] || stop 'The "church" folder is not beside this file. Unpack the whole zip first, then open this from the unpacked folder.'
free=$(df -g "$root" | awk 'NR==2 {print $4}')
[ "$free" -ge 40 ] || [ "$root" != "$HOME" ] || [ -e "$repo" ] || stop "Only $free GB is free. The studio needs 40 GB. Make room, then open this again."

echo '1 of 4  The programs it needs'
if ! xcode-select -p >/dev/null 2>&1; then
  xcode-select --install >/dev/null 2>&1
  echo 'A window has opened. Press Install in it. This carries on by itself when that has finished.'
  until xcode-select -p >/dev/null 2>&1; do sleep 10; done
fi
if [ "$(uname -m)" = arm64 ] && [ ! -x /opt/homebrew/bin/brew ]; then
  echo 'Homebrew comes next. It asks for this Mac'"'"'s password: type it here and press Enter. Nothing shows while you type.'
  /bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)" || stop 'Homebrew did not install. Check the internet, then open this again.'
fi

printf '\n2 of 4  The studio\n'
if [ -d "$repo/.git" ]; then
  git -C "$repo" pull --ff-only || echo 'It could not be brought up to date. The copy that is here is kept as it is.'
elif [ -e "$repo" ]; then
  stop "$repo is there already, but it did not come from GitHub. Rename that folder, then open this again."
else
  mkdir -p "$(dirname "$repo")"
  git clone --sparse https://github.com/onilude-david/forge-clips.git "$repo" || stop 'The studio did not download. Check the internet, then open this again.'
  git -C "$repo" sparse-checkout set docs scripts studio tests      # the design laptop's old messages are left out
fi
mkdir -p "$repo/church" && cp -R "$here/church/." "$repo/church/"   # the church folder: logo, colours, fonts and clip rules

printf '\n3 of 4  The parts that read and cut the video. This is the long one: several gigabytes.\n'
bash "$repo/setup.sh" --voice --words || stop 'That stopped before the end. Read the line above, put it right, then open this again: it carries on from where it was.'

printf '\n4 of 4  A shortcut on the Desktop\n'
if [ "$root" = "$HOME" ]; then
  printf '#!/bin/bash\nexec "%s/Start the studio.command"\n' "$repo" > "$HOME/Desktop/Forge clip studio.command"
  chmod +x "$HOME/Desktop/Forge clip studio.command"
fi
printf '\nDone. Open "Forge clip studio" on the Desktop.\n'
if ! command -v claude >/dev/null 2>&1 && [ ! -x "$HOME/.local/bin/claude" ]; then
  printf '\nOne thing is left for you. Claude suggests the moments and writes the post text; without it the studio finds moments by sound.\n'
  printf 'It needs a paid Claude plan. In Terminal:  curl -fsSL https://claude.ai/install.sh | bash   then type  claude  and sign in.\n'
fi
printf '\nPress any key to close. '; read -r -n 1
