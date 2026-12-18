"""What the studio knows and does: the messages, their clips, the work queue and the preview. server.py puts it on the page.

Nothing about a clip's progress is stored as a word like "approved". It is worked out each time from what was cut and what
was approved, so a clip that changes after approval goes back to the lead by itself.
"""
import atexit
import glob
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from urllib.parse import urlparse

HERE = os.path.dirname(os.path.abspath(__file__))
PROJECT = os.path.dirname(HERE)
SCRIPTS = os.path.join(PROJECT, "scripts")
SETTINGS = os.environ.get("FORGE_CLIPS_KEPT") or os.path.join(HERE, "kept")                # the word list and this week's flyer
sys.path.insert(0, SCRIPTS)
import cv2  # noqa: E402
import numpy as np  # noqa: E402

import church  # noqa: E402
import cut as engine  # noqa: E402
import doctor  # noqa: E402
import keep as guard  # noqa: E402
import stream  # noqa: E402
from common import CHURCH, MAC, MESSAGES, YUNET, Damaged, Faces, here, light, load, probe, run, save  # noqa: E402
from prep import sentences  # noqa: E402
from suggest import new_clip, slug, two_lines  # noqa: E402

LEFT = os.path.join(MESSAGES, ".queue.json")                      # the queue as it stands, so a restart loses nothing
BACKUPS = os.environ.get("FORGE_CLIPS_BACKUPS") or os.path.join(PROJECT, "backups")
SIZES, PLACES = ("tight", "medium", "wide"), ("Instagram", "TikTok", "YouTube")
VIDEO = (".mp4", ".mov", ".mkv", ".m4v", ".avi", ".mts", ".m2ts", ".webm")
LINKS = ("youtube.com", "youtu.be", "drive.google.com")
lock, wake = threading.RLock(), threading.Event()
queue, warm, failed, picked, opened = [], [], {}, set(), {}                # jobs; clips to prepare a preview for; errors; files a person chose; links looked up


class No(Exception):
    """Something the person has to know. The text goes on the screen."""


def read(path, default=None):
    """One of the team's files. Missing is fine. Damaged stops the request: carrying on with an empty one would wipe their choices."""
    try:
        return load(path)
    except FileNotFoundError:
        return default
    except Damaged as e:
        raise No(str(e)) from None


def glance(path, default=None):
    """A file the machine writes for itself, such as progress. If it cannot be read, it does not matter."""
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


write = save


def at(name, *rest):
    return os.path.join(MESSAGES, name, *rest)


def names():
    return sorted((d for d in os.listdir(MESSAGES) if os.path.exists(at(d, "message.json"))), reverse=True) if os.path.isdir(MESSAGES) else []


def note(name, **change):
    with lock:
        d = {**read(at(name, "message.json"), {}), **change}
        if change:
            write(at(name, "message.json"), d)
        return {**d, "source": here(d["source"], at(name))} if d.get("source") else d


def settings(**change):
    with lock:
        path = os.path.join(SETTINGS, "settings.json")
        d = {"words": list(CHURCH.words), "flyer": None, **read(path, {}), **change}
        if change:
            write(path, d)
        return d


# ---------- clips ----------
CONTENT = ("ranges", "emphasis", "corrections", "keep_pauses", "shots", "captions", "headline", "scripture", "card", "crowd", "cover")


def low_line(info):
    """What stands low in every clip of a message: the sermon title, and his name under it."""
    return [info.get("sermon", info.get("title", "")), info.get("speaker") or ""]


def mark(clip, *more):
    got = [clip.get(k) for k in CONTENT + more]
    if clip.get("caption_style") not in (None, "nifemi"):         # another caption style needs a new cut; clips already cut stay as they are
        got.append(clip["caption_style"])
    return hashlib.sha1(json.dumps(got, sort_keys=True).encode()).hexdigest()[:12]


def settle(c, words):
    """What the person chose (parts, removed words, gold words) -> the cut list the engine reads."""
    last = len(words) - 1
    parts = []
    for a, b in sorted([max(0, a), min(last, b)] for a, b in (c.get("parts") or c["ranges"])):
        if parts and a <= parts[-1][1] + 1:                      # always in the order he said it, and never twice
            parts[-1][1] = max(parts[-1][1], b)
        elif a <= b:
            parts.append([a, b])
    inside = {i for a, b in parts for i in range(a, b + 1)}
    drop = sorted(set(c.get("drop", [])) & inside - set(c.get("whole", [])))
    ranges = []
    for a, b in parts:
        for i in range(a, b + 1):
            if i in drop:
                continue
            if ranges and ranges[-1][1] == i - 1 and i != a:
                ranges[-1][1] = i
            else:
                ranges.append([i, i])
    if not ranges:
        raise No("That would remove every word. Keep at least one.")
    kept = [i for a, b in ranges for i in range(a, b + 1)]
    has = set(kept)

    def near(i):
        return i if i in has else next((k for k in kept if k > i), kept[-1])
    gold = sorted(set(c.get("gold", c.get("emphasis", []))) & inside)
    shots = {}
    for i, size in c.get("shots") or []:
        shots[near(i)] = size
    c.update(parts=parts, drop=drop, ranges=ranges, gold=gold, emphasis=[i for i in gold if i in has],
             keep_pauses=sorted(set(c.get("keep_pauses", [])) & inside), shots=[[i, shots[i]] for i in sorted(shots)],
             scripture=[[near(i), t] for i, t in c.get("scripture", [])][:1], crowd=[{**x, "at": near(x["at"])} for x in c.get("crowd", [])])
    if c.get("cover"):
        c["cover"]["at"] = near(c["cover"]["at"])
    return c


