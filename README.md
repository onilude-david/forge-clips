# Forge clips

Turns a full message by Revivalist Oluwanifemi Dahunsi into short vertical clips for Reels, Shorts and TikTok, from one
camera. The video stays on this computer: no subscription, no watermark, nothing uploaded. Only his words, as text, go to
Claude when it suggests moments or writes post text.

Design system: `design-systems/the-forge/`. The standard, with the CCI study and how to choose a moment, is
[playbooks/sermon-clips.md](../../design-systems/the-forge/playbooks/sermon-clips.md). Read it first.

## The studio

Double-click **Start the studio.cmd** (on a Mac, **Start the studio.command**). It opens http://localhost:4388 in the browser. Keep its window open while working.

1. **Home:** paste a YouTube or Google Drive link, or add the camera file. Choose the part, the title and who picks the moments.
2. **Clips:** read each suggested moment and why. Cut it, edit it first, or leave it. Or open the whole message and choose by hand.
3. **Edit:** click words to remove, fix, turn gold or keep whole. Shots, captions, scripture, crowd shots, end card, post text.
4. **Approve:** the media lead approves or sends it back with a note. Any later change goes back to the lead.
5. **Calendar:** give it a day. On the day, save the video, copy the text and post it. The studio does not post by itself.

### Clips from a stream

- **It has ended.** Paste its YouTube link and, under "Only a part, or one subject", fill in "He starts at" and "He ends at". Only that part is fetched, with a few seconds around it.
- **It is live now.** Paste the link, choose "Now" or how many minutes ago to begin, and press **Start recording**. Press **Finish** when he is done:
  it catches up to that moment, then reads the recording. **End it now** skips the catching up. **Stop** keeps what is recorded, and **Carry on** goes on from there
  for as long as YouTube still has the minutes between.
- YouTube keeps between 15 minutes and an hour to go back to, if the church's stream lets viewers rewind. If not, only "Now" is offered: start early.
- On slow internet it records a smaller picture so that nothing is lost, and says so. The same link gives the sharp picture once the stream has ended and YouTube has saved it.
- Other messages can be cut while it records, but leave the laptop to it if it is slow.
- Where the stream changes camera, our shots change with it. Over the congregation the picture holds still.

The sermon title and his name stand low in every clip of a message. Change them in Edit, Captions; clips already cut then need a new cut.

Saved videos go to `Videos/Forge clips`. Suggestions need Claude Code installed and signed in on the laptop; without it, or without
internet, the studio marks the moments where his voice rises and the team chooses.

Setting up another laptop, and what to do when something goes wrong: [docs/church-laptop.md](docs/church-laptop.md).

### What keeps the work safe

- Every save is whole or not at all, and the version before it is kept beside it (`.bak`). A damaged file is never written over.
- Once a day the words, choices and approvals go into `backups/` as a small zip. Thirty days are kept. Recordings and videos are not in it.
- Before each job the studio checks there is room. **Forge look, This laptop** clears working copies and says what is missing.
- The laptop stays awake while it works. Closing the window stops the work; opening it again carries on.

```powershell
python -m unittest discover tests
```

Run that after any change to the scripts. It uses a folder of its own. `python scripts/doctor.py` checks the laptop.

## Making clips without the studio

Run from this folder.

**1. Read the message in.** Use the camera's original file, not the YouTube or WhatsApp copy.

```powershell
python scripts/prep.py "D:\path\to\message.mp4" --name 2026-12-13-wind-of-the-spirit --title "The Wind of the Spirit II"
```

Recordings up to 20 minutes are read with the better, slower listener; add `--model medium` to use it for longer ones. Use `--from 12:30 --to 1:05:00` to read only part.

**2. Choose the moments.** Claude reads `messages/<name>/moments.md`, scores each candidate with the playbook's gates and
points, and fills in `clips.json`. The fields are explained at the top of `scripts/cut.py`.

**3. Cut.** `--draft` gives a quick half-size copy for judging the cut. Leave it off for the final.

```powershell
python scripts/cut.py 2026-12-13-wind-of-the-spirit --draft
```

Each clip arrives in `messages/<name>/out/` as a video, a cover picture, a subtitle file and a contact sheet. Every cut is
measured straight away: **FIX** must be put right, **LOOK** needs a person to decide.

**4. Judge it.** Play it with sound on a phone, next to a CCI clip. Passing the measurements is not the same as being good.

## Files

| Path | What |
|---|---|
| `scripts/prep.py` | recording to words, exact word times, voice level and room response |
| `scripts/align.py` | tightens the word times (WhisperX, in its own environment at `~/.cache/video-editor/whisperx-venv`) |
| `scripts/cut.py` | the edit: pauses, shot sizes, following him, colour, captions, sound, cover |
| `scripts/check.py` | measures a finished clip and makes the contact sheet |
| `scripts/fetch.py` | downloads a pasted link with yt-dlp, or only the part that is wanted |
| `scripts/record.py` | records from a stream that is live, through lost internet and a closed laptop |
| `scripts/stream.py` | what YouTube offers of a live stream, and the clocks inside its pieces |
| `scripts/suggest.py` | suggests moments, flags misheard words, writes post text |
| `scripts/voice.py` | his voice apart from the instruments (Demucs, in its own environment) |
| `scripts/doctor.py` | is this laptop ready, and what to do about each gap |
| `SET-UP-WITH-CLAUDE.md` | one prompt that sets up the church laptop |
| `church-starter/` | what a new church begins from: placeholder logo, plain colours, open fonts ([the church folder](docs/church-folder.md)) |
| `install/` | the double-click installers for Windows and Mac, and what packs them into the zip |
| `kit/` | the small zip that prompt needs: fonts, logos, clip rules. Not in the repo |
| `setup.ps1`, `setup.sh`, `requirements.txt` | sets up another laptop: Windows, Mac |
| `fonts/` | the Forge fonts, carried with the folder; not in the repo |
| `tests/` | what the studio promises, tested |
| `studio/keep.py` | daily copies, room on the disk, staying awake |
| `studio/desk.py` | everything the studio does: messages, clips, the queue, approval, calendar |
| `studio/server.py` | serves the studio to this computer only |
| `studio/app/` | the six screens |
| `studio/kept/` | the word list and the end card picture |
| `docs/` | studies of OpusClip, Vizard, Castmagic, Munch and Dumme, and what we adopt |
| `scripts/models/` | YuNet face detector (OpenCV Zoo, MIT licence) |
| `messages/<name>/` | one folder per message. `work/` can be deleted at any time |

Needs: ffmpeg, yt-dlp, and Python with `faster-whisper`, `opencv-python-headless`, `numpy` and `pillow`. Fonts: Champion HTF
Welterweight, Tusker Grotesk 5800 Super, Montserrat Black and SemiBold, from `fonts/`, or else the fonts installed on the computer.

## Limits

- It follows one person. A conversation between two people needs shots chosen by hand (`"shots"` in `clips.json`).
- Reaction shots need real footage of the congregation (`"crowd"` in `clips.json`).
- Words and banners that are part of a stream's own picture stay in it, and a wide scripture banner lands behind the sermon title. The camera file has none.
- In a stream he is known by his clothes. A close shot of somebody else, alone on the screen, is followed like him.
- Only part of a Google Drive file cannot be fetched: those come whole. Live recording is for YouTube only.
- A recording ends by itself when the laptop has less than about 1.5 GB left.

## Is everything working?

`python tests/api_check.py <a short recording> [a live stream's link]` calls every request the page can make, on a studio of its own, through to a finished clip.
It needs the internet. Without the internet a camera file can still be read, cut and saved; only links, Claude's suggestions and post text need it.
