# Forge clips

Turns a full message by Revivalist Oluwanifemi Dahunsi into short vertical clips for Reels, Shorts and TikTok, from one
camera. The video stays on this computer: no subscription, no watermark, nothing uploaded. Only his words, as text, go to
Claude when it suggests moments or writes post text.

Design system: `design-systems/the-forge/`. The standard, with the CCI study and how to choose a moment, is
[playbooks/sermon-clips.md](../../design-systems/the-forge/playbooks/sermon-clips.md). Read it first.

## The studio

Double-click **Start the studio.cmd**. It opens http://localhost:4388 in the browser. Keep its window open while working.

1. **Home:** paste a YouTube or Google Drive link, or add the camera file. Choose the part, the title and who picks the moments.
2. **Clips:** read each suggested moment and why. Cut it, edit it first, or leave it. Or open the whole message and choose by hand.
3. **Edit:** click words to remove, fix, turn gold or keep whole. Shots, captions, scripture, crowd shots, end card, post text.
4. **Approve:** the media lead approves or sends it back with a note. Any later change goes back to the lead.
5. **Calendar:** give it a day. On the day, save the video, copy the text and post it. The studio does not post by itself.

Saved videos go to `Videos/Forge clips`. Suggestions need Claude Code installed and signed in on the laptop; without it, or without
internet, the studio marks the moments where his voice rises and the team chooses.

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
| `scripts/fetch.py` | downloads a pasted link with yt-dlp |
| `scripts/suggest.py` | suggests moments, flags misheard words, writes post text |
| `studio/desk.py` | everything the studio does: messages, clips, the queue, approval, calendar |
| `studio/server.py` | serves the studio to this computer only |
| `studio/app/` | the five screens |
| `studio/kept/` | the word list and the end card picture |
| `docs/` | studies of OpusClip, Vizard, Castmagic, Munch and Dumme, and what we adopt |
| `scripts/models/` | YuNet face detector (OpenCV Zoo, MIT licence) |
| `messages/<name>/` | one folder per message. `work/` can be deleted at any time |

Needs: ffmpeg, yt-dlp, and Python with `faster-whisper`, `opencv-python-headless`, `numpy` and `pillow`. Fonts: Tusker Grotesk 5800
Super and Montserrat Black, from the Windows user font folder.

## Limits

- It follows one person. A conversation between two people needs shots chosen by hand (`"shots"` in `clips.json`).
- Reaction shots need real footage of the congregation (`"crowd"` in `clips.json`).
- A recording that already has cuts or graphics in it, such as a livestream, will follow whoever is on screen.