def whole(v, most):
    if not isinstance(v, list) or any(type(i) is not int or not 0 <= i <= most for i in v):
        raise No("That change was not complete. Try again.")
    return v


def edit(name, key, change):
    """Apply one change from the page to one clip. Only known fields, each checked."""
    words = read(at(name, "words.json"), [])
    last = len(words) - 1
    text = lambda v, n: re.sub(r"[\r\n]+", " ", str(v)).strip()[:n]                              # noqa: E731
    with lock:
        clips = read(at(name, "clips.json"), {})
        c = json.loads(json.dumps(clips[key]))
        for k, v in change.items():
            if k == "parts":
                c[k] = [whole(p, last) for p in v if len(p) == 2]
            elif k in ("drop", "gold", "keep_pauses", "whole", "checked"):
                c[k] = whole(v, last)
            elif k == "corrections":
                c[k] = {str(whole([int(i)], last)[0]): text(t, 40) for i, t in v.items()}
            elif k == "shots":
                c[k] = [[whole([i], last)[0], z] for i, z in v if z in SIZES]
            elif k in ("captions", "card"):
                c[k] = bool(v)
            elif k == "caption_style":
                c[k] = v if v in engine.STYLES else engine.STYLE
            elif k == "headline":
                c[k] = text(v, 40)
                c["cover"] = {"at": (c.get("cover") or {}).get("at", c["ranges"][0][0]), "title": two_lines(c[k] or " ".join(c.get("title", key).split()[:5]))}
            elif k == "title":
                c[k] = text(v, 120) or c.get("title", key)
            elif k == "scripture":
                c[k] = [[whole([v[0][0]], last)[0], text(v[0][1], 40)]] if v and text(v[0][1], 40) else []
            elif k == "cover":
                c[k] = {"title": (c.get("cover") or {}).get("title") or two_lines(" ".join(c.get("title", key).split()[:5])), "at": whole([int(v)], last)[0]}
            elif k == "post":
                c[k] = {p: str(v.get(p, ""))[:5000] for p in PLACES}
            elif k == "crowd":
                have = {x["file"]: x for x in note(name).get("crowd", [])}
                c[k] = [{"file": x["file"], "in": min(1.0, max(0.0, have[x["file"]]["seconds"] - 2)), "at": whole([x["at"]], last)[0], "seconds": min(2.0, have[x["file"]]["seconds"])}
                        for x in v if x["file"] in have][:6]
        clips[key] = settle(c, words)
        write(at(name, "clips.json"), clips)
    return view(name, key)


def change(name, key, **what):
    with lock:
        clips = read(at(name, "clips.json"), {})
        clips[key].update(what)
        write(at(name, "clips.json"), clips)
        return clips[key]


def job_of(name, key=None):
    return next((j for j in queue if j["message"] == name and j["clip"] == key), None)


def state(name, key, c):
    """(where the clip is, a job if one is running or waiting)"""
    j, done = job_of(name, key), c.get("cut")
    fresh = bool(done) and done["hash"] == mark(c) and done.get("line") in (None, low_line(note(name)))
    approved = fresh and c.get("approved") == mark(c, "post")
    if j and not approved:
        return "cutting", j, fresh
    if not done:
        return "new", j, fresh
    if not fresh:
        return "changed", j, fresh
    if c.get("back"):
        return "back", j, fresh
    if approved:
        return ("posted" if c.get("posted") else "scheduled" if c.get("day") else "approved"), j, fresh
    return "review", j, fresh


def unsure(c, words):
    sure = set(c.get("checked", [])) | {int(k) for k in c.get("corrections", {})}
    return [i for a, b in c["ranges"] for i in range(a, b + 1) if (words[i]["p"] < 0.5 or str(i) in c.get("doubts", {})) and i not in sure]


def brief(name, key, c, words):
    st, j, fresh = state(name, key, c)
    rep = glance(at(name, "out", key + ".report.json")) if c.get("cut") else None
    film = here(rep["file"], at(name, "out")) if rep else ""
    video = rep and os.path.exists(film) and fresh
    stamp = int((c.get("cut") or {}).get("at", 0))
    cover = fresh and os.path.exists(at(name, "out", key + "-cover.jpg"))
    return {"id": key, "message": name, "title": c.get("title") or key, "state": st, "job": progress(j) if j else None, "error": failed.get((name, key)),
            "pic": f"/media/{name}/out/{key}-cover.jpg?{stamp}" if cover else f"/media/{name}/thumb/{key}.jpg?{(c.get('cover') or {}).get('at', c['ranges'][0][0])}",
            "video": f"/media/{name}/out/{os.path.basename(film)}?{stamp}" if video else None, "final": bool(video and not rep["draft"]),
            "day": c.get("day"), "hour": c.get("hour"), "score": c.get("score"), "head": " ".join((c.get("cover") or {}).get("title", [])) or c.get("title", key),
            "at": words[c["ranges"][0][0]]["s"], "fix": [f for f in rep.get("fix", []) if not f.startswith("listen to these")] if video else [],
            "look": rep.get("look", []) if video else [], "unsure": unsure(c, words)}


def facts(name):
    info = note(name)
    if not info.get("length") and info.get("source") and os.path.exists(info["source"]):       # read before the studio existed
        i = probe(info["source"])
        info = note(name, length=round(i["dur"], 2), fps=engine.out_fps(i), size=[i["w"], i["h"]])
    return info


