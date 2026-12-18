"""Fills "church/" for The Forge from its design system, so the design system stays the one place a colour, logo or rule is changed.
Run it after the design system changes:  python scripts/make_church.py
The studio runs it by itself when the folder is missing, or when what it is made from has changed (keep_up)."""
import hashlib
import json
import os
import re
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PROJECT = os.path.dirname(HERE)
BRAND = os.path.join(os.path.dirname(os.path.dirname(PROJECT)), "design-systems", "the-forge")
FONTS = os.path.join(PROJECT, "fonts")
OUT = os.path.join(PROJECT, "church")
FILES = {"logo": ("assets/logo/forge-lockup-white.png", "logo-white.png"), "mark": ("assets/logo/forge-mark-orange.png", "mark.png"), "mark_dark": ("assets/logo/forge-mark-char.png", "mark-dark.png"),
         "rules": ("playbooks/sermon-clips.md", "clip-rules.md"), "css": ("web/forge-web.css", "studio.css")}
CHURCH = {
    "name": "The Forge International", "short": "Forge", "speaker": "Revivalist Oluwanifemi Dahunsi",
    "place": "Badagry, Nigeria", "services": {"0": "Sunday Service, 9 AM", "3": "Midweek Service, 6 PM"}, "words": ["Dahunsi", "Oluwanifemi", "Aradagun", "Badagry", "Honeyland", "LASU"],
    "listen": ["Badagry", "Aradagun", "Holy Ghost", "Holy Spirit", "consecration", "Kairos", "revival", "apostolic", "anointing"],
    "colours": {"white": "#ffffff", "box": "#262844", "blue": "#2d73e1"},      # the caption box colours are the clips' own; the rest come from colors.css
    "fonts": {"cover": {"file": "TuskerGrotesk-5800Super.ttf", "cap": 210}, "title": {"file": "Montserrat-Black.ttf", "cap": 28, "air": 0.06},
              "name": {"file": "Montserrat-SemiBold.ttf", "cap": 21, "air": 0.03}},
    "captions": {"style": "nifemi", "styles": {"nifemi": {"file": "Montserrat-Black.ttf", "cap": 38, "air": 0.01, "words": 2},
                                               "cci": {"file": "Champion-HTF-Welterweight.otf", "cap": 56, "air": 0.05, "words": 3},
                                               "forge": {"file": "Champion-HTF-Welterweight.otf", "cap": 56, "air": 0.05, "words": 3}}},
    "files": {k: v[1] for k, v in FILES.items()},
}


def places():
    """Where a font file may be: the studio's own "fonts" folder first, then where the computer keeps the fonts that are installed on it."""
    if sys.platform == "darwin":
        return [FONTS, os.path.expanduser("~/Library/Fonts"), "/Library/Fonts"]
    return [FONTS, os.path.join(os.environ.get("LOCALAPPDATA", ""), "Microsoft", "Windows", "Fonts"), os.path.join(os.environ.get("WINDIR", ""), "Fonts")]


def sources():
    """[(the file to copy, or None when it is nowhere, its place in the folder)]"""
    out = [(os.path.join(BRAND, src), name) for src, name in FILES.values()]
    sheet = os.path.join(BRAND, FILES["css"][0])                 # only the web fonts the studio's styling asks for: the design system holds others
    if os.path.isfile(sheet):
        with open(sheet, encoding="utf-8") as f:
            out += [(os.path.join(BRAND, "web", "fonts", n), "fonts/" + n) for n in sorted(set(re.findall(r'url\("fonts/([^"]+)"\)', f.read())))]
    for n in sorted({f["file"] for f in (*CHURCH["fonts"].values(), *CHURCH["captions"]["styles"].values())}):
        out.append((next((p for p in (os.path.join(d, n) for d in places()) if os.path.isfile(p)), None), "fonts/" + n))
    return out + [(os.path.join(BRAND, "colors.css"), "")]


def fingerprint():
    """Changes when anything the folder is made from changes: the values above, or a file in the design system or the fonts."""
    h = hashlib.sha256(json.dumps(CHURCH, sort_keys=True).encode())
    for src, name in sources():
        h.update(name.encode())
        if src and os.path.isfile(src):
            with open(src, "rb") as f:
                h.update(hashlib.sha256(f.read()).digest())
    return h.hexdigest()[:24]


def values():
    """Changes when the Forge's own values at the top of this file change, as a new version of the studio can bring."""
    return hashlib.sha256(json.dumps(CHURCH, sort_keys=True).encode()).hexdigest()[:24]


def keep_up():
    """Make the Forge's folder when it is not there, and again when what it is made from has changed (a new version of the studio, a new
    colour in the design system). A folder this did not make has no "made_from": it is another church's, or kept by hand, and is left alone.
    A laptop that was given the finished folder and has no design system (the church laptop) still takes new values from a new version."""
    path, d = os.path.join(OUT, "church.json"), None
    if os.path.exists(path):
        try:
            with open(path, encoding="utf-8") as f:
                d = json.load(f)
            made = d.get("made_from")
        except (OSError, ValueError, AttributeError):
            return
        if not made:
            return
    if not os.path.isfile(os.path.join(BRAND, "colors.css")):
        if d and d.get("made_values") != values():               # the files stay; the names, sizes and words follow the new version
            new = json.loads(json.dumps(CHURCH))
            new["colours"] = {**d.get("colours", {}), **CHURCH["colours"]}
            new.update(made_from=d["made_from"], made_values=values())
            with open(path, "w", encoding="utf-8", newline="\n") as f:
                json.dump(new, f, indent=2, ensure_ascii=False)
        return
    if d is None or d["made_from"] != fingerprint():
        main(say=False)


def main(say=True):
    with open(os.path.join(BRAND, "colors.css"), encoding="utf-8") as f:
        colours = f.read()
    css = dict(re.findall(r"--([\w-]+):\s*(#[0-9a-fA-F]{6})", colours))
    d = json.loads(json.dumps(CHURCH))
    d["colours"].update({k: css["forge-orange" if k == "orange" else k] for k in ("cream", "gold", "char", "orange", "smoke")})
    os.makedirs(os.path.join(OUT, "fonts"), exist_ok=True)
    gone = []
    for src, name in sources():
        if not name:
            continue
        if not src or not os.path.isfile(src):                   # the health check names it; the rest of the folder is still made
            gone.append(name)
            continue
        shutil.copyfile(src, os.path.join(OUT, *name.split("/")))
    if os.path.isfile(os.path.join(OUT, "studio.css")):
        with open(os.path.join(OUT, "studio.css"), encoding="utf-8") as g:
            sheet = g.read()
        with open(os.path.join(OUT, "studio.css"), "w", encoding="utf-8", newline="\n") as g:  # one file: the folder must stand by itself
            g.write(re.sub(r'@import\s+(url\()?["\']?\.\./colors\.css["\']?\)?;', lambda m: colours, sheet))
    d["made_values"] = values()
    d["made_from"] = fingerprint()                               # made by make_church.py, so it may be made again; take this line out to keep the folder by hand
    with open(os.path.join(OUT, "church.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump(d, f, indent=2, ensure_ascii=False)
    if say:
        print(OUT + ("\nNot found: " + ", ".join(gone) if gone else ""))


if __name__ == "__main__":
    main()
