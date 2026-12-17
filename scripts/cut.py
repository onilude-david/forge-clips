"""Step 2: cut the chosen moments into finished vertical clips.

    python scripts/cut.py <message name> [clip name] [--draft]

Reads messages/<name>/clips.json. Word numbers come from moments.md.

{
  "fast-all-year": {
    "ranges": [[412, 538]],              words to keep; more than one range joins them in order
    "emphasis": [415, 430],              words set in gold (a tight shot lands on them where it can)
    "corrections": {"420": "Koinonia"},  fix what was mis-heard; "" hides a word from the captions
    "checked": [433],                    unclear words someone has listened to and confirmed
    "scripture": [[460, "JEREMIAH 1:5"]],   the plate under the caption, from that word, for 3 seconds
    "keep_pauses": [431],                leave the silence after this word whole
    "shots": [[412, "tight"], [450, "wide"]],   optional: choose the sizes by hand from those words on
    "crowd": [{"file": "crowd.mp4", "in": 4.0, "at": 470, "seconds": 1.8}],   reaction shots over his voice
    "cover": {"at": 415, "title": ["I FAST", "ALL YEAR"]},   the cover picture; the last line is gold
    "headline": "The fast I chose",      his own words for the cover picture
    "captions": true,                    false leaves the captions off
    "end_card": "flyer.jpg",             this clip's own flyer; null for none. Left out: the message's
    "max_enlarge": 2.2                   how far the picture may be enlarged before it goes soft
  }
}

The studio keeps its own notes in the same entry (title, why, state, post and so on); this script ignores them.

message.json: "sermon", or else "title", stands low on the screen with "speaker" under it, "end_card" a flyer shown at the end for about four seconds (or null).

Writes messages/<name>/out/: <clip>.mp4, <clip>-cover.jpg, <clip>.srt and <clip>.report.json, then runs check.py.
--draft makes a fast half-size copy for judging the cut.
"""
import argparse
import copy
import glob
import hashlib
import os
import re
import subprocess
import sys
import time
import wave
from concurrent.futures import ThreadPoolExecutor

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from common import (CAPTION_AIR, CAPTION_CAP, CAPTION_FONT, CHAR, COVER_FONT, CREAM, GOLD, H, INFO_FONT, LOGO, MESSAGES, NAME_FONT, ORANGE, SMOKE,
                    SR, W, Faces, Live, Lost, Writer, die, here, light, load, mezz, out_fps, own_python, probe, read_frames, run, save)
from common import BLUE, BOX, WHITE, face                                  # church laptop: the CCI look

FACE = {"tight": 0.122, "medium": 0.092}                         # his face as a share of the frame height
FACE_Y = {"tight": 0.270, "medium": 0.250, "wide": 0.250}        # where its centre sits
LOGO_END = 0.112                                                 # where the logo stops, as a share of the height
ORDER = ["medium", "tight", "medium", "wide"]
HOLDS = [6.5, 5.0, 7.5, 6.0]                                     # how long a shot aims to last
SHORTEST, LONGEST, BLINK = 3.0, 10.0, 0.8
MAX_GAP, PAD_IN, PAD_OUT = 1.15, 0.20, 0.45                      # a pause over MAX_GAP is shortened to PAD_OUT + PAD_IN
CAPTION_Y = 0.58                                                 # centre of the caption
TAIL, CARD = 0.45, 3.4                            # seconds
RUN, CLOSE = 1.4, 1.3                                            # after his last word: the picture carries on, then the Forge logo
UNDER, PAUSE_LIFT = 28.0, 2.0                                     # the instruments: dB below his voice while he speaks, and how much they rise when he pauses
# Church laptop: keyboard very faint (was 17.0, 6.0, and a floor of -18 below). Set 17 December 2026.
POOL = ThreadPoolExecutor(4)


# ---------- the cut ----------
def timeline(words, clip, length, fps):
    """Kept words -> pieces of the recording, with every word's time in the finished clip. Touches no video."""
    keep = set(clip.get("keep_pauses", []))
    pieces, spoken, t = [], [], 0.0
    ranges = clip["ranges"]
    for r, (first, last) in enumerate(ranges):
        if not 0 <= first <= last < len(words):
            die(f"range {first}-{last} is outside the transcript (0-{len(words) - 1})")
        group, groups = [first], []
        for i in range(first, last):
            if words[i + 1]["s"] - words[i]["e"] > MAX_GAP and i not in keep:
                groups.append(group)
                group = []
            group.append(i + 1)
        groups.append(group)
        for g, ids in enumerate(groups):
            before = words[ids[0] - 1]["e"] if ids[0] else 0.0
            after = words[ids[-1] + 1]["s"] if ids[-1] + 1 < len(words) else length
            final = r == len(ranges) - 1 and g == len(groups) - 1
            a = max(words[ids[0]]["s"] - PAD_IN, before + 0.01, 0)
            b = min(words[ids[-1]]["e"] + (TAIL if final else PAD_OUT), max(after - 0.02, words[ids[-1]]["e"] + 0.02), length)
            a0, b0 = round(t * fps), round((t + b - a) * fps)
            if b0 <= a0:
                continue
            t0 = a0 / fps
            pieces.append({"at": a, "until": b, "f0": a0, "f1": b0})
            for i in ids:
                spoken.append({"i": i, "w": words[i]["w"], "p": words[i]["p"], "s": t0 + words[i]["s"] - a, "e": t0 + words[i]["e"] - a})
            t = b0 / fps
    return pieces, spoken


