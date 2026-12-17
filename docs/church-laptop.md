# The studio on the church laptop

Written 16 December 2026, for a Mac or a Windows laptop. So far it has only run on the Windows laptop it was built on, never on a
real Mac. Set it up with someone who can read an error message, a few days before a service, and cut one short clip to the end.

The studio is a program that lives on the laptop and opens in the browser. It is set up once. After that it is a double-click.

## The laptop

| | Mac | Windows |
|---|---|---|
| Computer | Apple chip, M1 or newer. An Intel Mac works too, without exact word times | Windows 11 |
| System | macOS 15 or newer | |
| Memory | 16 GB | 16 GB |
| Free space | 40 GB, better 100 GB | 40 GB |

Keep it plugged in and open while it works. A camera file of a full service is often 20 to 40 GB: leave it on its own drive, the
studio reads it from there.

## The easiest way: the installer

Download [Forge church laptop.zip](https://drive.google.com/file/d/15EqgjK7yLc0oGiTQIJq9_D2ikjja0DhY/view) from the church's Google Drive and unpack it. Double-click
**Install on Windows** or **Install on a Mac**. It brings the programs, the studio and the Forge's church folder, and puts "Forge clip studio" on the
Desktop. It is safe to open again: it carries on from where it stopped, and it brings the newest studio. If a Mac refuses to open it, open
Terminal, type `bash` and a space, drag the file in and press Enter. The installers are kept in `install/`; `python install/make_kit.py`
packs the zip again on the design laptop.

## Or let Claude do it

[SET-UP-WITH-CLAUDE.md](../SET-UP-WITH-CLAUDE.md) holds one prompt to paste into Claude on the church laptop. It needs
[Forge church laptop.zip](https://drive.google.com/file/d/15EqgjK7yLc0oGiTQIJq9_D2ikjja0DhY/view) from the church's Google Drive, under 1 MB. It starts the studio empty, without the old messages.
The rest of this page is the same work by hand, and what to do every Sunday.

## Or copy the folder

This brings the old messages too. The studio needs two folders from the design laptop, about 5 GB, in this shape. Put them on a USB
drive, then in the user's own folder on the church laptop:

```
The Forge/
├── design-systems/
└── projects/
    └── forge-clips/
```

The studio makes its `church/` folder from these the first time it opens, so there is nothing to install for the fonts.

Messages already in the studio come along and their finished clips play. Their recordings do not come along. To work on an old message
again, copy its recording, with the same file name, into that message's folder inside `messages`.

## Setting it up on a Mac, once

1. Apple chip only: open https://brew.sh, copy the line at the top of that page, paste it into **Terminal** and press Return. It asks for the
   Mac's password. On an Intel Mac skip this step: `setup.sh` fetches its own tools, because Homebrew no longer serves Intel Macs.
2. In Terminal type `bash ` with a space after it, drag the file `setup.sh` from `projects/forge-clips` into the window, type
   ` --voice --words`, and press Return. It downloads several gigabytes, so use good internet.
3. Install Claude Code and sign in, for suggested moments and post text. Without it, moments are found by sound only.
4. Put every **MUST FIX** right. **BETTER** can wait.
5. Double-click **Start the studio.command**. If the Mac refuses to open it, go to System Settings, **Privacy & Security**, and
   press **Open Anyway**. When it asks to let Terminal see Downloads or a drive, press **Allow**.

## Setting it up on Windows, once

1. Open PowerShell in `projects\forge-clips` and run this. It may ask to be run again after Python is installed.

```powershell
powershell -ExecutionPolicy Bypass -File setup.ps1 -Voice -Words
```

2. Install Claude Code and sign in, for suggested moments and post text. Without it, moments are found by sound only.
3. Put every **MUST FIX** right. **BETTER** can wait.

## Bringing in a new version

The code is kept at https://github.com/onilude-david/forge-clips, which is public. The folder copied from the design laptop already
knows that address. Close the studio, run `git pull` inside `forge-clips`, and open the studio again.

- The church laptop needs no account or key to get it. Do not sign in there with a personal GitHub account: that opens every repository it has.
- Anything sent to GitHub can be read by anyone, and that includes the words of every message in `messages/`.
- Recordings, finished videos and the Forge's `church/` folder (logo, colours, fonts, clip rules) are not in it. The church folder is in
  `kit/Forge church laptop.zip` on the design laptop.
- Work on a message on one laptop only, or the two sets of choices will clash.

## Every Sunday

1. Double-click **Start the studio.command** on a Mac, or **Start the studio.cmd** on Windows. Keep its window open.
2. Add the camera file. If there is only the YouTube stream, paste its link: while it is live press **Start recording**, then **Finish** when he is done.
   Once it has ended, write when he starts and ends so that only his part is fetched. The camera file always gives the sharper picture. Write the sermon title and who is preaching exactly as they should be read: they stand in every clip.
3. Leave it to read. Come back, choose, cut, and let the lead approve.
4. Save the approved videos. They go to **Movies** on a Mac and **Videos** on Windows, in the folder "Forge clips". Send them as **documents** in WhatsApp, or through Google Drive. Sent as a normal video, WhatsApp
   squeezes them and the picture goes soft.

## Filming, for a sharper picture

- The phone on a stand, in **normal Video, 4K, 30 frames**. Not Cinematic mode: it records less detail and blurs edges by guesswork.
- Move the phone closer instead of zooming with two fingers. Use the 1x or the phone's own telephoto button.
- Light on his face, and less of the bright wall behind him. Most of the softness in a phone picture comes from too little light.
- A sound recording from the mixer is the biggest step up for his voice and the instruments.

## When something goes wrong

| What you see | What to do |
|---|---|
| "This laptop is almost full" | Forge look, **Make space**. It never removes recordings, choices or finished clips |
| "This stopped before it finished" | **Carry on** |
| The laptop went off in the middle | Open the studio again. It carries on by itself |
| "... is damaged" | Close the studio. Open the newest zip in `backups`, copy that message's files back into `messages`, open it again |
| Anything else | Run the setup again. It leaves what is there alone, and its list at the end says what is wrong |
