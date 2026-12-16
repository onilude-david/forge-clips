"""Step 1: turn a full message into a transcript we can cut from.

    python scripts/prep.py <recording> --name 2026-12-13-wind-of-the-spirit --title "The Wind of the Spirit II"
        [--model auto|small|medium] [--from 12:30] [--to 1:05:00]

Makes messages/<name>/ with:
    sound.json      how loud he is, line by line and across the whole message
    message.json    where the recording is, the title, the end card
    words.json      every word with its number, start, end and how sure the transcriber was
    moments.md      the transcript by sentence, with word numbers, voice level and room response: read this to choose
    clips.json      an empty cut list to fill in (see cut.py)

Runs on this computer; nothing is uploaded. `medium` hears accents and Yoruba names better and takes about three times
as long, so it is used for recordings up to 20 minutes and `small` for longer ones.
"""
import argparse
import os
import re
import subprocess
import sys
import wave

import numpy as np

from common import MESSAGES, Live, die, load, out_fps, probe, run, save

PROMPT = ("The Forge International, Revivalist Oluwanifemi Dahunsi, Badagry, Aradagun, Holy Ghost, Holy Spirit, "
          "consecration, Kairos, revival, apostolic, anointing, Ephesians, Corinthians, Jeremiah, Hallelujah, Amen.")
WHISPERX = os.path.join(os.path.expanduser("~"), ".cache", "video-editor", "whisperx-venv", "Scripts", "python.exe")


def seconds(text):
    return sum(float(p) * 60 ** i for i, p in enumerate(reversed(text.split(":")))) if text else None


def clock(t):
    return f"{int(t // 3600)}:{int(t % 3600 // 60):02d}:{int(t % 60):02d}" if t >= 3600 else f"{int(t // 60)}:{int(t % 60):02d}"


def transcribe(wav, model, live, length, names=""):
    """Every word he says. No speech filter: the usual one takes shouting for noise and drops his strongest lines."""
    from faster_whisper import WhisperModel
    ear, y = WhisperModel(model, device="cpu", compute_type="int8"), samples(wav)

    def hear(a, b, show=False):
        got = []
        segs, _ = ear.transcribe(y[int(a * 16000):int(b * 16000)], language="en", word_timestamps=True, vad_filter=False, beam_size=5,
                                 initial_prompt=PROMPT + names, condition_on_previous_text=False)
        for s in segs:
            got += [{"w": w.word.strip(), "s": round(w.start + a, 3), "e": round(w.end + a, 3), "p": round(w.probability, 2)} for w in s.words or [] if w.word.strip()]
            if show:
                print(f"\r  heard up to {clock(s.end)}", end="", flush=True)
                live.say(done=round(min(s.end, length), 1), total=round(length, 1), caption=s.text.strip())
        return got
    words = hear(0, length, True)
    print()
    # Second listen: places with a loud voice and no words. Also words stretched over seconds, which hide a missed line.
    if words:
        level = voice_level(wav)
        mid = np.median(np.concatenate([level[int(w["s"] * 10):int(w["e"] * 10) + 1] for w in words]))
        edges = [0.0] + [t for w in words for t in (w["s"], min(w["e"], w["s"] + 1.2))] + [length]
        holes = [(a, b) for a, b in zip(edges[::2], edges[1::2]) if b - a > 1.5 and (level[int(a * 10):int(b * 10)] > mid - 6).mean() > 0.4]
        for n, (a, b) in enumerate(holes):
            live.say(stage="Listening again where he was not clear", done=n, total=len(holes), caption="")
            new = [w for w in hear(max(0, a - 1.5), min(length, b + 1.5)) if a - 0.05 <= (w["s"] + w["e"]) / 2 <= b + 0.05 and len(w["w"]) < 22]
            if len(new) > 2 and np.mean([w["p"] for w in new]) > 0.55:       # less than that is the crowd, or a guess
                print(f"  found at {clock(a)}: {' '.join(w['w'] for w in new)}")
                for w in words:                                  # a stretched word gives the time back
                    if w["s"] < a < w["e"]:
                        w["e"] = round(a, 3)
                words = sorted(words + new, key=lambda w: w["s"])
    return words


def samples(wav):
    with wave.open(wav) as f:
        return np.frombuffer(f.readframes(f.getnframes()), np.int16).astype(np.float32) / 32768


def voice_level(wav):
    y = samples(wav)
    hop = 1600                                                   # 0.1 s at 16 kHz
    n = len(y) // hop
    return 20 * np.log10(np.sqrt((y[:n * hop].reshape(n, hop) ** 2).mean(1)) + 1e-6)


