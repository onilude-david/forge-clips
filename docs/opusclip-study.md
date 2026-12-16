# OpusClip: how it works, and what we adopt

Studied 15 Dec 2026 from OpusClip's public API documents, help centre and the screenshots in them. Nobody signed in to the
product, so anything not documented (how its models choose, how fast it is) is unknown. We take the way of working, not
their code, look or wording.

## How it works, step by step

1. **Add.** Paste a link, upload, or open Google Drive. Pick a *Recipe* (which edits run) and a *Brand kit* (how it looks).
   Set the part of the video, clip length and "moments to include". A summary shows what will run before you press Create.
2. **Project.** The link becomes a project. It works in the background and tells you when it is done (email or webhook).
3. **Transcript.** Paragraphs with start and end times, and a time for every word. Everything else hangs on those words.
4. **Choose.** ClipBasic reads talking-head video by topic. ClipAnything also looks at picture, sound and feeling, and takes
   a typed request. An hour gives about 23 to 32 clips.
5. **Rank.** Each clip gets 0 to 99, made of **Hook, Flow, Value, Trend**, best first, with like and dislike.
6. **Edit by words.** Delete words and the video goes with them. "Add a section" brings in words from elsewhere. Pauses,
   "um"s and bad takes are marked in the text, and you keep or remove each one. Undo is always there.
7. **Reframe.** It follows the speaker by voice and movement. You can re-crop any shot by hand.
8. **Preview, then export.** A quick low-quality preview first; the full-quality file is made separately.
9. **Post.** Text is written for each account, then posted or scheduled on a calendar.

## What its API tells us about the data

| OpusClip | Ours |
|---|---|
| `clip-projects`: `videoUrl`, `curationPref`, `renderPref`, `importPreference`, `conclusionActions` | `message.json` holds the source; add `setup` (what to choose, what to run) |
| `curationPref.range`, `clipDurations`, `topicKeywords`, `customPrompt` | Add: part of the message, clip length, "look for" |
| `transcripts`: paragraphs plus words with times | `words.json`: the same, already built |
| `exportable-clips`: `title`, `text`, `description`, `hashtags`, `timeRanges`, `durationMs` | `clips.json`: has ranges; add title, reason, scores, post text, state |
| `timeRanges` is a list, so one clip can join several parts | `ranges`: the same, already built |
| `uriForPreview` and `uriForExport` | `--draft` and final: the same, already built |
| `brandTemplateId` | One Forge style, from the design system |
| `social-copy-jobs`, `post-tasks`, `publish-schedules` | To build |
| Webhook when finished | A notice on the laptop |

## Adopt, change, leave

**Adopt:** one add box with a summary; saved setups; ranked clips with a reason; delete words to cut video; pauses and fillers
marked, never removed silently; join another part; undo; draft before final; word list; search inside a message; calendar.

**Change for church**
- Their score (Hook, Flow, Value, Trend) becomes ours: **Hook, Weight, Fire, Use, Share**. Before any score, a clip must
  stand alone, be whole, open strong and be sound. One that fails is not ranked lower, it is not offered.
- Their credits become **time on this laptop**, shown before you start.
- Their one-click publish becomes **the media lead's approval**, then posting.
- Their twenty-odd clips an hour become **a short list**: only clips that pass our four gates and score 70 or more. A small
  team must be able to watch them all.

**Leave:** AI voice, dubbing, eye-contact correction, generated camera angles, generated B-roll, emojis, sound-effect hooks.

## Using their API instead

Possible, on a paid plan (Pro access is in beta). It sends every message to their servers, uses credits by the minute and
gives their look, not ours. Our engine stays the main route. Theirs is a fair benchmark: run one message through both.

## Sources

[API overview](https://help.opus.pro/api-reference/overview.md) ·
[create a project](https://help.opus.pro/api-reference/endpoints/create-project.md) ·
[get clips](https://help.opus.pro/api-reference/endpoints/get-clips.md) ·
[transcript](https://help.opus.pro/api-reference/endpoints/transcripts/get-transcript.md) ·
[social posting](https://help.opus.pro/api-reference/endpoints/social-posting/overview.md) ·
[score](https://help.opus.pro/docs/article/virality-score.md) ·
[recipes](https://help.opus.pro/docs/article/how-to-use-recipes.md) ·
[speech cleanup](https://help.opus.pro/docs/article/speech-cleanup.md) ·
[how many clips](https://help.opus.pro/docs/article/how-many-clips.md) ·
[trim and extend](https://help.opus.pro/docs/article/trim-extend-the-video.md)