def laid(name, c, words, info):
    pieces, spoken = engine.timeline(words, c, info.get("length") or words[-1]["e"] + 1, info.get("fps", 30))
    return pieces, spoken, engine.plan_shots(pieces, spoken, c, info.get("fps", 30))


def view(name, key, words=None, info=None):
    """One clip with everything the page draws: where each word falls in the finished clip, the shots and the captions."""
    words, info = words or read(at(name, "words.json"), []), info or facts(name)
    c, fps = read(at(name, "clips.json"), {})[key], info.get("fps", 30)
    if "parts" not in c:
        c = settle(c, words)
    pieces, spoken, shots = laid(name, c, words, info)

    def word_at(t):
        return next((w["i"] for w in spoken if w["s"] >= t - 0.05), spoken[-1]["i"])
    return {**brief(name, key, c, words), **{k: c.get(k) for k in ("parts", "drop", "gold", "keep_pauses", "whole", "checked", "corrections", "captions", "headline", "scripture",
                                                                 "card", "crowd", "cover", "points", "why", "care", "maybe", "doubts", "post", "back", "posted")},
            "caption_style": engine.style_of(c),
            "auto": not c["shots"], "secs": round(pieces[-1]["f1"] / fps, 2), "time": [[w["i"], round(w["s"], 2), round(w["e"], 2)] for w in spoken],
            "pieces": [[round(p["at"], 3), round(p["until"], 3), round(p["f0"] / fps, 3)] for p in pieces],
            "shots": [{"at": round(s["f0"] / fps, 2), "secs": round((s["f1"] - s["f0"]) / fps, 2), "size": s["size"], "word": word_at(s["f0"] / fps)} for s in shots],
            "caps": [[round(g["s"], 2), round(g["e"], 2), [[w["text"], w["gold"], round(w["s"], 2)] for w in g["words"]]] for g in engine.group_captions(spoken, c)]}


def add_clip(name, a, b):
    words, info = read(at(name, "words.json"), []), note(name)
    whole([a, b], len(words) - 1)
    if a > b or words[b]["e"] - words[a]["s"] > 300:
        raise No("Choose less than five minutes.")
    with lock:
        clips = read(at(name, "clips.json"), {})
        said = " ".join(w["w"] for w in words[a:min(b, a + 8) + 1]).strip(" .,;:")
        key = slug(said, clips)
        clips[key] = settle(new_clip(words, [[a, b]], said, options=info.get("options"), by="hand"), words)
        write(at(name, "clips.json"), clips)
    return view(name, key)


# ---------- messages ----------
def message(name):
    info, words, sound = facts(name), read(at(name, "words.json"), []), read(at(name, "sound.json"), {})
    clips = [k for k, c in read(at(name, "clips.json"), {}).items() if not c.get("off")] if words else []
    out = [view(name, k, words, info) for k in clips]
    out.sort(key=lambda c: (-(c["score"] or 0), c["at"]))
    return {"name": name, "title": info.get("title", name), "sermon": low_line(info)[0], "speaker": low_line(info)[1], "from": info.get("from", 0), "to": info.get("to") or info.get("length") or (words[-1]["e"] if words else 0),
            "words": [[w["w"], w["s"], w["e"], w["p"]] for w in words], "lines": sound.get("lines") or [[a, b, 0, None] for a, b in (sentences(words) if words else [])],
            "bars": sound.get("bars", []), "hot": sound.get("hot", 1), "clips": out, "how": info.get("how"), "setup": info.get("setup"), "auto_cut": info.get("auto_cut"), "found": info.get("found"), "looks": info.get("looks", 0),
            "gone": [{"id": k, "title": c.get("title") or k} for k, c in read(at(name, "clips.json"), {}).items() if c.get("off")],
            "crowd": [{**x, "name": os.path.basename(x["file"]), "pic": f"/media/{name}/crowd/{n}.jpg"} for n, x in enumerate(info.get("crowd", []))]}


def home():
    """Everything the page watches while it is open."""
    with lock:
        out = []
        for n in names():
            words, ready = None, os.path.exists(at(n, "words.json"))
            try:
                info, clips = note(n), read(at(n, "clips.json"), {})
                if ready and clips:
                    words = cached_words(n)
            except No as e:                                      # the others still open
                out.append({"name": n, "title": n, "seconds": 0, "ready": False, "broken": True, "job": None, "error": str(e), "added": None, "pic": "", "clips": []})
                continue
            j = job_of(n)
            out.append({"name": n, "title": info.get("title", n), "seconds": (info.get("to") or 0) - (info.get("from") or 0), "ready": ready, "setup": info.get("setup"),
                        "how": info.get("how"), "auto_cut": info.get("auto_cut"), "live": bool(info.get("live")), "told": info.get("told"), "job": progress(j) if j else None, "error": failed.get((n, None)), "added": info.get("added"), "pic": f"/media/{n}/thumb.jpg",
                        "clips": [brief(n, k, c, words) for k, c in clips.items() if not c.get("off")] if words else []})
        s = settings()
        return {"messages": sorted(out, key=lambda m: -(m["added"] or 0)), "words": s["words"], "flyer": "/kept/" + s["flyer"] if s["flyer"] else None,
                "ai": bool(shutil.which("claude")), "films": "Movies" if MAC else "Videos", "waiting": len(queue), "speaker": s.get("speaker") or CHURCH.speaker, "church": {"name": CHURCH.name, "short": CHURCH.short, "speaker": CHURCH.speaker, "place": CHURCH.place, "services": CHURCH.services, "colours": CHURCH.hex, "starter": CHURCH.starter, "made": CHURCH.made, "stamp": CHURCH.stamp}, "low": guard.free(MESSAGES) < doctor.LOW}