def sentences(words):
    out, cur = [], []
    for i, w in enumerate(words):
        cur.append(i)
        gap = words[i + 1]["s"] - w["e"] if i + 1 < len(words) else 9
        if re.search(r"[.?!]$", w["w"]) or gap > 1.2 or len(cur) >= 40:
            out.append((cur[0], cur[-1]))
            cur = []
    if cur:
        out.append((cur[0], cur[-1]))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("recording")
    ap.add_argument("--name", required=True)
    ap.add_argument("--title", required=True)
    ap.add_argument("--model", default="auto", help="small, medium, or auto: medium for up to 20 minutes, small for longer")
    ap.add_argument("--words", default="", help="more names and words to expect, with commas")
    ap.add_argument("--from", dest="a")
    ap.add_argument("--to", dest="b")
    o = ap.parse_args()
    src = os.path.abspath(o.recording)
    if not os.path.exists(src):
        die(f"no file at {src}")
    folder = os.path.join(MESSAGES, o.name)
    work = os.path.join(folder, "work")
    os.makedirs(work, exist_ok=True)
    info = probe(src)
    if info["a"] is None:
        die("the recording has no sound track")
    a, b = seconds(o.a) or 0.0, seconds(o.b) or info["dur"]
    print(f"{info['w']}x{info['h']} at {info['fps']:.2f} fps, {clock(info['dur'])} long; reading {clock(a)} to {clock(b)}")

    wav = os.path.join(work, "speech.wav")
    live = Live(work, job="prep", stage="Taking the sound out", done=0, total=round(b - a, 1))
    run(["ffmpeg", "-v", "error", "-y", "-ss", str(a), "-i", src, "-t", str(b - a), "-map", f"0:{info['a']}", "-ac", "1", "-ar", "16000",
         "-c:a", "pcm_s16le", wav])
    heard = os.path.join(work, "heard.wav")                      # the same sound at one level, so quiet lines and shouts are both clear
    run(["ffmpeg", "-v", "error", "-y", "-i", wav, "-af", "highpass=f=90,dynaudnorm=f=250:g=9", "-ar", "16000", "-c:a", "pcm_s16le", heard])
    if o.model == "auto":
        o.model = "medium" if b - a <= 1200 else "small"
    live.say(stage="Listening to the message")
    words = transcribe(heard, o.model, live, b - a, " " + o.words if o.words else "")
    if not words:
        die("no speech was heard")
    live.say(stage="Tightening the word times", done=0, total=0, caption="")
    raw = os.path.join(work, "words.raw.json")
    save(raw, words, spare=False)
    if os.path.exists(WHISPERX):                                 # tighter word times, so captions land on the word
        r = subprocess.run([WHISPERX, os.path.join(os.path.dirname(os.path.abspath(__file__)), "align.py"), heard, raw],
                           env=dict(os.environ, PYTHONUTF8="1", HF_HUB_DISABLE_SYMLINKS="1"))
        if r.returncode:
            print("  (word alignment failed; using the transcriber's own times)", file=sys.stderr)
        words = load(raw)

    level = voice_level(wav)
    speech = np.concatenate([level[int(w["s"] * 10):int(w["e"] * 10) + 1] for w in words])
    mid, spread, floor = np.median(speech), max(1.5, speech.std()), np.percentile(level, 5)
    lines = [f"# {o.title}: the transcript", "",
             "Choose with `design-systems/the-forge/playbooks/sermon-clips.md` section 3. **Voice** is how far above his usual level",
             "he is (+2 is a shout, -1 is quiet). **Room** is how loud the gap after the line is: 60 or more usually means the",
             "people answered. A word in [brackets?] was not heard clearly: listen before it goes on screen.", "",
             "| Words | Time | Voice | Room | Said |", "|---|---|---|---|---|"]
    rows = []
    for i, j in sentences(words):
        z = (level[int(words[i]["s"] * 10):int(words[j]["e"] * 10) + 1].mean() - mid) / spread
        end = words[j]["e"]
        nxt = words[j + 1]["s"] if j + 1 < len(words) else end + 1
        gap = level[int(end * 10) + 2:int(min(nxt, end + 3) * 10) - 1]
        room = f"{np.clip((gap.mean() - floor) / max(6, mid - floor), 0, 1) * 100:.0f}" if len(gap) >= 4 else ""
        said = " ".join(f"[{w['w']}?]" if w["p"] < 0.5 else w["w"] for w in words[i:j + 1]).replace("|", "/")
        rows.append([i, j, round(float(z), 1), int(room) if room else None])
        lines.append(f"| {i}-{j} | {clock(words[i]['s'] + a)} | {z:+.1f} | {room} | {said} |")
    for w in words:
        w["s"], w["e"] = round(w["s"] + a, 3), round(w["e"] + a, 3)
    save(os.path.join(folder, "words.json"), words)
    with open(os.path.join(folder, "moments.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    top = np.percentile(level, 99)                               # the shape of the whole message, for the studio's strip
    bars = [float(np.clip((np.percentile(c, 80) - floor) / max(6, top - floor), 0, 1)) for c in np.array_split(level, min(170, len(level)))]
    save(os.path.join(folder, "sound.json"), {"lines": rows, "bars": [round(v, 2) for v in bars], "hot": round(float(np.percentile(bars, 88)), 2)})
    note = os.path.join(folder, "message.json")
    save(note, {"end_card": None, **(load(note) if os.path.exists(note) else {}), "source": src, "title": o.title, "from": round(a, 2),
                "to": round(b, 2), "length": round(info["dur"], 2), "fps": out_fps(info), "size": [info["w"], info["h"]]})
    cuts = os.path.join(folder, "clips.json")
    if not os.path.exists(cuts):
        save(cuts, {})
    low = sum(w["p"] < 0.5 for w in words)
    live.say(stage="Ready to choose the moments", finished=True)
    print(f"{len(words)} words, {low} unclear. Read {os.path.join(folder, 'moments.md')}")


if __name__ == "__main__":
    main()
