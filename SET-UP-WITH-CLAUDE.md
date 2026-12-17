# Set up the church laptop with Claude

Claude can set the laptop up for you. You do three small things, then paste one prompt.

There is also an installer that needs no prompt: unpack the zip below and double-click **Install on Windows** or **Install on a Mac**.
Use this page when the installer stops and you want Claude to put it right.

## Before you paste

1. **Check the laptop.** A Mac on macOS 15 or newer, or a Windows 11 laptop. An Apple chip (M1 or newer) is best; an Intel Mac works too, without exact word times. 16 GB of memory and at
   least 40 GB free. Plug it in and use good internet: it downloads several gigabytes.
2. **Download [Forge church laptop.zip](https://drive.google.com/file/d/11SPuoqTFQtKQnU9po_BvJ7QE0tukGK9e/view) from Google Drive.**
   Sign in to Drive with the church's account first; the link opens only for people the church's "The Forge" folder is shared with. Leave
   the zip in the Downloads folder and do not unpack it. It is under 1 MB and holds the installers and the Forge's church folder: its logo, colours, fonts and clip rules.
3. **Install Claude Code and sign in.** It needs a paid Claude plan; the free one does not include it.

   On a Mac, in **Terminal**:

   ```bash
   curl -fsSL https://claude.ai/install.sh | bash
   ```

   On Windows, in **PowerShell**:

   ```powershell
   irm https://claude.ai/install.ps1 | iex
   ```

   Close that window, open a new one, type `claude` and press Enter. Sign in when the browser opens. If it says `claude` is not found, do
   what the installer wrote under "Setup notes".

## The prompt

Copy everything in this box and paste it into Claude.

```text
Set up the Forge clip studio on this laptop. It is a program my church's media team will use to cut short clips from sermons. I am not a
programmer: use short, plain words, tell me what you are doing, and ask me one thing at a time.

Rules
- Never ask me to type a password into this chat. When a password is needed, tell me which window to type it in.
- Do not sign in to GitHub and do not push anything. The code is public, so no account or key is needed.
- Do not delete or change my own files. Install only what these steps and the setup file name.
- Do not edit the studio's code. If a step fails twice, stop and show me the exact error.
- After installing a program, this window may not see it yet. Refresh the PATH, or tell me to close this window, open a new one and run
  "claude --continue".

Steps
1. Check the laptop. Mac: macOS 15 or newer, and tell me whether its chip is Apple or Intel (uname -m: arm64 is Apple). Windows: Windows 11. Both: 16 GB of memory and 40 GB free. If something is
   short, tell me before you go on.
2. Make sure git works.
   Mac with an Apple chip: install Homebrew first. I must do that myself in a Terminal window, because it asks for the Mac's password:
   give me the line from https://brew.sh and wait until I say it is finished. It brings git with it.
   Mac with an Intel chip: do NOT install Homebrew, it no longer serves Intel Macs. If "git --version" fails, run xcode-select --install
   and wait while I press Install in the window that opens. The setup file brings everything else itself.
   Windows: winget install --id Git.Git -e
3. In my own user folder make "The Forge/projects". Not inside OneDrive, iCloud, Desktop or Documents. If "The Forge/projects/forge-clips"
   is already there, do not download it again: tell me what you found. Otherwise, inside "projects", run these two lines. They leave out
   the design laptop's old messages, whose videos are not on GitHub:
       git clone --sparse https://github.com/onilude-david/forge-clips.git
       git -C forge-clips sparse-checkout set docs scripts studio tests
4. Find "Forge church laptop.zip" in my Downloads folder, unpack it, and copy its "church" folder into forge-clips. Afterwards both of
   these must exist:
       The Forge/projects/forge-clips/church/church.json
       The Forge/projects/forge-clips/church/fonts/Montserrat-Black.ttf
   If the zip is not there, stop and ask me to download it in my browser, signed in with the church's Google account, from
   https://drive.google.com/file/d/11SPuoqTFQtKQnU9po_BvJ7QE0tukGK9e/view
   If a Mac has already unpacked it, use the unpacked "church" folder in Downloads instead.
5. Read docs/church-laptop.md in forge-clips. Then run the setup file from the forge-clips folder. It takes a while and is safe to run
   again.
       Mac:      bash setup.sh --voice --words
       Windows:  powershell -ExecutionPolicy Bypass -File setup.ps1 -Voice -Words
   On Windows, first check that "python --version" prints a version. If it opens the Microsoft Store or prints nothing, run
   winget install --id Python.Python.3.14 -e
   On an Intel Mac it says that exact word times are left out. That is expected, and "Exact word times" then stays under BETTER.
   The setup file stops after installing Python or ffmpeg and asks to be run again. Do that until it reaches the list "This laptop".
6. Put right every line marked MUST FIX, and every line marked BETTER if you can. "The listener" is fine to leave: it downloads about
   2 GB by itself the first time a message is read.
7. Check that the studio can reach Claude. Run: claude -p --model opus "Reply with the word ready"
   If that model is not in my plan, tell me. The studio still works, but it will find moments by sound only.
8. Run the tests from the forge-clips folder: python -m unittest discover tests
   On a Mac use ~/.cache/video-editor/studio-venv/bin/python instead of python.
9. Show me how to open the studio by double-clicking: "Start the studio.command" on a Mac, "Start the studio.cmd" on Windows. If a Mac
   refuses, take me to System Settings, Privacy & Security, Open Anyway. Offer to put a shortcut on the Desktop.
10. Help me try it for real: ask me for a short recording of someone speaking, one to three minutes, and guide me through adding it,
    choosing one moment, cutting it and playing it. The laptop is ready only when that clip plays.

At the end tell me: what is working, what is not, and how to bring in a new version later (close the studio, run "git pull" in
forge-clips, open it again).
```

## What gets installed

| What | For | From |
|---|---|---|
| Claude Code | suggests the moments and writes the post text | https://claude.ai |
| The studio | everything the team sees | https://github.com/onilude-david/forge-clips |
| Python, git | run the studio and bring new versions | python.org, git-scm.com |
| ffmpeg | cuts and joins the video | https://github.com/FFmpeg/FFmpeg |
| faster-whisper | writes down his words, on the laptop | https://github.com/SYSTRAN/faster-whisper |
| WhisperX | puts captions exactly on the word | https://github.com/m-bain/whisperX |
| Demucs | brings his voice in front of the instruments | https://github.com/facebookresearch/demucs |
| yt-dlp | opens YouTube and Drive links | https://github.com/yt-dlp/yt-dlp |

The setup file installs all of these except Claude Code, git and the studio itself, which come first.

**No Claude skills are needed.** The studio calls Claude with tools and skills switched off, and gives it the Forge clip rules each time.
Skills only help someone who wants to change the studio itself, and that is better done on the design laptop.