seen = {}


def cached_words(name):
    path = at(name, "words.json")
    when = os.path.getmtime(path)
    if seen.get(name, (0,))[0] != when:
        seen[name] = (when, read(path, []))
    return seen[name][1]


def find(q):
    q, out = " ".join(re.sub(r"[^\w' ]+", " ", q.lower()).split()), []
    if len(q) < 2:
        return []
    for n in names():
        if not os.path.exists(at(n, "words.json")):
            continue
        try:
            words, title = cached_words(n), note(n).get("title", n)
        except No:
            continue
        flat, start = "", []
        for w in words:
            start.append(len(flat))
            flat += " ".join(re.sub(r"[^\w' ]+", " ", w["w"].lower()).split()) + " "
        for m in re.finditer(re.escape(q), flat):
            i = int(np.searchsorted(start, m.start(), side="right")) - 1
            j = int(np.searchsorted(start, m.end() - 1, side="right")) - 1
            say = lambda a, b: " ".join(w["w"] for w in words[max(0, a):b])                      # noqa: E731
            out.append({"message": n, "title": title, "at": words[i]["s"], "word": i, "before": say(i - 6, i), "hit": say(i, j + 1), "after": say(j + 1, j + 9)})
            if len(out) >= 60:
                return out
    return out


def look_up(link):
    """The title and length behind a link, before anything is fetched."""
    u = urlparse(link if re.match(r"https?://", link) else "https://" + link)
    if re.sub(r"^(www|m)\.", "", u.hostname or "") not in LINKS:
        raise No("That is not a YouTube or Google Drive link. Copy it again, or choose the file instead.")
    try:
        r = subprocess.run([sys.executable, "-m", "yt_dlp", "-J", "--no-playlist", "--no-warnings", "--", u.geturl()], capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=90)
        if re.search(r"will begin|premieres in|not started", r.stderr or "", re.I):
            raise No("That stream has not started yet. Paste the link again when it is live.")
        if stream.refused(r.stderr):
            raise No(stream.BUSY)
        d = json.loads(r.stdout)
    except (ValueError, TypeError, subprocess.TimeoutExpired):
        raise No("That link did not open. Check that anyone with the link can see it and that the internet is on, or choose the file instead.") from None
    out = {"link": u.geturl(), "name": d.get("title") or "", "seconds": d.get("duration") or 0, "height": d.get("height") or 0, "live": False}
    rate = (d.get("tbr") or 0) * 125                             # bytes a second
    if d.get("live_status") == "post_live":
        raise No("That stream has just ended and YouTube is still saving it. Paste the same link again in a while.")
    if d.get("live_status") == "is_live":
        try:
            back, t = stream.how_far_back(d)
        except OSError:
            raise No("The stream opened, but nothing came in. Check the internet, then try again.") from None
        if not t:
            raise No("This stream cannot be recorded. Wait until it ends, then paste the same link again.")
        out.update(live=True, seconds=0, back=back, height=t["height"])
        rate = t["rate"]
    opened[out["link"]] = {**out, "rate": rate}
    return out


def look_at_file(path):
    try:
        i = probe(path)
    except (SystemExit, KeyError, ValueError):
        raise No("That file is not a video this laptop can read. Choose another one.") from None
    if i["a"] is None:
        raise No("That video has no sound, so there is nothing to read.")
    picked.add(os.path.abspath(path))
    return {"file": os.path.abspath(path), "name": os.path.splitext(os.path.basename(path))[0], "seconds": i["dur"], "height": min(i["w"], i["h"])}


def choose(kind):
    r = subprocess.run([sys.executable, os.path.join(HERE, "choose.py"), kind], capture_output=True, text=True, encoding="utf-8", errors="replace")
    return os.path.abspath(r.stdout.strip()) if r.stdout.strip() else None


def seconds(text):
    if not str(text or "").strip():
        return None
    if not re.fullmatch(r"\d{1,3}(:\d{1,2}){0,2}", text.strip()):
        raise No("Write the time like 12:30, or 1:05:00.")
    return float(sum(int(p) * 60 ** i for i, p in enumerate(reversed(text.strip().split(":")))))


