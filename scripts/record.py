"""Step 0 for a stream that is still live: record it until a person presses Finish, or it ends.

    python scripts/record.py <link> <message name> [--back 30]          begin with the last 30 minutes, when the stream still has them

What is recorded stays in messages/<name>/recording/ as it comes, so a closed studio, a power cut or lost internet costs nothing that was
already in. Run it again to carry on. A file called "finish" in that folder is how the studio says stop: it catches up to the moment that file
was made, or ends at once when the file says "now". Then it becomes source.mkv.

A slow line: while YouTube still holds the older minutes, falling behind loses nothing, so the best picture is kept. Where it holds only
seconds, or when pieces were lost all the same, a smaller picture is taken.
"""
import argparse
import os
import shutil
import sys
import time
from concurrent.futures import ThreadPoolExecutor

import stream
from common import MESSAGES, Live, die, load, probe, run, save

SMALL = 1.5e9                                                    # bytes left on the disk at which it finishes by itself


def look(link):
    import yt_dlp
    with yt_dlp.YoutubeDL({"quiet": True, "no_warnings": True, "noprogress": True, "noplaylist": True, "socket_timeout": 20}) as y:
        return y.extract_info(link, download=False)


class Tape:
    """The pieces on the disk. A new part begins wherever the stream itself jumped, so sound and picture never slip apart."""

    def __init__(self, folder):
        self.folder, self.note = folder, os.path.join(folder, "tape.json")
        os.makedirs(folder, exist_ok=True)
        self.s = load(self.note) if os.path.exists(self.note) else {"next": None, "parts": [], "height": None}
        for p in self.s["parts"][-1:]:                           # a piece that was being written when the power went
            for k in ("v", "a"):
                path = self.path(p, k)
                if os.path.exists(path) and os.path.getsize(path) > p[k]:
                    with open(path, "r+b") as f:
                        f.truncate(p[k])

    def path(self, p, k):
        return os.path.join(self.folder, f"part-{p['n']:02d}.{'ts' if k == 'v' else 'aac'}")

    def seconds(self):
        return sum(p["long"] for p in self.s["parts"])

    def weight(self):
        return sum(p["v"] + p["a"] for p in self.s["parts"])

    def size(self, height):
        """A different picture size starts a part of its own."""
        if self.s["parts"] and self.s["height"] != height:
            self.s["next"] = self.s["next"] - 0.5                # the same place, and a jump all the same
        self.s["height"] = height

    def add(self, seq, film, sound, each):
        clock, p = stream.film_clock(film), self.s["parts"][-1] if self.s["parts"] else None
        heard, bare, long = stream.sound_clock(sound) if sound is not None else (None, b"", 0.0)
        jumped = p and (seq != self.s["next"] or (clock is not None and p["clock"] is not None and abs(stream.apart(clock, p["clock"]) - p["long"]) > 0.5)
                        or (heard is not None and p["heard"] is not None and abs(stream.apart(heard, p["heard"]) - p["sung"]) > 0.15))
        if not p or jumped:
            p = {"n": len(self.s["parts"]) + 1, "height": self.s["height"], "clock": clock, "heard": heard, "v": 0, "a": 0, "long": 0.0, "sung": 0.0}
            self.s["parts"].append(p)
        for k, data in (("v", film), ("a", bare)):
            if data:
                with open(self.path(p, k), "ab") as f:
                    f.write(data)
                p[k] += len(data)
        p["long"], p["sung"], self.s["next"] = round(p["long"] + each, 3), p["sung"] + long, seq + 1
        save(self.note, self.s, spare=False)

    def join(self, out):
        made = []
        for p in self.s["parts"]:
            mkv, late = os.path.join(self.folder, f"part-{p['n']:02d}.mkv"), 0.0
            if p["clock"] is not None and p["heard"] is not None:
                late = stream.apart(p["heard"], p["clock"])
            two = ["-itsoffset", f"{late:.4f}", "-i", self.path(p, "a"), "-map", "0:v:0", "-map", "1:a:0"] if p["a"] else ["-map", "0:v:0", "-map", "0:a:0"]
            run(["ffmpeg", "-v", "error", "-y", "-fflags", "+genpts", "-i", self.path(p, "v"), *two, "-c", "copy", mkv])
            made.append(mkv)
        tall = {p["height"] for p in self.s["parts"]}
        if len(tall) > 1:                                        # sizes cannot be joined as they are
            big, put = max((probe(m) for m in made), key=lambda i: i["h"]), [x for m in made for x in ("-i", m)]
            lines = "".join(f"[{n}:v]scale={big['w']}:{big['h']},setsar=1,fps=30[v{n}];" for n in range(len(made))) + "".join(f"[v{n}][{n}:a]" for n in range(len(made)))
            run(["ffmpeg", "-v", "error", "-y", *put, "-filter_complex", f"{lines}concat=n={len(made)}:v=1:a=1[v][a]", "-map", "[v]", "-map", "[a]",
                 "-c:v", "libx264", "-preset", "veryfast", "-crf", "17", "-c:a", "aac", "-b:a", "192k", out + ".part.mkv"])
            os.replace(out + ".part.mkv", out)
        elif len(made) > 1:
            names = os.path.join(self.folder, "parts.txt")
            with open(names, "w", encoding="utf-8") as f:
                f.writelines(f"file '{os.path.basename(m)}'\n" for m in made)
            run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", names, "-c", "copy", out + ".part.mkv"])
            os.replace(out + ".part.mkv", out)
        else:
            os.replace(made[0], out)