def copies(pieces, source, length, folder, make=mezz):
    """Give every piece its working copy. Pieces close together share one, and small edits reuse it."""
    blocks = []
    for p in sorted(pieces, key=lambda p: p["at"]):
        if blocks and p["at"] - blocks[-1][1] < 30:
            blocks[-1][1] = max(blocks[-1][1], p["until"] + p.get("more", 0))
            blocks[-1][2].append(p)
        else:
            blocks.append([p["at"], p["until"] + p.get("more", 0), [p]])
    for a, b, inside in blocks:
        a, b = max(0, (a - 1) // 5 * 5), min(length, -(-(b + 1.5) // 5) * 5)
        mp4, wav, _ = make(source, a, b, folder)
        for p in inside:
            p.update(mp4=mp4, wav=wav, src=p["at"] - a)


def plan_shots(pieces, spoken, clip, fps):
    """Where the camera changes size: on the end of a phrase, and on every shortened pause."""
    end = pieces[-1]["f1"] / fps
    forced = []
    for c in (p["f0"] / fps for p in pieces[1:]):                # a removed word must not leave a shot too short to see
        if c - (forced[-1] if forced else 0.0) >= BLINK and end - c >= BLINK:
            forced.append(c)
    soft = []
    for a, b in zip(spoken, spoken[1:]):
        if re.search(r"[.?!,;:]$", a["w"]) or b["s"] - a["e"] > 0.22:
            soft.append(max(a["e"], b["s"] - 0.06))
    anywhere = [b["s"] - 0.04 for b in spoken[1:]]
    cuts, t, n = [0.0], 0.0, 0
    while True:
        want = t + HOLDS[n % len(HOLDS)]
        hard = next((c for c in forced if c > t + 0.02), None)
        if hard is not None and hard <= t + LONGEST and (hard <= want + 0.8 or hard - t < SHORTEST + 1.2):
            nxt = hard
        else:
            limit = min(t + LONGEST, (hard - SHORTEST) if hard else 1e9, end - SHORTEST)
            pool = [c for c in soft if t + SHORTEST <= c <= limit] or [c for c in anywhere if t + SHORTEST <= c <= limit]
            nxt = min(pool, key=lambda c: abs(c - want)) if pool else hard
        if nxt is None or nxt >= end - 0.3:
            break
        cuts.append(nxt)
        t, n = nxt, n + 1
    gold = [w["s"] for w in spoken if w["i"] in set(clip.get("emphasis", []))]
    manual = sorted((next((w["s"] - 0.04 for w in spoken if w["i"] >= i), None), size) for i, size in clip.get("shots", []))
    shots, k = [], 0
    if manual:
        manual = [(0.0 if t < 0.5 else t, z) for t, z in manual if t is not None]
        mine = {0.0, *(t for t, _ in manual)}
        cuts = sorted(mine | {c for c in forced if all(abs(c - t) >= BLINK for t in mine)})
    for a, b in zip(cuts, cuts[1:] + [end]):
        if manual:
            size = next((s for t, s in reversed(manual) if t is not None and t <= a + 0.05), manual[0][1])
        else:
            size = ORDER[k % len(ORDER)]
            if shots and any(a <= g < b for g in gold) and shots[-1]["size"] != "tight":
                size = "tight"
            while shots and size == shots[-1]["size"]:
                k += 1
                size = ORDER[k % len(ORDER)]
            k += 1
        shots.append({"f0": round(a * fps), "f1": round(b * fps), "size": size})
    return [s for s in shots if s["f1"] > s["f0"]]


def cameras(p, f, fps):
    """A piece, split where the recording itself changes camera: [(second in the working copy, first frame, last frame + 1)]"""
    at = [p["f0"]] + [n for n in (p["f0"] + int(np.ceil((c - p["src"]) * fps - 0.01)) for c in f.cuts) if p["f0"] < n < p["f1"]] + [p["f1"]]
    return [(p["src"] + (a - p["f0"]) / fps, a, b) for a, b in zip(at, at[1:]) if b > a]


def keep_cuts(shots, pieces, faces, fps):
    """A recording that already changes camera, such as a stream: our shots change where it does, and never across it."""
    new, before = {}, None
    for p in pieces:
        f = faces[p["mp4"]]
        for src, a, _ in cameras(p, f, fps):
            which = (p["mp4"], int(f.camera(src + 0.5 / fps)))
            if before is not None and which != before and (f.cuts or faces[before[0]].cuts):
                new[a] = True
            before = which
    out, near = [], 0.6 * fps
    for a in sorted(set(new) | {s["f0"] for s in shots if not s["f0"] or all(abs(s["f0"] - m) > near for m in new)}):
        was = next(s for s in reversed(shots) if s["f0"] <= a)
        out.append({**was, "f0": a, **({"own": True} if a in new else {})})
    for s, after in zip(out, out[1:] + [None]):
        s["f1"] = after["f0"] if after else shots[-1]["f1"]
        p = next(p for p in reversed(pieces) if p["f0"] <= s["f0"])
        f = faces[p["mp4"]]
        if f.cuts and not f.sees(p["src"] + (s["f0"] - p["f0"] + 0.5) / fps):
            s["size"] = "wide"                                   # the congregation, or a slide: all of it that fits
    return out


# ---------- the camera ----------
def ease_follow(x, width, fps):
    """The camera stays still while he is near the middle, then drifts after him."""
    cam, out, slack = x[0], [], 0.07 * width
    for v in x:
        if abs(v - cam) > slack:
            cam = v - np.sign(v - cam) * slack
        out.append(cam)
    n = int(fps * 1.4) | 1
    k = np.hanning(n + 2)[1:-1]
    return np.convolve(np.pad(out, n // 2, mode="edge"), k / k.sum(), mode="valid")


def aim(shots, pieces, faces, clip, fps, most=1.1):
    """A crop (centre x, top y, height, in the working copy's pixels) for every frame."""
    total = pieces[-1]["f1"]
    crop = np.zeros((total, 3))
    when, owner = np.zeros(total), np.zeros(total, int)
    for n, p in enumerate(pieces):
        when[p["f0"]:p["f1"]] = p["src"] + np.arange(p["f1"] - p["f0"]) / fps
        owner[p["f0"]:p["f1"]] = n
    enlarge = 0.0
    for n, s in enumerate(shots):
        r = slice(s["f0"], s["f1"])
        f = faces[pieces[owner[s["f0"]]]["mp4"]]
        full = min(f.h, f.w * H / W)
        small = min(full, H / clip.get("max_enlarge", most if full * most >= H * 1.35 else 2.2))      # a small recording has to be enlarged
        if f.track is None:
            cx, cy, fh = np.full(s["f1"] - s["f0"], f.w / 2), np.full(s["f1"] - s["f0"], f.h * 0.3), np.full(s["f1"] - s["f0"], f.h * 0.1)
        else:
            cx, cy, fh = f.at(when[r])
        face = float(np.median(fh))
        share = face / full                                      # already close in the recording: step in from there
        medium = max(FACE["medium"], share * 1.28)
        want = {"wide": full, "medium": face / medium, "tight": face / min(0.26, max(FACE["tight"], medium * 1.28))}[s["size"]]
        ch = float(np.clip(want, small, full))
        if n and not s.get("own") and (not f.cuts or f.sees(when[s["f0"]])) and abs(ch / crop[s["f0"] - 1, 2] - 1) < 0.10:      # a cut must look like a cut
            prev = crop[s["f0"] - 1, 2]
            closer = s["size"] == "tight" or (s["size"] == "medium" and shots[n - 1]["size"] == "wide")
            ch = prev * 0.84 if closer and prev * 0.84 >= small else min(full, prev * 1.18)
            if abs(ch / prev - 1) < 0.10:
                ch = max(small, prev * 0.84)
        s["enlarge"] = round(H / ch, 2)
        s["face"] = round(face / ch, 3)
        enlarge = max(enlarge, H / ch)
        h = np.full(len(cx), np.clip(ch, small, full))           # no slow zoom: a person holding a camera does not creep in on every shot
        cw = h * W / H
        x = np.clip(ease_follow(cx, ch * W / H, fps), cw / 2, f.w - cw / 2)
        sits = max(FACE_Y[s["size"]], LOGO_END + 0.92 * face / ch)   # the hair stays clear of the logo
        y = np.clip(np.median(cy) - sits * h, 0, f.h - h)
        crop[r] = np.stack([x, y, h], 1)
    return crop, enlarge


def full_size(faces, info):
    """The same face tracks, measured as they would be in the full working copy, so a light copy is framed like the final."""
    big = {}
    for p, f in faces.items():
        short = min(info["w"], info["h"])
        k = min(short, 2160) / min(f.w, f.h)
        big[p] = b = copy.copy(f)
        b.w, b.h, b.k, b.track = f.w * k, f.h * k, k, None if f.track is None else f.track * k
    return big


# ---------- the colour ----------
DEPTH, COLOUR = 1.0, 1.0                                         # the grade. Church laptop, CCI look: the phone's own colour (was 1.06, 0.90)


def grade_table(pieces, faces):
    """The natural look, as one lookup table: true blacks and the depth his skin really has. Only brightness is touched, so every colour keeps its
    own shade. Contrast and colour pushed onto a face the phone has smoothed make it look painted, or made by a computer."""
    grabs, skins = [], []
    for p in pieces[:: max(1, len(pieces) // 8)]:
        f = faces[p["mp4"]]
        for fr in read_frames(p["mp4"], p["src"] + 0.2, 1, f.w, f.h, 30):
            grabs.append(cv2.resize(fr, (160, max(2, int(160 * f.h / f.w))), interpolation=cv2.INTER_AREA).reshape(-1, 3))
            if f.sees(p["src"] + 0.2):
                cx, cy, h = (float(v) for v in f.at(p["src"] + 0.2))
                box = fr[int(max(0, cy - h * .2)):int(cy + h * .25), int(max(0, cx - h * .2)):int(cx + h * .2)]
                if box.size:
                    skins.append(np.median(box.reshape(-1, 3), 0))
    px = np.concatenate(grabs).astype(np.float32)[:, ::-1] / 255
    luma = px @ np.array([.2126, .7152, .0722], np.float32)
    skin = np.median(skins, 0)[::-1] if skins else None
    black = min(float(np.percentile(luma, 1.5)), 0.13) * 0.7
    g = (np.arange(128, dtype=np.float32) * 2 + 0.5) / 255
    b, gr, r = np.meshgrid(g, g, g, indexing="ij")
    rgb = np.stack([r, gr, b], -1).reshape(-1, 3)
    was = (rgb @ np.array([.2126, .7152, .0722], np.float32))[:, None]
    y = np.clip((was - black) / (1 - black), 0, 1) ** DEPTH
    x = y + (rgb * y / np.maximum(was, 1e-3) - y) * COLOUR
    top = x.max(1, keepdims=True)
    x = np.where(top > 1, y + (x - y) * (1 - y) / np.maximum(top - y, 1e-3), x)                # too strong for the screen: paler, never another colour
    table = np.round(np.clip(x, 0, 1)[:, ::-1] * 255).astype(np.uint8)                         # looked up by blue, green, red; gives blue, green, red
    return table, {"look": "natural", "black": round(black, 3), "skin_g_to_r": round(float(skin[1] / max(1, skin[0])), 2) if skin is not None else None}


def grade(img, table):
    out, rows = np.empty_like(img), range(0, len(img), 160)

    def band(y):
        half = (img[y:y + 160] >> 1).astype(np.uint32)
        out[y:y + 160] = table.take((half[..., 0] << 14) | (half[..., 1] << 7) | half[..., 2], axis=0)
    list(POOL.map(band, rows))
    return out


BRIGHT, DIM = 158, 122                                           # where his face may sit after the grade, 0 to 255


def even_light(pieces, faces, table):
    """A phone camera brightens itself against a dark curtain and his skin goes pale. One bend per frame keeps it the same."""
    bend = np.ones(pieces[-1]["f1"], np.float32)
    fps = pieces[-1]["f1"] / pieces[-1]["secs"]
    for p, (src, f0, f1) in [(p, part) for p in pieces for part in cameras(p, faces[p["mp4"]], fps)]:
        m, count = faces[p["mp4"]], f1 - f0
        if not m.sees(src + 0.5 / fps):
            continue
        got, long = [], count / fps
        n = max(1, int(long * 3))
        for k, fr in enumerate(read_frames(p["mp4"], src, n, m.w, m.h, 3, "fps=3")):
            cx, cy, h = (float(v) for v in m.at(min(src + k / 3, src + (count - 0.5) / fps)))
            box = fr[int(max(0, cy - h * .2)):int(cy + h * .25), int(max(0, cx - h * .2)):int(cx + h * .2)]
            if box.size:
                b, g, red = np.median(grade(np.ascontiguousarray(box), table).reshape(-1, 3), 0)
                got.append((k / 3, .0722 * b + .7152 * g + .2126 * red))
        if not got:
            continue
        at, lit = np.array(got, np.float32).T
        lit = np.array([np.median(lit[max(0, i - 2):i + 3]) for i in range(len(lit))])      # a hand across his face is not a change of light
        want = np.clip(lit, DIM, BRIGHT)
        g = np.clip(np.log(want / 255) / np.log(np.clip(lit, 20, 245) / 255), 0.8, 2.0)
        bend[f0:f1] = np.interp(np.linspace(0, long, count), at, g)
    return bend


def relight(img, bend):
    if abs(bend - 1) < 0.02:
        return img
    v = np.maximum(np.arange(256, dtype=np.float32), 1) / 255
    scale = cv2.LUT(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY), np.round(np.minimum(v ** (bend - 1), 1.6) * 128).astype(np.uint8))
    return cv2.multiply(img, cv2.merge([scale, scale, scale]), scale=1 / 128)               # brightness only: bending each colour turned his lips red


def softness(source, pieces, faces, folder):
    """0 for a crisp recording, 1 for a soft one: how little is lost when his face is halved in size and brought back. Cinematic mode and
    digital zoom both give a "4K" file with far less than 4K in it. Measured once on the recording itself, so preview, draft and final agree."""
    path, stamp = os.path.join(folder, "work", "crisp.json"), os.path.getmtime(source)
    have = load(path) if os.path.exists(path) else {}
    if have.get("stamp") == stamp:
        return have["soft"]
    got = []
    for p in pieces[:: max(1, len(pieces) // 4)]:
        f = faces[p["mp4"]]
        if f.track is None:
            continue
        for k in (0.25, 0.7):
            off = (p["until"] - p["at"]) * k
            if not f.sees(p["src"] + off):
                continue
            cx, cy, h = (float(v) for v in f.at(p["src"] + off))
            fr = next(read_frames(source, p["at"] + off, 1, round(f.w), round(f.h), 30, f"scale={round(f.w)}:{round(f.h)}"))
            box = cv2.cvtColor(np.ascontiguousarray(fr[int(max(0, cy - h * .5)):int(cy + h * .5), int(max(0, cx - h * .4)):int(cx + h * .4)]), cv2.COLOR_BGR2GRAY).astype(np.float32)
            if min(box.shape) < 80:
                continue
            box = box[:box.shape[0] // 2 * 2, :box.shape[1] // 2 * 2]
            small = cv2.resize(box, None, fx=0.5, fy=0.5, interpolation=cv2.INTER_AREA)
            lost = box - cv2.resize(small, box.shape[::-1], interpolation=cv2.INTER_CUBIC)
            got.append(float(np.sqrt((lost ** 2).mean()) / (box.std() + 1e-3)))
    lost = float(np.median(got)) if got else None
    soft = round(float(np.clip((0.050 - lost) / 0.032, 0, 1)), 2) if got else 0.0
    save(path, {"stamp": stamp, "soft": soft, "lost": lost}, spare=False)
    return soft


def closest(soft):
    """How far the close shot may go in: 1.1 finished pixels for each recorded one when it is crisp, 0.72 when it is soft."""
    return 1.1 - 0.38 * soft


GRAIN = []


def texture(img, soft, n):
    """Nothing is ever sharpened: that is what makes a person look cut out and painted. A soft recording has edges the phone drew, so those are
    eased a little. Fine film grain goes over all of it."""
    if not GRAIN:
        rng = np.random.default_rng(1)
        for _ in range(7):
            g = cv2.GaussianBlur(rng.standard_normal((H + 64, W + 64)).astype(np.float32), (0, 0), 0.7)
            GRAIN.append(g / g.std())
    y = cv2.cvtColor(img, cv2.COLOR_BGR2YCrCb)
    luma = y[..., 0].astype(np.float32)
    fine = np.clip(luma - cv2.GaussianBlur(luma, (0, 0), 1.6), -14, 14)
    dx, dy = n * 37 % 64, n * 23 % 64
    weight = cv2.LUT(y[..., 0], (np.float32(0.30) + 2.4 * (v := np.arange(256, dtype=np.float32) / 255) * (1 - v)).astype(np.float32))     # least on white and black
    out = luma + fine * (-0.36 * soft) + GRAIN[n % 7][dy:dy + H, dx:dx + W] * weight * (0.8 + 1.1 * soft) * 0.0   # church laptop: no grain, as CCI
    y[..., 0] = np.clip(out + 0.5, 0, 255).astype(np.uint8)
    return cv2.cvtColor(y, cv2.COLOR_YCrCb2BGR)


# ---------- words and marks on the picture ----------
def font(path, px):
    if not os.path.exists(path):
        die(f"the font {os.path.basename(path)} is not installed")
    return ImageFont.truetype(path, px)


def cap_font(path, cap):
    """The size at which a capital is `cap` px tall."""
    x = font(path, 400)
    box = x.getbbox("H")
    return font(path, round(400 * cap / (box[3] - box[1])))


def lettering(parts, fnt, space=None, shadow=12, air=CAPTION_AIR):
    """One line of text, [(text, colour)], on a soft shadow: clean letters that still hold on a white wall."""
    box = fnt.getbbox("H")
    air *= box[3] - box[1]                                       # a little space between the letters
    space = fnt.getlength(" ") + air if space is None else space

    def places(word):
        x, out = 0.0, []
        for a, b in zip(word, word[1:] + " "):
            out.append((a, x))
            x += fnt.getlength(a + b) - fnt.getlength(b) + air
        return out, x - air
    width = sum(places(t)[1] for t, _ in parts) + space * (len(parts) - 1)
    pad = 44
    size = (int(width) + pad * 2, box[3] - box[1] + pad * 2)
    top = pad - box[1]
    dark, text = Image.new("L", size, 0), Image.new("RGBA", size, (0, 0, 0, 0))
    d, t, x = ImageDraw.Draw(dark), ImageDraw.Draw(text), float(pad)
    for word, colour in parts:
        letters, wide = places(word)
        for c, dx in letters:
            d.text((x + dx, top + 3), c, font=fnt, fill=255, stroke_width=3, stroke_fill=255)
        for c, dx in letters:
            t.text((x + dx, top), c, font=fnt, fill=colour + (255,))
        x += wide + space
    img = Image.new("RGBA", size, SMOKE + (0,))
    wide, near = (np.array(dark.filter(ImageFilter.GaussianBlur(b)), np.float32) for b in (shadow, 3))
    img.putalpha(Image.fromarray(np.clip(wide * 0.85 + near * 0.42, 0, 215).astype(np.uint8)))
    return Image.alpha_composite(img, text)


def boxed(text, fnt, air=CAPTION_AIR, colour=WHITE, fill=BOX, alpha=235):
    """Church laptop, the CCI look: white capitals on a dark rounded box, no shadow."""
    box = fnt.getbbox("H")
    cap = box[3] - box[1]
    air *= cap
    x, marks = 0.0, []
    for a, b in zip(text, text[1:] + " "):
        marks.append((a, x))
        x += fnt.getlength(a + b) - fnt.getlength(b) + (air if a != " " else 0)
    wide = x - air
    px, py = round(cap * 0.42), round(cap * 0.34)
    size = (int(wide) + px * 2, cap + py * 2)
    img = Image.new("RGBA", size, (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((0, 0, size[0] - 1, size[1] - 1), radius=round(cap * 0.28), fill=fill + (alpha,))
    for c, dx in marks:
        d.text((px + dx, py - box[1]), c, font=fnt, fill=colour + (255,))
    return img


# Church laptop, 17 December 2026: caption styles the studio lets them pick per clip.
# name: (font, height of a capital in px, space between letters, most words on the screen)
STYLES = {"nifemi": (face("Montserrat-Black.ttf"), 38, 0.01, 2),            # as on @nifemidahunsi: white, the word being said on a blue box
          "cci": (face("Champion-HTF-Welterweight.otf"), 56, 0.05, 3),       # as CCI: white capitals on a dark rounded box
          "forge": (face("Champion-HTF-Welterweight.otf"), 56, 0.05, 3)}     # the Forge's own: cream on a soft shadow, main words in gold
STYLE = "nifemi"


def style_of(clip):
    return clip.get("caption_style") if clip.get("caption_style") in STYLES else STYLE


def group_captions(spoken, clip):
    """One to three words at a time, broken where he breathes."""
    fixes, gold = {int(k): v for k, v in clip.get("corrections", {}).items()}, set(clip.get("emphasis", []))
    most = STYLES[style_of(clip)][3]                             # church laptop: two words for his style, three for the others
    groups, cur = [], []
    for n, w in enumerate(spoken):
        text = re.sub(r"^[^\w'\"]+|[^\w'!?%]+$", "", fixes.get(w["i"], w["w"])).upper()
        if not text:
            continue
        item = {**w, "text": text, "gold": w["i"] in gold}
        if cur and (len(cur) == most or len(" ".join(c["text"] for c in cur)) + len(text) > 13 or w["s"] - cur[-1]["e"] > 0.35
                    or re.search(r"[.?!,;:]$", cur[-1]["w"]) or (item["gold"] and any(c["gold"] for c in cur))):
            groups.append(cur)
            cur = []
        cur.append(item)
    if cur:
        groups.append(cur)
    for a, b in zip(groups, groups[1:]):                         # no small word left alone on the screen
        near = b[0]["s"] - a[-1]["e"] < 0.6
        if not a or not near or re.search(r"[.?!,;:]$", a[-1]["w"]):
            continue
        short = len(" ".join(c["text"] for c in a + b)) <= 16 and len(a + b) <= most  # church laptop: was 3
        if min(len(a), len(b)) == 1 and short and sum(c["gold"] for c in a + b) < 2:
            b[:0], a[:] = a[:], []
        elif most == 3 and len(b) == 1 and len(b[0]["text"]) < 6 and len(a) == 3 and not (a[-1]["gold"] and b[0]["gold"]):
            b.insert(0, a.pop())
    groups = [g for g in groups if g]
    for n in range(len(groups) - 1):                             # "I" ... "can't die by": a breath after the first word must not leave it alone
        a, b = groups[n], groups[n + 1]
        if len(a) == 1 and len(a[0]["text"]) <= 2 and b[0]["s"] - a[0]["e"] < 0.9 and not re.search(r"[.?!]$", a[0]["w"]):
            b[:0], a[:] = a[:], []
            nxt = groups[n + 2] if n + 2 < len(groups) else None
            if len(b) > most and nxt and len(nxt) < most and nxt[0]["s"] - b[-1]["e"] < 0.35:
                nxt.insert(0, b.pop())
    groups = [g for g in groups if g]
    out = []
    for n, g in enumerate(groups):
        nxt = groups[n + 1][0]["s"] if n + 1 < len(groups) else 1e9
        out.append({"s": g[0]["s"] - 0.04, "e": min(nxt - 0.04, g[-1]["e"] + 0.45), "words": g})
    return out


def spoken_word(words, fnt, lit, air=CAPTION_AIR):
    """Church laptop, his Instagram style: white capitals on a soft shadow, the word being said on a blue rounded box."""
    box = fnt.getbbox("H")
    cap = box[3] - box[1]
    air *= cap
    space = fnt.getlength(" ") + air

    def wide(word):
        return sum(fnt.getlength(a + b) - fnt.getlength(b) + air for a, b in zip(word, word[1:] + " ")) - air
    px, py, pad = round(cap * 0.26), round(cap * 0.30), 44
    sizes = [wide(w) for w in words]
    size = (int(sum(sizes) + space * (len(words) - 1)) + (px + pad) * 2, cap + (py + pad) * 2)
    dark, text = Image.new("L", size, 0), Image.new("RGBA", size, (0, 0, 0, 0))
    d, t, x, top = ImageDraw.Draw(dark), ImageDraw.Draw(text), float(pad + px), pad + py - box[1]
    for n, (word, w) in enumerate(zip(words, sizes)):
        if n == lit:
            t.rounded_rectangle((x - px, pad, x + w + px, pad + cap + py * 2), radius=round(cap * 0.22), fill=BLUE + (255,))
        x0 = x
        for a, b in zip(word, word[1:] + " "):
            if n != lit:
                d.text((x0, top + 2), a, font=fnt, fill=255)
            x0 += fnt.getlength(a + b) - fnt.getlength(b) + air
        x += w + space
    x = float(pad + px)
    for word, w in zip(words, sizes):
        x0 = x
        for a, b in zip(word, word[1:] + " "):
            t.text((x0, top), a, font=fnt, fill=WHITE + (255,))
            x0 += fnt.getlength(a + b) - fnt.getlength(b) + air
        x += w + space
    img = Image.new("RGBA", size, SMOKE + (0,))
    img.putalpha(Image.fromarray(np.clip(np.array(dark.filter(ImageFilter.GaussianBlur(6)), np.float32) * 0.9, 0, 200).astype(np.uint8)))
    return Image.alpha_composite(img, text)


def draw_captions(groups, style=STYLE):
    """Church laptop: one picture per word being said, so his style can move the blue box; the others repeat one picture."""
    path, top, air, _ = STYLES[style]
    for g in groups:
        cap, words = top, [w["text"] for w in g["words"]]
        while True:
            fnt = cap_font(path, cap)
            if style == "nifemi":
                imgs = [spoken_word(words, fnt, n, air=air) for n in range(len(words))]
                wide = imgs[0].width - 88
            elif style == "cci":
                imgs = [boxed(" ".join(words), fnt, air=air)]
                wide = imgs[0].width
            else:
                imgs = [lettering([(w["text"], GOLD if w["gold"] else CREAM) for w in g["words"]], fnt, air=air)]
                wide = imgs[0].width - 88
            if wide <= 800 or cap < 24:
                break
            cap = int(cap * 0.92)
        g["imgs"] = [np.array(x) for x in imgs]
        g["img"] = g["imgs"][0]
    return groups


def plate(text):
    """The scripture plate."""
    fnt = cap_font(INFO_FONT, 25)
    w = int(fnt.getlength(text)) + 52
    img = Image.new("RGBA", (w, 62), CHAR + (235,))
    d = ImageDraw.Draw(img)
    d.rectangle((0, 0, 7, 62), fill=ORANGE + (255,))
    box = fnt.getbbox("H")
    d.text((30, 31 - (box[1] + box[3]) / 2), text, font=fnt, fill=CREAM + (255,))
    return np.array(img)


def standing_layer(title, name=""):
    """What stays on screen: soft dark at top and bottom, the logo, the sermon title and his name."""
    y = np.arange(H, dtype=np.float32)
    dark = np.zeros_like(y)                                      # church laptop, 17 December 2026: no dark shade at top and bottom (was below)
    # dark = np.clip(1 - y / 420, 0, 1) ** 1.6 * 0.20 + np.clip((y - 1240) / 680, 0, 1) ** 1.2 * 0.56       # light: a white wall must stay clean
    a = np.repeat((np.clip(dark, 0, 1) * 255).astype(np.uint8)[:, None], W, 1)
    img = Image.fromarray(np.dstack([np.full((H, W), c, np.uint8) for c in SMOKE] + [a]), "RGBA")
    logo = Image.open(LOGO).convert("RGBA")
    logo = logo.resize((150, round(150 * logo.height / logo.width)), Image.LANCZOS)              # church laptop: smaller, as CCI (was 190)
    under = Image.new("L", (W, H), 0)                            # a soft shadow: the white mark must hold on a white wall
    under.paste(logo.getchannel("A"), ((W - logo.width) // 2, 99))
    soft = np.array(under.filter(ImageFilter.GaussianBlur(14))).astype(np.float32) * 1.5 + np.array(under.filter(ImageFilter.GaussianBlur(4))) * 0.5
    shade = Image.new("RGBA", (W, H), SMOKE + (0,))
    shade.putalpha(Image.fromarray(np.clip(soft, 0, 190).astype(np.uint8)))
    img = Image.alpha_composite(img, shade)
    img.alpha_composite(logo, ((W - logo.width) // 2, 96))
    # Church laptop, the CCI look with the font spec: boxes low down, stacked from y = 1600. A small "SERMON TITLE" label,
    # the title in Montserrat Black (28 px capitals), his name under it in Montserrat SemiBold (21 px, 25 px when there is no title).
    y0, stack = 1600, []
    if title:
        stack.append(boxed("SERMON TITLE", cap_font(INFO_FONT, 15), air=0.08))
    for text, path, cap, air in ((title.upper(), INFO_FONT, 28, 0.06), (name, NAME_FONT, 21 if title else 25, 0.03)):
        if not text:
            continue
        while True:
            line = boxed(text, cap_font(path, cap), air=air)
            if line.width <= 860 or cap <= 15:
                break
            cap -= 1
        stack.append(line)
    for line in stack:
        img.alpha_composite(line, ((W - line.width) // 2, y0))
        y0 += line.height + 8
    rows = []                                                    # was: the title in Montserrat at 1510 and his name at 1562, as shadowed text over an orange rule
    for text, path, cap, air, y in rows:
        while True:
            line = lettering([(text, CREAM)], cap_font(path, cap), shadow=9, air=air)
            if line.width - 88 <= 760 or cap <= 15:
                break
            cap -= 1
        img.alpha_composite(line, ((W - line.width) // 2, y - line.height // 2))
    if rows:
        ImageDraw.Draw(img).rectangle((W // 2 - 30, 1456, W // 2 + 29, 1460), fill=ORANGE + (255,))
    return np.array(img)


def put(frame, img, cx, cy, scale=1.0):
    """Lay an RGBA image on a BGR frame, centred on cx, cy."""
    if scale != 1.0:
        img = cv2.resize(img, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA if scale < 1 else cv2.INTER_LINEAR)
    h, w = img.shape[:2]
    x, y = int(round(cx - w / 2)), int(round(cy - h / 2))
    x0, y0, x1, y1 = max(0, x), max(0, y), min(W, x + w), min(H, y + h)
    if x1 <= x0 or y1 <= y0:
        return
    part = img[y0 - y:y1 - y, x0 - x:x1 - x].astype(np.float32)
    a = part[..., 3:] / 255
    spot = frame[y0:y1, x0:x1]
    spot[:] = (spot * (1 - a) + part[..., 2::-1] * a + 0.5).astype(np.uint8)


def cover_picture(frame, lines, path):
    img = Image.fromarray(frame[..., ::-1]).convert("RGBA")
    y = np.arange(H, dtype=np.float32)
    a = np.clip((y - 640) / 1180, 0, 1)
    a = (a * a * (3 - 2 * a) * 242).astype(np.uint8)
    img.alpha_composite(Image.fromarray(np.dstack([np.full((H, W), c, np.uint8) for c in SMOKE] + [np.repeat(a[:, None], W, 1)]), "RGBA"))
    cap = 210
    while max(cap_font(COVER_FONT, cap).getlength(t.upper()) for t in lines) > 860:
        cap -= 6
    fnt, step = cap_font(COVER_FONT, cap), int(cap * 1.14)
    top = 1420 - step * (len(lines) - 1)                         # inside the part of the cover the profile grid shows
    for n, t in enumerate(lines):
        line = lettering([(t.upper(), GOLD if n == len(lines) - 1 and len(lines) > 1 else CREAM)], fnt, shadow=18, air=0.035)
        img.alpha_composite(line, (max(0, (W - line.width) // 2), top + n * step - line.height // 2))
    logo = Image.open(LOGO).convert("RGBA")
    logo = logo.resize((230, round(230 * logo.height / logo.width)), Image.LANCZOS)
    img.alpha_composite(logo, ((W - logo.width) // 2, 1566))
    img.convert("RGB").save(path, quality=94)


def closing_still():
    """The last picture: the Forge logo on smoke, with a little of the fire behind it."""
    y, x = np.mgrid[0:H, 0:W].astype(np.float32)
    glow = np.exp(-(((x - W / 2) / 520) ** 2 + ((y - H * 0.47) / 560) ** 2))[..., None] * 0.13
    plain = np.array(SMOKE, np.float32) * (1 - glow) + np.array(ORANGE, np.float32) * glow
    plain += np.random.default_rng(3).uniform(-0.7, 0.7, (H, W, 1)).astype(np.float32)      # no bands in the glow
    img = Image.fromarray(np.clip(plain, 0, 255).round().astype(np.uint8)).convert("RGBA")
    bare = np.array(img.convert("RGB"))[..., ::-1].copy()
    logo = Image.open(LOGO).convert("RGBA")
    logo = logo.resize((430, round(430 * logo.height / logo.width)), Image.LANCZOS)
    img.alpha_composite(logo, ((W - logo.width) // 2, round(H * 0.47) - logo.height // 2))
    return bare, np.array(img.convert("RGB"))[..., ::-1].copy()


def card_frames(path, count):
    card = Image.open(path).convert("RGB")
    back = card.resize((W, H), Image.BILINEAR).filter(ImageFilter.GaussianBlur(60)).point(lambda v: int(v * 0.5))
    k = min(W / card.width, H / card.height)
    card = card.resize((round(card.width * k), round(card.height * k)), Image.LANCZOS)
    back.paste(card, ((W - card.width) // 2, (H - card.height) // 2))
    still = np.array(back)[..., ::-1].copy()
    for _ in range(count):                                       # held still and whole, exactly as the church supplied it
        yield still


# ---------- the sound ----------
def loudness(path, chain="anull"):
    r = subprocess.run(["ffmpeg", "-nostats", "-i", path, "-af", chain + ",ebur128=peak=true", "-f", "null", "-"], capture_output=True,
                       text=True, encoding="utf-8", errors="replace").stderr
    return float(re.findall(r"I:\s+(-?[\d.]+) LUFS", r)[-1]), float(re.findall(r"Peak:\s+(-?[\d.]+|-inf) dBFS", r)[-1])


VOICE = (own_python("clearvoice-venv"),
         os.path.join(os.path.expanduser("~"), ".cache", "forge-voice", "htdemucs.th"))


def apart(raw, work, name):
    """His voice and everything else, as two tracks (voice.py). None when the voice tool is not on this computer."""
    if not all(map(os.path.exists, VOICE)):
        return None
    with open(raw, "rb") as f:
        mark = hashlib.sha1(f.read()).hexdigest()[:10]
    path = os.path.join(work, f"{name}.only-{mark}.wav")         # the same words again: no need to wait twice
    if not os.path.exists(path):
        for old in glob.glob(os.path.join(work, glob.escape(name) + ".only-*.wav")):
            os.remove(old)
        half = path + ".part"
        done = subprocess.run([VOICE[0], os.path.join(os.path.dirname(os.path.abspath(__file__)), "voice.py"), raw, half],
                              env=dict(os.environ, PYTHONUTF8="1"), capture_output=True, text=True, encoding="utf-8", errors="replace")
        if done.returncode:
            print("  (his voice could not be taken apart from the instruments; using the sound as it is)\n" + done.stderr[-400:], file=sys.stderr)
            return None
        os.replace(half, path)
    tracks = []
    for p in (raw, path):
        with wave.open(p) as f:
            tracks.append(np.frombuffer(f.readframes(f.getnframes()), np.int16).astype(np.float32) / 32768)
    return tracks[1], tracks[0] - tracks[1]


def ring(y):
    """The end of his last word, as a large room would carry it."""
    n = int(1.5 * SR)
    room = np.random.default_rng(7).standard_normal(n).astype(np.float32) * np.exp(-np.arange(n, dtype=np.float32) / (0.34 * SR))
    size = len(y) + n
    soft = np.fft.rfftfreq(size, 1 / SR)
    soft = np.clip(soft / 250, 0, 1) / (1 + (soft / 2600) ** 2)
    wet = np.fft.irfft(np.fft.rfft(y, size) * np.fft.rfft(room, size) * soft, size).astype(np.float32)
    return wet * (np.sqrt((y ** 2).mean()) + 1e-9) / (np.sqrt((wet[:len(y)] ** 2).mean()) + 1e-9) * 0.17


def wash(y, n, side=11):
    """The instruments' last chord, held like a soft pad for n samples. Any trace of speech in it is smeared away."""
    size, hop = len(y) + n, SR // 20
    k = np.arange(n, dtype=np.float32) / SR
    room = np.random.default_rng(side).standard_normal(n).astype(np.float32) * np.exp(-k / 2.2) * np.clip(k / 0.25, 0, 1)
    f = np.fft.rfftfreq(size, 1 / SR)
    soft = np.clip(f / 140, 0, 1) ** 2 / (1 + (f / 1500) ** 2)
    out = np.fft.irfft(np.fft.rfft(y, size) * np.fft.rfft(room, size) * soft, size).astype(np.float32)[-n:]
    pw = np.sqrt(np.convolve(out ** 2, np.ones(hop * 6) / (hop * 6), "same") + 1e-12)
    return out / pw * np.sqrt((y ** 2).mean())                  # one steady level: the fade is drawn afterwards


def fuller(rest):
    """The instruments as the phone heard them are thin and jump at every shortened pause. Warm them, open them left and right, and let a
    room carry each chord across the joins. Only what was played that day: nothing is added."""
    n, sides = int(2.2 * SR), []
    size = len(rest) + n
    f = np.fft.rfftfreq(size, 1 / SR)
    warm = np.clip(f / 60, 0, 1) ** 2 * (1 + 0.45 * np.exp(-((np.log2(np.maximum(f, 1) / 220)) / 0.9) ** 2)) / (1 + (f / 4200) ** 2)      # the top is where traces of his voice hide
    tone = np.fft.rfft(rest, size) * warm
    k = np.arange(n, dtype=np.float32) / SR
    for seed in (21, 22):
        room = np.random.default_rng(seed).standard_normal(n).astype(np.float32) * np.exp(-k / 0.75) * np.clip(k / 0.03, 0, 1)
        wet = np.fft.irfft(tone * np.fft.rfft(room, size), size).astype(np.float32)[:len(rest)]
        dry = np.fft.irfft(tone, size).astype(np.float32)[:len(rest)]
        wet *= np.sqrt((dry ** 2).mean()) / (np.sqrt((wet ** 2).mean()) + 1e-9)
        sides.append(0.62 * dry + 0.78 * wet)
    both = np.stack(sides)
    slow = np.sqrt(np.convolve((both ** 2).mean(0)[::480], np.ones(250) / 250, "same") + 1e-12)      # 2.5 s: gentle evening out, so it neither swells nor drops away
    lift = np.clip((np.median(slow) / slow) ** 0.6, 0.5, 2.0)
    return both * np.interp(np.arange(len(rest)), np.arange(len(slow)) * 480, lift).astype(np.float32)


def breathe(voice, under):
    """The level of the instruments in dB, moment by moment: low under his words, up a little when he leaves room."""
    hop = SR // 50
    e = 10 * np.log10((voice[:len(voice) // hop * hop].reshape(-1, hop) ** 2).mean(1) + 1e-9)
    speaks = (e > np.percentile(e, 70) - 16).astype(np.float32)
    g, x = np.zeros(len(speaks), np.float32), 1.0
    for i, v in enumerate(speaks):
        x += (v - x) * (0.35 if v > x else 0.045)                # out of his way at once, back slowly
        g[i] = x
    g = np.convolve(np.pad(g, 4, mode="edge"), np.ones(9) / 9, "valid")
    return np.interp(np.arange(len(voice)), np.arange(len(g)) * hop, under + PAUSE_LIFT * (1 - g)).astype(np.float32)


def build_sound(pieces, spoken, fps, said, card, work, name):
    """His voice in front, the room far below: joined without clicks, instruments taken down, set to -14 LUFS."""
    total = pieces[-1]["f1"]
    mix = np.zeros(int((total / fps + card) * SR) + SR // 10, np.float32)
    for n, p in enumerate(pieces):
        with wave.open(p["wav"]) as f:
            y = np.frombuffer(f.readframes(f.getnframes()), np.int16).astype(np.float32) / 32768
        final = n == len(pieces) - 1
        a, count = int(p["src"] * SR), int(((p["f1"] - p["f0"]) / fps + (card if final else 0)) * SR)
        y = y[a:a + count].copy()
        ramp = min(len(y) // 2, int(0.012 * SR))
        last = min(len(y), int(0.35 * SR)) if final else ramp
        y[:ramp] *= np.linspace(0, 1, ramp)
        y[-last:] *= np.linspace(1, 0, last) ** 1.5
        at = int(p["f0"] / fps * SR)
        mix[at:at + len(y)] += y
    hop = SR // 20
    db = 20 * np.log10(np.sqrt((mix[:int(said * SR) // hop * hop].reshape(-1, hop) ** 2).mean(1)) + 1e-6)
    talking = np.zeros(len(db), bool)
    for w in spoken:
        talking[int(w["s"] * 20):int(w["e"] * 20) + 1] = True
    quiet = db[~talking] if (~talking).sum() >= 8 else np.sort(db)[:max(4, len(db) // 10)]
    snr = float(np.median(db[talking]) - np.median(quiet))
    raw, lev = os.path.join(work, name + ".raw.wav"), os.path.join(work, name + ".voice.wav")

    def keep(y):
        with wave.open(raw, "wb") as f:
            f.setnchannels(y.ndim), f.setsampwidth(2), f.setframerate(SR)
            f.writeframes((np.clip(y.T, -1, 1) * 32767).astype(np.int16).tobytes())
    keep(mix)
    both = apart(raw, work, name) if snr < 22 else None          # a clean feed from the sound desk does not need it
    under = None
    if both:
        voice, rest = both
        power = [10 * np.log10((t[:len(talking) * hop].reshape(-1, hop) ** 2).mean(1) + 1e-9) for t in both]
        heard = power[0] > np.percentile(power[0], 60) - 12      # where the voice really is: word times can be a little late
        over = float(np.median((power[0] - power[1])[heard]))             # how far his voice stands over the instruments as recorded
        rest = fuller(rest)
        now_ = [10 * np.log10((t[:len(talking) * hop].reshape(-1, hop) ** 2).mean(1) + 1e-9) for t in (voice, rest.mean(0))]
        under = float(np.clip(np.median((now_[0] - now_[1])[heard]) - UNDER, -40, 6))       # felt, never in the way
        ride = breathe(voice, under)
    else:
        voice, rest = mix.copy(), np.zeros_like(mix)
    # The ending: he finishes, the room rings, and the instruments settle into one held chord that fades away.
    t = np.arange(len(mix), dtype=np.float32) / SR - said
    loud = lambda y: float(10 * np.log10((y ** 2).mean() + 1e-9)) if len(y) else -90.0             # noqa: E731
    goes_on = both and loud(voice[int((said + 0.15) * SR):]) > loud(voice[:int(said * SR)]) - 14       # he is already in his next sentence
    voice *= np.clip(-t / 0.14, 0, 1)
    tail = ring(voice[max(0, int((said - 1.1) * SR)):int(said * SR)])
    at = max(0, int((said - 1.1) * SR))
    tail *= np.clip((np.arange(len(tail)) / SR - 0.35) / 0.4, 0, 1)  # only under the last word and after it
    tail = tail[:len(mix) - at]
    voice[at:at + len(tail)] += tail
    length = len(mix) / SR - 0.1 - said
    lift = -4 if goes_on else 0               # a trace of his voice can hide in the instruments: keep them lower then
    level = (under or 0) + np.clip(t / 0.9, 0, 1) * lift
    if both:                                                     # the players go on to other notes: a held chord closes the clip instead
        length = min(length, 1.5)
    if both:
        level = level - (under or 0) + np.where(t < 0, ride, under)
    bed = rest * 10 ** (level / 20) * np.clip((length - t) / (length - 0.5), 0, 1) ** 2
    if both:                                                     # the end card must not sit in silence: hold the last chord under it
        a, full = int(said * SR), len(mix) / SR - 0.1 - said
        last = rest[:, max(0, a - int(2.5 * SR)):a]
        held = np.stack([wash(last[n], len(mix) - a, 11 + n) for n in (0, 1)]) * 10 ** ((under + 10) / 20)
        u = t[a:]
        bed[:, a:] += held * np.clip(u / 1.0, 0, 1) * np.clip((full - u) / (full - 1.2), 0, 1) ** 1.6
    keep(voice + bed)
    chain = ["highpass=f=85:p=2"]
    if snr < 22 and not both:                                    # light only: the people's answers must survive
        chain += [f"afftdn=nr={6 if snr >= 14 else 10}:nf={max(-70, min(-25, float(np.median(quiet)))):.0f}:tn=1",
                  "atrim=start_sample=1200", "asetpts=N/SR/TB", "apad=pad_len=1200"]
    now, _ = loudness(raw, ",".join(chain))
    chain += [f"volume={-22 - now:.2f}dB", "acompressor=threshold=-25dB:ratio=2.6:attack=8:release=160:knee=5:detection=rms",
              "equalizer=f=240:t=q:w=1:g=-1.5", "equalizer=f=3400:t=q:w=0.9:g=1.8", "deesser=i=0.35:m=0.5:f=0.5:s=o"]
    gain = 0.0
    for _ in range(4):
        tail = f"volume={gain:.2f}dB,aresample=192000,alimiter=limit=0.84:attack=5:release=70:level=false:latency=true,aresample={SR}"
        got, peak = loudness(raw, ",".join(chain + [tail]))
        if abs(got + 14) <= 0.3:
            break
        gain += -14 - got
    run(["ffmpeg", "-v", "error", "-y", "-i", raw, "-af", ",".join(chain + [tail]), "-ar", str(SR), "-ac", "2", lev])
    return lev, {"voice_over_room_db": round(snr, 1), "lufs": got, "peak": peak, "denoised": snr < 22 and not both, **({"voice_tool": bool(both)} if snr < 22 else {}),
                 **({"voice_over_instruments_db": round(over, 1), "instruments_turned_by_db": round(under, 1), "goes_straight_on": bool(goes_on)} if both else {})}


# ---------- the clip ----------
def srt(groups, path):
    def stamp(t):
        ms = int(max(0, t) * 1000)
        return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"
    lines, cur = [], []
    for g in groups:
        cur.append(g)
        if len(cur) == 3 or re.search(r"[.?!]$", g["words"][-1]["w"]):
            lines.append(cur)
            cur = []
    if cur:
        lines.append(cur)
    with open(path, "w", encoding="utf-8") as f:
        for n, c in enumerate(lines, 1):
            f.write(f"{n}\n{stamp(c[0]['s'])} --> {stamp(c[-1]['e'])}\n{' '.join(w['text'] for g in c for w in g['words'])}\n\n")


def cut(folder, name, clip, message, words, draft):
    work, out = os.path.join(folder, "work"), os.path.join(folder, "out")
    os.makedirs(work, exist_ok=True), os.makedirs(out, exist_ok=True)
    source = here(message["source"], folder)
    if not os.path.exists(source):
        die(f"the recording has moved: {source}")
    print(f"{name}: copying and tracking", flush=True)
    live = Live(work, job="cut", clip=name, draft=draft, stage="Copying his part of the recording")
    info = probe(source)
    fps = out_fps(info)
    pieces, spoken = timeline(words, clip, info["dur"], fps)
    end = pieces[-1]
    said = end["f1"] / fps                                       # he has finished; what follows is the ending
    run_on = max(0.0, min(RUN, info["dur"] - end["until"] - 0.15))
    end["until"], end["f1"] = end["until"] + run_on, end["f1"] + int(run_on * fps)
    flyer = clip.get("end_card", message.get("end_card"))        # a clip may have its own, or None for no flyer
    has_card, card_path = bool(flyer), flyer if flyer and os.path.isabs(flyer) else os.path.join(folder, flyer or "")
    if has_card and not os.path.exists(card_path):
        die(f"no end card at {card_path}")
    end["more"] = CARD if has_card else CLOSE                    # the music under the ending comes from here
    copies(pieces, source, info["dur"], os.path.join(work, "preview" if draft else "copies"), light if draft else mezz)
    live.say(stage="Finding his face")
    faces = {p: Faces(p) for p in {p["mp4"] for p in pieces}}
    shots = keep_cuts(plan_shots(pieces, spoken, clip, fps), pieces, faces, fps)
    big = full_size(faces, info)
    soft = softness(source, pieces, big, folder)
    crop, enlarge = aim(shots, pieces, big, clip, fps, closest(soft))
    crop /= next(iter(big.values())).k
    live.say(stage="Setting the colour from this footage")
    table, colour = grade_table(pieces, faces)
    pieces[-1]["secs"] = pieces[-1]["f1"] / fps
    bends = even_light(pieces, faces, table)
    colour["evened"] = [round(float(bends.min()), 2), round(float(bends.max()), 2)]
    groups = draw_captions(group_captions(spoken, clip), style_of(clip))
    groups[-1]["e"] = said + 0.5                                 # the last words rest on the screen
    show = clip.get("captions", True)
    start_of = {w["i"]: w["s"] for w in spoken}

    def when(i, what):
        if i not in start_of:
            die(f"{what}: word {i} is not in this clip")
        return start_of[i]
    plates = [(when(i, "scripture"), when(i, "scripture") + 3.0, plate(t.upper())) for i, t in clip.get("scripture", [])]
    for i in clip.get("emphasis", []):
        when(i, "emphasis")
    crowd = {}
    for c in clip.get("crowd", []):
        path = c["file"] if os.path.isabs(c["file"]) else os.path.join(folder, c["file"])
        mp4, _, cfps = mezz(path, c["in"], c["in"] + c["seconds"] + 0.2, os.path.join(work, "copies"))
        i, f0 = probe(mp4), round(when(c["at"], "crowd") * fps)
        h = min(i["h"], i["w"] * H / W)
        for n, fr in enumerate(read_frames(mp4, 0, round(c["seconds"] * fps), i["w"], i["h"], fps, f"fps={fps}")):
            x, y = (i["w"] - h * W / H) / 2, (i["h"] - h) / 2
            part = fr[int(y):int(y + h), int(x):int(x + h * W / H)]
            crowd[f0 + n] = cv2.resize(part, (W, H), interpolation=cv2.INTER_CUBIC)
    print(f"{name}: sound", flush=True)
    live.say(stage="Bringing his voice in front of the instruments")
    total = pieces[-1]["f1"]
    extra = round((RUN - run_on + (CARD if has_card else CLOSE)) * fps)
    sound, heard = build_sound(pieces, spoken, fps, said, extra / fps, work, name)
    speaks = heard.get("goes_straight_on")                       # his mouth is already on the next sentence: leave sooner
    going = round((said + (0.04 if speaks else 0.35)) * fps)                           # from here the picture gives way to the ending
    closes = card_frames(card_path, total + extra - going) if has_card else None
    bare, still = (None, None) if has_card else closing_still()

    def closing(img, f):
        if f < going:
            return img
        ease = lambda v: float(np.clip(v, 0, 1) ** 2 * (3 - 2 * np.clip(v, 0, 1)))               # noqa: E731
        t = (f - going) / fps
        a = ease(t / ((0.5 if speaks else 0.8) if has_card else 1.0))
        if has_card:
            return cv2.addWeighted(img, 1 - a, np.ascontiguousarray(next(closes)), a, 0)
        b = ease((t - 0.72) / 0.7)                                # the small logo is gone before the large one comes
        return cv2.addWeighted(img, 1 - a, cv2.addWeighted(bare, 1 - b, still, b, 0) if b < 1 else still, a, 0)

    def ready(title, name):
        stay = standing_layer(title, name)
        alpha = stay[..., 3:].astype(np.float32) / 255
        return np.repeat(np.round((1 - alpha) * 255), 3, 2).astype(np.uint8), np.round(stay[..., 2::-1] * alpha).astype(np.uint8)
    keep, add = ready(message.get("sermon", message.get("title", "")), message.get("speaker") or "")
    cover = clip.get("cover")
    cover_f = min(total - 1, round(when(cover["at"], "cover") * fps) + 3) if cover else None
    tmp = os.path.join(work, name + ".part.mp4")
    final = os.path.join(out, name + ("-draft.mp4" if draft else ".mp4"))
    size = "scale=540:960:flags=area:" if draft else "scale="
    enc = Writer(
        ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}", "-r", str(fps), "-i", "-", "-i", sound,
         "-vf", f"{size}in_range=pc:out_color_matrix=bt709:out_range=tv,format=yuv420p", "-c:v", "libx264", "-profile:v", "high",
         "-preset", "ultrafast" if draft else "medium", "-crf", "24" if draft else "17", "-maxrate", "14M", "-bufsize", "28M", "-g", str(fps * 2),
         "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709", "-color_range", "tv", "-c:a", "aac", "-b:a", "256k",
         "-shortest", "-movflags", "+faststart", tmp], os.path.join(work, name + ".encoder.log"))
    f, gi, began = 0, 0, time.time()
    plan = [{"at": round(s["f0"] / fps, 2), "seconds": round((s["f1"] - s["f0"]) / fps, 2), "size": s["size"]} for s in shots]
    live.say(stage="Cutting", shots=plan, total=round(total / fps, 2), done=0)
    for p in pieces:
        m = faces[p["mp4"]]
        for fr in read_frames(p["mp4"], p["src"], p["f1"] - p["f0"], m.w, m.h, fps):
            cx, top, ch = crop[f]
            k = H / ch
            img = cv2.warpAffine(fr, np.float32([[k, 0, W / 2 - cx * k], [0, k, -top * k]]), (W, H), flags=cv2.INTER_CUBIC,
                                 borderMode=cv2.BORDER_REPLICATE)
            img = grade(crowd.get(f, img), table)
            if f not in crowd:
                img = relight(img, float(bends[f]))
            if not draft:
                img = texture(img, soft, f)
            if f == cover_f:
                cover_picture(img, cover["title"], os.path.join(out, name + "-cover.jpg"))
            t = f / fps
            img = cv2.add(cv2.multiply(img, keep, scale=1 / 255), add)
            while gi < len(groups) - 1 and t >= groups[gi + 1]["s"]:
                gi += 1
            g = groups[gi]
            if show and (g["s"] - 1e-3 <= t < g["e"] or f == 0):
                new = next((w["s"] for w in g["words"] if w["gold"]), None)
                pop = 1 + 0.10 * max(0, 1 - abs(t - new - 0.07) / 0.09) if new is not None else 1.0
                lit = sum(1 for w in g["words"][1:] if t >= w["s"] - 0.04)   # church laptop: the blue box moves to the word being said
                put(img, g["imgs"][min(lit, len(g["imgs"]) - 1)], W / 2, H * CAPTION_Y, pop)
            for a, b, pl in plates:
                if a <= t < b:
                    put(img, pl, W / 2, H * CAPTION_Y + 100)
            last = img
            img = closing(img, f)
            enc.write(img.tobytes())
            f += 1
            if live.due():
                live.picture(img, done=round(f / fps, 2), left=round((time.time() - began) / f * (total - f)),
                             caption=" ".join(w["text"] for w in g["words"]))
            if f % (fps * 5) == 0:
                print(f"\r{name}: {f / fps:.0f} of {total / fps:.0f} s", end="", flush=True)
    for n in range(total + extra - f):
        enc.write(closing(last, f + n).tobytes())
    enc.close()
    os.replace(tmp, final)
    print()
    srt(groups, os.path.join(out, name + ".srt"))
    sure = set(clip.get("checked", [])) | {int(k) for k in clip.get("corrections", {})}
    save(os.path.join(out, name + ".report.json"), {
        "clip": name, "file": final, "draft": draft, "seconds": round(total / fps, 2), "said": round(said, 2), "card_seconds": round(extra / fps, 2), "fps": fps,
        "face_found": round(min(x.found for x in faces.values()), 2), "enlarge": round(enlarge, 2), "soft": soft,
        "shots": [{"at": round(s["f0"] / fps, 2), "seconds": round((s["f1"] - s["f0"]) / fps, 2), "size": s["size"], "enlarge": s["enlarge"],
                   "face": s["face"]} for s in shots],
        "pauses_shortened": len(pieces) - len(clip["ranges"]), "ranges": clip["ranges"],
        "parts": len(clip.get("parts") or clip["ranges"]), "colour": colour, "sound": heard,
        "unclear": [{"i": w["i"], "word": w["w"], "at": round(w["s"], 2)} for w in spoken if w["p"] < 0.5 and w["i"] not in sure],
        "captions": [{"s": round(g["s"], 2), "e": round(g["e"], 2), "text": " ".join(w["text"] for w in g["words"]),
                      "w": g["img"].shape[1] - 88} for g in groups],
        "words": [[w["i"], round(w["s"], 2)] for w in spoken],
        "scripture": [t for _, t in clip.get("scripture", [])], "cover": bool(cover)})
    live.say(stage="Finished", done=round(total / fps, 2), left=0, finished=True)
    return final


def twice(work):
    """Once more, by itself, when ffmpeg was lost. A full disk stays full, so that is said at once."""
    try:
        return work()
    except Lost as e:
        if "No space left" in str(e):
            raise
        print(f"\n{e}\nTrying once more.", flush=True)
        time.sleep(5)
        return work()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("message")
    ap.add_argument("clip", nargs="?")
    ap.add_argument("--draft", action="store_true")
    o = ap.parse_args()
    folder = os.path.join(MESSAGES, o.message)
    if not os.path.isdir(folder):
        die(f"no message folder {folder}; run prep.py first")
    clips = load(os.path.join(folder, "clips.json"))
    if o.clip and o.clip not in clips:
        die(f"no clip called {o.clip}; clips.json has: {', '.join(clips) or 'nothing yet'}")
    if not clips:
        die("clips.json is empty: choose the moments first")
    message, words = load(os.path.join(folder, "message.json")), load(os.path.join(folder, "words.json"))
    bad = 0
    for name in [o.clip] if o.clip else clips:
        twice(lambda: cut(folder, name, clips[name], message, words, o.draft))      # noqa: B023  called at once
        bad |= subprocess.run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), "check.py"), o.message, name]).returncode
    sys.exit(bad)


if __name__ == "__main__":
    main()