def add_message(d):
    title = " ".join(str(d.get("title", "")).split())[:120]
    if not title:
        raise No("Give the message a title.")
    a, b = seconds(d.get("from")), seconds(d.get("to"))
    if b is not None and b - (a or 0) < 10:
        raise No("The end must come after the start.")
    link = file = None
    if d.get("link"):
        link = str(d["link"])
        if re.sub(r"^(www|m)\.", "", urlparse(link).hostname or "") not in LINKS:
            raise No("That is not a YouTube or Google Drive link.")
        i = opened.get(link)
        if not i:
            link = look_up(link)["link"]
            i = opened[link]
        if i["live"]:
            most = max(0, int(i["back"] // 60))
            source = {"live": {"back": min(most, max(0, int(d.get("back") or 0)))}, "rate": i["rate"]}
            a = b = None
        else:
            if i["seconds"] and (a or 0) >= i["seconds"] - 5:
                raise No("The start is after the end of that video.")
            source = {"rate": i["rate"], "size": [i["height"]] if i["height"] else None, "length": i["seconds"] or None}
            if (a or b is not None) and i["seconds"] and "youtu" in link:          # only that part is fetched, and all of it is read
                source.update(part=[a or 0, min(b or i["seconds"], i["seconds"])], length=None)
                a = b = None
    else:
        source = {}
        file = os.path.abspath(str(d.get("file", "")))
        if file not in picked or not os.path.exists(file):
            raise No("Choose the file again.")
    o = d.get("options") or {}
    with lock:
        name = slug(time.strftime("%Y-%m-%d") + " " + title, names())
        name = name if name.startswith("20") else time.strftime("%Y-%m-%d-") + name
        os.makedirs(at(name, "work"), exist_ok=True)
        if file and os.path.dirname(file) == inbox():            # a dropped file was copied here; it belongs to this message now
            file = shutil.move(file, at(name, "source" + os.path.splitext(file)[1].lower()))
        setup = d.get("setup") if d.get("setup") in ("teach", "hand", "auto") else "teach"
        write(at(name, "message.json"), {"title": title, "source": file, "link": link, "setup": setup, "how": "hand" if setup == "hand" else None, "look": str(d.get("look", ""))[:300],
                                         "start": a, "stop": b, "speaker": " ".join(str(d.get("speaker") or CHURCH.speaker).split())[:60], **source, "end_card": None, "added": time.time(),
                                         "options": {k: bool(o.get(k)) for k in ("pauses", "captions", "headline", "card")}})
        carry_on(name)
    return name


def inbox():
    return os.path.join(MESSAGES, ".dropped")


# ---------- the queue: one piece of heavy work at a time ----------
def add_job(name, kind, clip=None, draft=False):
    with lock:
        j = job_of(name, clip)
        if j:
            raise No("It is already in the queue.")
        short = room_for(name, kind, clip, draft)
        if short:
            raise No(short)
        failed.pop((name, clip), None)
        queue.append({"message": name, "kind": kind, "clip": clip, "draft": draft, "proc": None, "log": "", "stop": False})
        keep()
        wake.set()
    if kind == "record":                                         # it cannot wait its turn: the service is going on now
        threading.Thread(target=work_on, args=(queue[-1],), daemon=True).start()


def room_for(name, kind, clip, draft):
    """None when the disk has room for this piece of work, else a sentence for the screen. A disk that fills up half way spoils the work."""
    i = note(name)
    if kind == "cut":
        words = cached_words(name)
        long = sum(words[b]["e"] - words[a]["s"] for a, b in read(at(name, "clips.json"), {})[clip]["ranges"])
    else:
        long = (i.get("stop") or i.get("length") or 7200) - (i.get("start") or 0)
        if i.get("part") and not i.get("source"):
            long = i["part"][1] - i["part"][0]
    want, have = guard.needs(kind, long, max(i.get("size") or [2160]), draft, i.get("rate") or 0), guard.free(MESSAGES)
    for j in queue:                                              # what is already waiting needs its room too
        want += guard.needs(j["kind"], 60, max(note(j["message"]).get("size") or [2160]), j["draft"]) if j["kind"] == "cut" else 0
    return None if have > want else f"This needs about {want / 1e9:.1f} GB and the laptop has {have / 1e9:.1f} GB free. Make space in {CHURCH.short} look, then try again."


def space():
    """What can be cleared, and what is left."""
    with lock:
        return {"free": guard.free(MESSAGES), "spare": sum(b for _, b in guard.spare(MESSAGES, {j["message"] for j in queue}))}


def make_space():
    with picture, lock:
        won = guard.make_space(MESSAGES, {j["message"] for j in queue})
    return {"won": won, **space()}


def health():
    last = sorted(f for f in os.listdir(BACKUPS) if f.endswith(".zip")) if os.path.isdir(BACKUPS) else []
    return {"checks": [dict(zip(("how", "what", "wrong", "do"), c)) for c in doctor.check()], **space(), "copy": last[-1][:-4] if last else None}


def watch_over():
    """Once an hour: today's copy of every choice. Nothing is written when nothing changed."""
    while True:
        try:
            with lock:
                guard.back_up(MESSAGES, SETTINGS, BACKUPS)
        except OSError as e:
            print("the daily copy was not made:", e, file=sys.stderr, flush=True)
        time.sleep(3600)


def keep():
    write(LEFT, [{k: j[k] for k in ("message", "kind", "clip", "draft")} for j in queue])


def pick_up():
    """After a restart: carry on with whatever was running or waiting, and say so about anything that cannot."""
    for j in glance(LEFT, []):
        try:
            if j["message"] in names() and (j["clip"] is None or j["clip"] in read(at(j["message"], "clips.json"), {})):
                add_job(j["message"], j["kind"], j["clip"], j["draft"])
        except No as e:
            failed[(j["message"], j["clip"])] = str(e)
    for n in names():
        try:
            i = note(n)
        except No:
            continue
        if not job_of(n) and (not os.path.exists(at(n, "words.json")) or (i.get("setup") in ("teach", "auto") and not i.get("how"))):
            failed[(n, None)] = "This stopped before it finished."


def carry_on(name):
    """Queue whatever this message still needs. Also how a stopped one starts again."""
    i = note(name)
    if not i.get("source") or not os.path.exists(i["source"]):
        if not i.get("link"):
            raise No("The recording is no longer where it was. Put it back, or add the message again.")
        return add_job(name, "record" if i.get("live") else "fetch")
    if not os.path.exists(at(name, "words.json")):
        return add_job(name, "prep")
    if i.get("setup") in ("teach", "auto") and not i.get("how"):
        return add_job(name, "suggest")
    if i.get("setup") == "auto" and i.get("how") == "words" and not i.get("auto_cut"):
        best = sorted(((c.get("score") or 0, k) for k, c in read(at(name, "clips.json"), {}).items()
                       if (c.get("score") or 0) >= 70 and not c.get("cut") and not c.get("off")), reverse=True)
        note(name, auto_cut=len(best[:3]))
        for _, k in best[:3]:                                    # three strong clips beat ten
            add_job(name, "cut", k)


def progress(j):
    with lock:
        before = [x for x in queue if x["kind"] != "record"].index(j) if j in queue and j["kind"] != "record" else 0
    if not j["proc"] and j["kind"] == "record":
        return {"kind": "record", "draft": False, "stage": "Opening the stream", "percent": None, "left": None}
    if not j["proc"]:
        return {"kind": j["kind"], "waiting": before or 1, "stage": "Waiting its turn"}
    s = glance(at(j["message"], "work", "live.json"), {})
    if s.get("at", 0) < j["began"] - 1:
        s = {}
    done, total, left = s.get("done", 0), s.get("total", 0), s.get("left")
    if j["kind"] == "prep" and done > 20:
        left = round((time.time() - s["started"]) / done * (total - done))
    if j["kind"] == "record":
        return {"kind": "record", "draft": False, "stage": s.get("stage", "Opening the stream"), "percent": None, "left": None, "secs": s.get("secs", 0), "behind": s.get("behind", 0),
                "height": s.get("height") or 0, "ending": os.path.exists(at(j["message"], "recording", "finish"))}
    return {"kind": j["kind"], "draft": j["draft"], "stage": s.get("stage", "Starting"), "percent": round(100 * done / total) if total else None, "left": left,
            "caption": s.get("caption", ""), "live": f"/media/{j['message']}/work/live.jpg?{s['at']:.1f}" if j["kind"] == "cut" and s.get("stage") == "Cutting" and done else None}


def command(j):
    n, i, py = j["message"], note(j["message"]), [sys.executable, "-u"]
    if j["kind"] == "fetch":
        return py + [os.path.join(SCRIPTS, "fetch.py"), i["link"], n]
    if j["kind"] == "record":
        return py + [os.path.join(SCRIPTS, "record.py"), i["link"], n, "--back", str(i["live"]["back"])]
    if j["kind"] == "prep":
        part = [x for k, f in (("--from", "start"), ("--to", "stop")) if i.get(f) is not None for x in (k, str(i[f]))]
        return py + [os.path.join(SCRIPTS, "prep.py"), i["source"], "--name", n, "--title=" + i["title"], "--words=" + ", ".join(settings()["words"])] + part
    if j["kind"] == "suggest":
        return py + [os.path.join(SCRIPTS, "suggest.py"), n, "--look=" + (i.get("look") or "")]
    with lock:                                                   # the cut list is fixed now, with every change made while it waited
        clips = read(at(n, "clips.json"), {})
        c = settle(clips[j["clip"]], cached_words(n))
        fly = settings()["flyer"]
        c["end_card"] = os.path.join(SETTINGS, fly) if c.get("card") and fly else None
        j["hash"], j["line"] = mark(c), low_line(i)
        write(at(n, "clips.json"), clips)
    return py + [os.path.join(SCRIPTS, "cut.py"), n, j["clip"]] + (["--draft"] if j["draft"] else [])


def finished(j):
    n = j["message"]
    if j["kind"] == "suggest":
        got = glance(at(n, "work", "suggested.json"), {"how": "sound", "clips": []})
        with lock:
            clips, words = read(at(n, "clips.json"), {}), cached_words(n)
            for c in got["clips"]:
                clips[slug(c["title"], clips)] = settle(c, words)
            write(at(n, "clips.json"), clips)
            note(n, how=got["how"], found=len(got["clips"]), looks=note(n).get("looks", 0) + 1)
            warm.extend((n, k) for k, c in clips.items() if not c.get("cut"))
    if j["kind"] == "cut":
        with lock:
            clips = read(at(n, "clips.json"), {})
            clips[j["clip"]].update(cut={"hash": j["hash"], "line": j["line"], "draft": j["draft"], "at": time.time()}, back="")
            write(at(n, "clips.json"), clips)


def worker():
    while True:
        wake.wait()
        with lock:
            j = next((j for j in queue if j["kind"] != "record"), None)
            taping = any(j["kind"] == "record" for j in queue)
            if j:
                j["began"] = time.time()
            next_up = None if j or not warm else warm.pop(0)
            if not j and not next_up:
                wake.clear()
                guard.awake(taping)                              # a recording keeps the laptop up too
                continue
        guard.awake(True)
        if next_up:                                              # nothing to do: get previews ready before anyone asks
            try:
                preview(*next_up)
            except (No, SystemExit, KeyError, OSError) as e:
                print("preview:", next_up, e, file=sys.stderr, flush=True)
            continue
        work_on(j)


def work_on(j):
    """One job from start to finish."""
    worked, j["began"] = False, time.time()
    try:
        cmd = command(j)
        with lock:
            if not j["stop"]:
                cmd, how = guard.below(cmd)
                j["proc"] = subprocess.Popen(cmd, cwd=PROJECT, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                                             encoding="utf-8", errors="replace", env=dict(os.environ, PYTHONUTF8="1"), **how)
        if j["proc"]:
            if tie:
                tie(j["proc"])
            for line in j["proc"].stdout:
                j["log"] = (j["log"] + line)[-6000:]
            code = j["proc"].wait()
            rep = at(j["message"], "out", f"{j['clip']}.report.json")
            worked = code == 0 or (j["kind"] == "cut" and os.path.exists(rep) and os.path.getmtime(rep) >= j["began"])     # cut.py also says 1 for "look at this"
        if worked:
            finished(j)
    except Exception as e:                                                                   # noqa: BLE001  the queue must outlive any one job
        j["log"] += f"\nSTOP: {e}"
        worked = False
    with lock:
        queue.remove(j)
        where = (j["message"], j["clip"])
        if j["stop"]:
            for half in glob.glob(at(j["message"], "work", "**", "*.part.mp4"), recursive=True):       # up to a gigabyte each
                try:
                    os.remove(half)
                except OSError:
                    pass
            if j["clip"] is None:
                failed[where] = "Stopped."
        elif not worked:
            print(j["log"], file=sys.stderr, flush=True)
            said = j["log"].split("STOP: ")
            failed[where] = said[-1].strip().split("\n")[0][:300] if len(said) > 1 else "It stopped before it finished. Try again."
        elif j["clip"] is None:
            try:
                carry_on(j["message"])
            except No as e:
                failed[where] = str(e)
        keep()
        wake.set()


def finish(name):
    """Finish was pressed: the recording ends at this moment. Pressed again while it is catching up: it ends with what is in."""
    j = job_of(name)
    if not j or j["kind"] != "record":
        raise No("Nothing is being recorded for this message.")
    path = at(name, "recording", "finish")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    again = os.path.exists(path)
    with open(path, "w", encoding="utf-8") as f:
        f.write("now" if again else "soon")


def stop(name, clip=None):
    with lock:
        j = job_of(name, clip)
        if not j:
            return
        j["stop"] = True
        if not j.get("began") and j["kind"] != "record":
            queue.remove(j)
            keep()
            if clip is None:
                failed[(name, None)] = "Stopped."
            return
    guard.stop(j["proc"])


tie = guard.leash()                                                # closing the window stops the work too
atexit.register(lambda: [guard.stop(j["proc"]) for j in queue])


# ---------- the preview: the recording itself, small, framed as the cut will frame it ----------
picture = threading.Lock()


def preview(name, key):
    words, info = cached_words(name), facts(name)
    source = info.get("source") or ""
    if not os.path.exists(source):
        raise No("The recording is no longer where it was, so there is no picture. Put it back to carry on.")
    c = settle(read(at(name, "clips.json"), {})[key], words)
    pieces, _, shots = laid(name, c, words, info)
    fps, (w, h) = info.get("fps", 30), info["size"]
    with picture:
        engine.copies(pieces, source, info["length"], at(name, "work", "preview"), light)
        faces = engine.full_size({p: Faces(p) for p in {p["mp4"] for p in pieces}}, {"w": w, "h": h})
        soft = engine.softness(source, pieces, faces, at(name))
    shots = engine.keep_cuts(shots, pieces, faces, fps)
    crop, _ = engine.aim(shots, pieces, faces, c, fps, engine.closest(soft))
    f = next(iter(faces.values()))
    crop = np.round(crop / [f.w, f.h, f.h], 4)
    files = sorted(faces)
    return {"videos": [f"/media/{name}/preview/{os.path.basename(p)}" for p in files], "wide": f.w / f.h,
            "pieces": [[files.index(p["mp4"]), round(p["src"], 3), round(p["src"] + (p["f1"] - p["f0"]) / fps, 3), round(p["f0"] / fps, 3)] for p in pieces],
            "crop": [[round(s["f0"] / fps, 3), round(s["f1"] / fps, 3), crop[s["f0"]:s["f1"]:6].tolist()] for s in shots]}


def still(source, t, path, upright=True):
    """One picture from a recording, with his face in it."""
    if not os.path.exists(path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with picture:
            raw = run(["ffmpeg", "-v", "error", "-ss", f"{max(0, t):.2f}", "-i", source, "-frames:v", "1", "-vf", "scale=960:960:force_original_aspect_ratio=decrease", "-f", "image2pipe", "-c:v", "mjpeg", "-q:v", "3", "-"]).stdout
            img = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_COLOR)
            h, w = img.shape[:2]
            _, faces = cv2.FaceDetectorYN.create(YUNET, "", (w, h), 0.65, 0.3, 20).detect(img)
            x, y, fh = w / 2, h * 0.3, h * 0.2
            if faces is not None:
                f = max(faces, key=lambda r: r[3] * r[14])
                x, y, fh = f[0] + f[2] / 2, f[1] + f[3] / 2, f[3]
            shape = 9 / 16 if upright else 16 / 10
            ch = min(h, w / shape, max(fh * (6.5 if upright else 4), 200))
            left, top = int(np.clip(x - ch * shape / 2, 0, w - ch * shape)), int(np.clip(y - ch * 0.27 if upright else y - ch * 0.42, 0, h - ch))
            part = cv2.resize(img[top:top + int(ch), left:left + int(ch * shape)], (360, 640) if upright else (384, 240), interpolation=cv2.INTER_AREA)
            cv2.imencode(".jpg", part, [cv2.IMWRITE_JPEG_QUALITY, 86])[1].tofile(path)
    return path


def thumb(name, key=None):
    info = note(name)
    if not info.get("source") or not os.path.exists(info["source"]):
        return None
    if key is None:
        a = info.get("from") or info.get("start") or 0
        return still(info["source"], a + ((info.get("to") or info.get("stop") or a + 60) - a) * 0.3, at(name, "work", "pics", "message.jpg"), False)
    c = read(at(name, "clips.json"), {}).get(key)
    if not c:
        return None
    i = (c.get("cover") or {}).get("at", c["ranges"][0][0])
    return still(info["source"], cached_words(name)[i]["s"], at(name, "work", "pics", f"{i}.jpg"))


# ---------- what a person decides ----------
def ready(name, key):
    c = read(at(name, "clips.json"), {})[key]
    return c, state(name, key, c)


def approve(name, key):
    c, (st, _, _) = ready(name, key)
    if st not in ("review", "back"):
        raise No("This clip has to be cut before it can be approved.")
    change(name, key, approved=mark(c, "post"), back="")
    if c["cut"]["draft"]:                                        # he approved the quick copy; now make the real one
        add_job(name, "cut", key)


def again(name, key):
    """Sent back, put right without a new cut (the post text, say): the lead looks once more."""
    if ready(name, key)[1][0] != "back":
        raise No("Cut this clip first, then it goes to the lead.")
    change(name, key, back="")


def plan(name, key, day, hour):
    _, (st, _, _) = ready(name, key)
    if day is None:
        return change(name, key, day=None, hour=None)
    if st not in ("approved", "scheduled"):
        raise No("The media lead approves a clip before it gets a day.")
    if not re.fullmatch(r"20\d\d-\d\d-\d\d", day) or not re.fullmatch(r"[012]\d:[0-5]\d", hour):
        raise No("Choose a day and a time.")
    return change(name, key, day=day, hour=hour)


def rewrite(name, key):
    r = subprocess.run([sys.executable, os.path.join(SCRIPTS, "suggest.py"), name, "--rewrite", key], capture_output=True, text=True, encoding="utf-8", errors="replace",
                       env=dict(os.environ, PYTHONUTF8="1"))
    try:
        return edit(name, key, {"post": json.loads(r.stdout.strip().split("\n")[-1])})
    except (ValueError, IndexError):
        raise No((r.stderr.split("STOP: ")[-1].strip() or "Claude did not answer.")[:240]) from None


def saved_to():
    return os.environ.get("FORGE_CLIPS_SAVED") or os.path.join(os.path.expanduser("~"), "Movies" if MAC else "Videos", f"{CHURCH.short} clips")


def save_out(name, key):
    """The finished video, its cover and its post text, side by side in the Videos folder (Movies on a Mac)."""
    c, (st, _, _) = ready(name, key)
    src = at(name, "out", key + ".mp4")
    if st not in ("approved", "scheduled", "posted") or c["cut"]["draft"] or not os.path.exists(src):
        raise No("The full-quality video is not finished yet.")
    os.makedirs(saved_to(), exist_ok=True)
    base = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "", c.get("title") or key).strip(" .")[:80] or key
    shutil.copy2(src, os.path.join(saved_to(), base + ".mp4"))
    if os.path.exists(at(name, "out", key + "-cover.jpg")):
        shutil.copy2(at(name, "out", key + "-cover.jpg"), os.path.join(saved_to(), base + " (cover).jpg"))
    if any((c.get("post") or {}).values()):
        with open(os.path.join(saved_to(), base + " (post text).txt"), "w", encoding="utf-8") as f:
            f.write("\n\n".join(f"{p.upper()}\n{t}" for p, t in c["post"].items() if t))
    return base + ".mp4"


def set_line(name, sermon, speaker):
    """The sermon title and his name, low in every clip of this message. A clip already cut with other words goes back to be cut again."""
    neat = lambda t: " ".join(str(t or "").split())[:80]                                          # noqa: E731
    with lock:
        was = low_line(note(name))
        clips = read(at(name, "clips.json"), {})
        for c in clips.values():
            if c.get("cut") and c["cut"].get("line") is None:    # cut before the line was written down
                c["cut"]["line"] = was
        write(at(name, "clips.json"), clips)
        note(name, sermon=neat(sermon), speaker=neat(speaker))


def add_crowd(name):
    path = choose("crowd")
    if path:
        d = look_at_file(path) if probe(path)["a"] is not None else {"file": path, "seconds": probe(path)["dur"]}
        have = note(name).get("crowd", [])
        if all(x["file"] != path for x in have):
            note(name, crowd=have + [{"file": path, "seconds": round(d["seconds"], 2)}])


def set_church(d):
    """The church makes the studio its own: its name, who preaches, the town and its colours. The next cut uses them."""
    with lock:
        try:
            church.change(CHURCH.folder, colours=d.get("colours") if isinstance(d.get("colours"), dict) else None, **{k: d[k] for k in church.OWN if k in d})
        except church.Wrong as e:
            raise No(str(e)) from None
        CHURCH.again()


def set_logo():
    path = choose("logo")
    if path:
        img = cv2.imdecode(np.fromfile(path, np.uint8), cv2.IMREAD_UNCHANGED)
        if img is None:
            raise No("That picture could not be opened. Use a PNG with a clear background.")
        if img.ndim < 3 or img.shape[2] < 4 or img[..., 3].min() > 250:
            raise No("That logo has no clear background, so it would sit on the video as a block. Save it as a PNG with a clear background.")
        with lock:
            try:
                church.change(CHURCH.folder, logo=path)
            except church.Wrong as e:
                raise No(str(e)) from None
            CHURCH.again()


def set_flyer():
    path = choose("flyer")
    if path:
        img = cv2.imdecode(np.fromfile(path, np.uint8), cv2.IMREAD_COLOR)
        if img is None:
            raise No("That picture could not be opened. Use a JPG or PNG.")
        name = f"flyer-{time.strftime('%Y%m%d-%H%M%S')}{os.path.splitext(path)[1].lower()}"
        os.makedirs(SETTINGS, exist_ok=True)
        shutil.copy2(path, os.path.join(SETTINGS, name))
        settings(flyer=name)