def fits(info, t, speed, weight, held):
    """The best picture this line can carry. speed and weight are bytes a second: what came in, and what the best picture needs."""
    room = speed * (1.3 if held >= 600 else 0.7)
    good = [h for h in t["sizes"] if h <= t["height"] and weight * stream.tracks(info, h)["rate"] / t["rate"] <= room]
    return max(good, default=min(t["sizes"], key=lambda h: abs(h - 360)))


def record(link, folder, back, live):
    tape, stop = Tape(os.path.join(folder, "recording")), os.path.join(folder, "recording", "finish")
    t, quiet, asked, pool, why, last = None, time.time(), 0.0, ThreadPoolExecutor(4), "", None

    def asks():
        """None while nobody pressed Finish, "now" when they cannot wait, else "soon"."""
        try:
            with open(stop, encoding="utf-8") as f:
                return "now" if f.read().strip() == "now" else "soon"
        except OSError:
            return None
    while asks() != "now" and not (last is not None and (tape.s["next"] or 0) > last):
        if shutil.disk_usage(folder).free < SMALL + tape.weight():
            why = "The laptop was almost full, so the recording ended there."
            break
        new = 0
        try:
            if t is None:
                asked = time.time()
                info = look(link)
                if info.get("live_status") != "is_live":
                    break
                t = stream.tracks(info, tape.s["height"] or 1080)
                if not t:
                    die("this stream cannot be recorded. Wait until it ends, then paste the same link.")
            (film, each, over), (sound, _, _) = pool.map(stream.pieces, [t["v"], t["a"] or t["v"]])
            both = sorted(set(film) & set(sound))
            if both and tape.s["height"] is None:                # the first look: how fast is this line?
                began, some = time.time(), both[-4:]
                got = list(pool.map(stream.get, [film[n] for n in some]))
                size = sum(map(len, got))
                tape.size(fits(info, t, size / max(0.1, time.time() - began), size / len(some) / each, len(both) * each))
                if tape.s["height"] != t["height"]:
                    t = stream.tracks(info, tape.s["height"])
                    continue
            if both and tape.s["next"] is None:
                both = both[-max(1, round(back * 60 / each)):]
            elif both and both[0] > tape.s["next"] + 1:          # pieces went before they could be had: take a smaller picture from here
                less = [h for h in t["sizes"] if 300 <= h < t["height"]]
                if less and time.time() - quiet < 60:            # not when the internet was simply away
                    tape.size(max(less))
                    t = None
            if asks() and last is None and both:
                last = both[-1]
            todo = [n for n in both if (tape.s["next"] is None or n >= tape.s["next"]) and (last is None or n <= last)] if t else []
            for i in range(0, len(todo), 4):
                some = todo[i:i + 4]
                got = list(pool.map(stream.get, [film[n] for n in some] + ([sound[n] for n in some] if t["a"] else [])))
                for x, n in enumerate(some):
                    tape.add(n, got[x], got[len(some) + x] if t["a"] else None, each)
                    new += 1
                live.say(stage="Finishing" if asks() else "Recording", secs=round(tape.seconds()), behind=round((len(todo) - i - len(some)) * each), height=tape.s["height"])
                if asks() == "now" or (asks() and last is None) or time.time() - asked > 14400:
                    break
            if over and not todo:
                break
            if asks() and not todo and last is not None:
                break
        except OSError:                                          # lost internet, or an address that ran out: ask for a new one
            t = None
        except Exception as e:                                                                     # noqa: BLE001  yt-dlp raises its own kinds
            if "not live" in str(e).lower() or "ended" in str(e).lower():
                break
            t = None
        if time.time() - asked > 14400:                          # the addresses last about six hours
            t = None
        if new:
            quiet = time.time()
        elif time.time() - quiet > 45:
            live.say(stage="Nothing is coming in. Waiting for the stream or the internet", secs=round(tape.seconds()), behind=0)
            if asks():
                break
            if time.time() - asked > 45:
                t = None                                         # has it ended? Ask YouTube again
        for _ in range(0 if new and not asks() is None else 6):
            if asks():
                break
            time.sleep(0.5)
    return tape, why


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("link")
    ap.add_argument("message")
    ap.add_argument("--back", type=float, default=0)
    o = ap.parse_args()
    folder = os.path.join(MESSAGES, o.message)
    live = Live(os.path.join(folder, "work"), job="record", stage="Opening the stream", done=0, total=0)
    tape, why = record(o.link, folder, o.back, live)
    if tape.seconds() < 10:
        die("the stream ended, or was stopped, before anything was recorded. If it has ended, paste the same link again.")
    live.say(stage="Putting the recording together", secs=round(tape.seconds()), behind=0)
    out = os.path.join(folder, "source.mkv")
    tape.join(out)
    note = os.path.join(folder, "message.json")
    save(note, {**load(note), "source": out, **({"told": why} if why else {})})
    shutil.rmtree(tape.folder, ignore_errors=True)
    live.say(stage="Recording ready", finished=True)
    print(f"{round(tape.seconds())} seconds recorded in {len(tape.s['parts'])} part(s). {why}")


if __name__ == "__main__":
    sys.exit(main())
