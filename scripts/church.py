"""The church this studio belongs to: its name, speaker, colours, fonts, logos and clip rules, all read from one folder.

Swap the folder and the studio belongs to another church. It is "church" beside "studio", or the folder FORGE_CLIPS_CHURCH names.
church.json says what is what; the files it names sit beside it. See docs/church-folder.md.

    python scripts/church.py            says what it found, or the first thing that is wrong
"""
import json
import os
import re
import shutil
import sys

PROJECT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
COLOURS = ("cream", "gold", "char", "orange", "smoke", "white", "box", "blue")
ROLES = ("cover", "title", "name")                               # the lettering that is not a caption
OWN = {"name": "the church’s name", "short": "the short name", "speaker": "who preaches most", "place": "the town"}   # the words a church writes for itself


class Wrong(Exception):
    """The folder cannot be used as it is. The words say what to put right."""


def where(folder=None):
    return os.path.abspath(folder or os.environ.get("FORGE_CLIPS_CHURCH") or os.path.join(PROJECT, "church"))


def start():
    """A fresh copy of the studio belongs to no church yet: give it the starter folder, for the church to make its own."""
    starter = os.path.join(PROJECT, "church-starter")
    if not os.environ.get("FORGE_CLIPS_CHURCH") and not os.path.exists(os.path.join(where(), "church.json")) and os.path.isdir(starter):
        shutil.copytree(starter, where(), dirs_exist_ok=True)


class Church:
    def __init__(self, folder=None, check=True):
        """check=False takes the folder's word for its files, so the health check can list what is missing instead of stopping at the first."""
        self.folder, self.check = where(folder), check
        path = os.path.join(self.folder, "church.json")
        if not os.path.exists(path):
            raise Wrong(f"There is no church.json in {self.folder}.")
        try:
            with open(path, encoding="utf-8") as f:
                d = json.load(f)
        except ValueError as e:
            raise Wrong(f"church.json cannot be read: {e}") from None

        def need(box, key, kind, where="church.json"):
            if not isinstance(box, dict) or not isinstance(box.get(key), kind) or isinstance(box.get(key), bool) or (box[key].strip() if isinstance(box[key], str) else box[key]) in ("", [], {}):
                raise Wrong(f"{where} needs “{key}”.")
            return box[key]

        self.name, self.short, self.speaker = (" ".join(need(d, k, str).split()) for k in ("name", "short", "speaker"))
        self.place = " ".join(str(d.get("place", "")).split())   # town and country, for the post text
        self.words = [str(w) for w in d.get("words", [])]        # the studio's first list of names to spell right; the team adds to it
        self.listen = [str(w) for w in d.get("listen", [])]      # words this church says often, so the listener expects them
        days = d.get("services") if isinstance(d.get("services"), dict) else {}
        self.services = {k: " ".join(str(v).split())[:60] for k, v in days.items() if k in list("0123456") and str(v).strip()}   # shown on the calendar; 0 is Sunday
        self.colours = {k: self._rgb(k, need(need(d, "colours", dict), k, str, "colours")) for k in COLOURS}
        fonts = need(d, "fonts", dict)
        self.fonts = {r: self._font(need(fonts, r, dict, "fonts"), f"fonts, {r}") for r in ROLES}
        caps = need(d, "captions", dict)
        self.styles = {k: self._font(v, f"captions, {k}", words=True) for k, v in need(caps, "styles", dict, "captions").items()}
        self.style = need(caps, "style", str, "captions")
        if self.style not in self.styles:
            raise Wrong(f"captions: the style “{self.style}” is not one of {', '.join(self.styles)}.")
        files = need(d, "files", dict)
        self.logo, self.mark, self.rules, self.css = (self._file(need(files, k, str, "files")) for k in ("logo", "mark", "rules", "css"))
        self.mark_dark = self._file(files["mark_dark"]) if isinstance(files.get("mark_dark"), str) and files["mark_dark"] else self.mark   # for a light ground
        self.hex = {k: d["colours"][k].lower() for k in COLOURS}   # the colours as written, for the studio's pages
        self.starter = d.get("starter") is True                  # nobody has made it their own yet
        self.made = "made_from" in d                             # filled from a design system: changed there, not in the studio
        self.stamp = int(os.path.getmtime(path))

    def again(self):
        """Read the folder again after a change, so everything that holds this church sees it."""
        self.__init__(self.folder, self.check)

    def _rgb(self, key, text):
        if not re.fullmatch(r"#[0-9a-fA-F]{6}", text):
            raise Wrong(f"colours: “{key}” must look like #f6ead8, not {text}.")
        return tuple(int(text[i:i + 2], 16) for i in (1, 3, 5))

    def _file(self, name):
        path = os.path.normpath(os.path.join(self.folder, name))
        if os.path.commonpath([path, self.folder]) != self.folder:
            raise Wrong(f"{name} is outside the church folder.")
        if self.check and not os.path.isfile(path):
            raise Wrong(f"{name} is named in church.json but is not in {self.folder}.")
        return path

    def _font(self, d, where, words=False):
        cap, air = d.get("cap"), d.get("air", 0)
        if not isinstance(d.get("file"), str) or not isinstance(cap, (int, float)) or isinstance(cap, bool) or not 8 <= cap <= 400 or not isinstance(air, (int, float)):
            raise Wrong(f"{where} needs a “file” and a “cap” (the height of a capital, 8 to 400).")
        out = (self._file(os.path.join("fonts", d["file"])), cap, air)
        return out + (int(d.get("words", 3)),) if words else out


def change(folder=None, logo=None, colours=None, **words):
    """The studio changes a church’s own words, colours or logo. Nothing is kept unless the folder still reads whole afterwards."""
    folder = where(folder)
    path = os.path.join(folder, "church.json")
    with open(path, encoding="utf-8") as f:
        was = f.read()
    d = json.loads(was)
    if "made_from" in d:
        raise Wrong("This look comes from a design system. Change it there.")
    for k, v in words.items():
        if k not in OWN:
            raise Wrong(f"“{k}” is not changed here.")
        v = " ".join(str(v or "").split())[:80]
        if not v and k != "place":
            raise Wrong(f"Write {OWN[k]}.")
        d[k] = v
    for k, v in (colours or {}).items():
        if k not in COLOURS or not re.fullmatch(r"#[0-9a-fA-F]{6}", str(v)):
            raise Wrong("A colour must look like #2d73e1.")
        d["colours"][k] = v.lower()
    new = None
    if logo:
        ext = os.path.splitext(logo)[1].lower()
        if ext not in (".png", ".webp"):
            raise Wrong("Use a PNG or WebP logo with a clear background.")
        new = os.path.join(folder, "logo-own" + ext)
        shutil.copyfile(logo, new + ".new")
        d["files"]["logo"] = os.path.basename(new)
    d.pop("starter", None)
    try:
        if new:
            os.replace(new + ".new", new)
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            json.dump(d, f, ensure_ascii=False, indent=2)
        Church(folder)
    except (Wrong, OSError):
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(was)
        raise


def main():
    try:
        c = Church(*sys.argv[1:2])
    except Wrong as e:
        sys.exit(f"STOP: {e}")
    print(f"{c.name} ({c.short})\n{c.speaker}\nCaptions: {c.style}, of {', '.join(c.styles)}\n{c.folder}")


if __name__ == "__main__":
    main()
