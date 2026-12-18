"""The church folder: it is read whole or refused with words that say what to put right, and the Forge's folder says what the engine does today.

    python -m unittest tests.test_church
"""
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.error
import urllib.request
from unittest import mock

PROJECT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(PROJECT, "scripts")]
from church import Church, Wrong  # noqa: E402

GOOD = {"name": "Grace Chapel", "short": "Grace", "speaker": "Pastor Ada Obi", "words": ["Obi"],
        "colours": {k: "#102030" for k in ("cream", "gold", "char", "orange", "smoke", "white", "box", "blue")},
        "fonts": {r: {"file": "a.ttf", "cap": 30} for r in ("cover", "title", "name")},
        "captions": {"style": "plain", "styles": {"plain": {"file": "a.ttf", "cap": 40, "air": 0.02, "words": 2}}},
        "files": {"logo": "logo.png", "mark": "mark.png", "rules": "rules.md", "css": "studio.css"}}


class Folder(unittest.TestCase):
    def setUp(self):
        self.box = tempfile.mkdtemp(prefix="church-test-")
        self.addCleanup(shutil.rmtree, self.box, True)
        os.makedirs(os.path.join(self.box, "fonts"))
        for name in ("logo.png", "mark.png", "rules.md", "studio.css", "fonts/a.ttf"):
            open(os.path.join(self.box, name), "w").close()

    def write(self, **change):
        d = json.loads(json.dumps(GOOD))
        for k, v in change.items():
            d.pop(k) if v is None else d.update({k: v})
        with open(os.path.join(self.box, "church.json"), "w", encoding="utf-8") as f:
            json.dump(d, f)

    def test_another_church_is_read(self):
        self.write()
        c = Church(self.box)
        self.assertEqual((c.name, c.short, c.speaker, c.words), ("Grace Chapel", "Grace", "Pastor Ada Obi", ["Obi"]))
        self.assertEqual(c.colours["gold"], (16, 32, 48))
        self.assertEqual(c.styles["plain"], (os.path.join(self.box, "fonts", "a.ttf"), 40, 0.02, 2))
        self.assertEqual(c.fonts["cover"], (os.path.join(self.box, "fonts", "a.ttf"), 30, 0))
        self.assertTrue(os.path.samefile(c.logo, os.path.join(self.box, "logo.png")))

    def test_what_is_wrong_is_said(self):
        for change, said in (({"speaker": None}, "speaker"), ({"name": "  "}, "name"), ({"colours": {**GOOD["colours"], "gold": "gold"}}, "#f6ead8"),
                             ({"captions": {**GOOD["captions"], "style": "loud"}}, "loud"), ({"files": {**GOOD["files"], "logo": "gone.png"}}, "gone.png"),
                             ({"files": {**GOOD["files"], "rules": "../rules.md"}}, "outside"), ({"fonts": {**GOOD["fonts"], "name": {"file": "a.ttf", "cap": True}}}, "name")):
            self.write(**change)
            with self.assertRaises(Wrong) as e:
                Church(self.box)
            self.assertIn(said, str(e.exception))

    def test_no_folder_and_a_broken_file(self):
        with self.assertRaises(Wrong):
            Church(os.path.join(self.box, "nowhere"))
        with open(os.path.join(self.box, "church.json"), "w") as f:
            f.write("{")
        with self.assertRaises(Wrong):
            Church(self.box)


class Engine(Folder):
    """The clip engine takes its church from the folder, not from itself."""

    def ask(self, code):
        env = {**os.environ, "FORGE_CLIPS_CHURCH": self.box}
        return subprocess.run([sys.executable, "-c", "import sys; sys.path.insert(0, 'scripts'); " + code], cwd=PROJECT, env=env, capture_output=True, text=True)

    def test_another_church_changes_the_engine(self):
        self.write()
        r = self.ask("import common, prep, suggest, json; print(json.dumps([common.GOLD, common.STYLE, common.COVER_FONT, common.LOGO, prep.PROMPT, suggest.RULES_POST]))")
        self.assertEqual(r.returncode, 0, r.stderr)
        gold, style, cover, logo, prompt, post = json.loads(r.stdout)
        self.assertEqual((gold, style), ([16, 32, 48], "plain"))
        self.assertTrue(cover.startswith(self.box) and logo.startswith(self.box))
        self.assertIn("Grace Chapel, Pastor Ada Obi", prompt)
        self.assertNotIn("Forge", prompt + post)
        self.assertNotIn("Badagry", prompt + post)

    def test_a_broken_folder_stops_with_words_and_the_health_check_names_it(self):
        self.write(speaker=None)
        r = self.ask("import common")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("STOP:", r.stderr)
        self.assertIn("speaker", r.stderr)
        r = self.ask("import doctor, json; print(json.dumps(doctor.check()))")
        self.assertEqual(json.loads(r.stdout)[0][:2], ["must", "Church folder"])


class Making(unittest.TestCase):
    """The Forge's folder is made from its design system: again when that changes, never over a folder someone keeps by hand."""

    def setUp(self):
        import make_church
        self.m, self.box = make_church, tempfile.mkdtemp(prefix="church-make-")
        self.addCleanup(shutil.rmtree, self.box, True)
        brand, self.own, self.system, self.out = (os.path.join(self.box, n) for n in ("brand", "own", "system", "church"))
        for src, _ in make_church.FILES.values():
            os.makedirs(os.path.dirname(os.path.join(brand, src)), exist_ok=True)
            with open(os.path.join(brand, src), "w") as f:
                f.write('@import url("../colors.css");\n@font-face { src: url("fonts/used.woff2"); }' if src.endswith(".css") else "x")
        os.makedirs(os.path.join(brand, "web", "fonts"))
        for n in ("used.woff2", "the-website-only.woff2"):
            open(os.path.join(brand, "web", "fonts", n), "w").close()
        with open(os.path.join(brand, "colors.css"), "w") as f:
            f.write(":root { --forge-orange: #ff7e28; --gold: #f2b544; --cream: #f6ead8; --char: #1a0f0a; --smoke: #0d0806; }")
        os.makedirs(self.own), os.makedirs(self.system)
        self.fonts = sorted({f["file"] for f in (*make_church.CHURCH["fonts"].values(), *make_church.CHURCH["captions"]["styles"].values())})
        for p in (mock.patch.object(make_church, "BRAND", brand), mock.patch.object(make_church, "OUT", self.out), mock.patch.object(make_church, "FONTS", self.own),
                  mock.patch.object(make_church, "places", lambda: [self.own, self.system]), mock.patch.object(make_church, "CHURCH", json.loads(json.dumps(make_church.CHURCH)))):
            p.start()
            self.addCleanup(p.stop)

    def put(self, folder, names):
        for n in names:
            open(os.path.join(folder, n), "w").close()

    def test_a_new_look_reaches_a_laptop_that_already_has_the_folder(self):
        self.put(self.own, self.fonts)
        self.m.keep_up()
        self.assertEqual(Church(self.out).styles["nifemi"][1], 38)
        stamp = os.path.getmtime(os.path.join(self.out, "church.json"))
        self.m.keep_up()                                         # nothing changed: nothing is written
        self.assertEqual(os.path.getmtime(os.path.join(self.out, "church.json")), stamp)
        self.m.CHURCH["captions"]["styles"]["nifemi"]["cap"] = 44          # as a new version of the studio would bring
        self.m.keep_up()
        self.assertEqual(Church(self.out).styles["nifemi"][1], 44)
        with open(os.path.join(self.m.BRAND, "colors.css"), "w") as f:     # and a new colour in the design system
            f.write(":root { --forge-orange: #ff7e28; --gold: #112233; --cream: #f6ead8; --char: #1a0f0a; --smoke: #0d0806; }")
        self.m.keep_up()
        self.assertEqual(Church(self.out).colours["gold"], (17, 34, 51))

    def test_a_folder_kept_by_hand_is_never_written_over(self):
        self.put(self.own, self.fonts)
        self.m.keep_up()
        path = os.path.join(self.out, "church.json")
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
        del d["made_from"]
        d["speaker"] = "Pastor Ada Obi"
        with open(path, "w", encoding="utf-8") as f:
            json.dump(d, f)
        self.m.CHURCH["captions"]["styles"]["nifemi"]["cap"] = 44
        self.m.keep_up()
        c = Church(self.out)
        self.assertEqual((c.speaker, c.styles["nifemi"][1]), ("Pastor Ada Obi", 38))

    def test_fonts_installed_on_the_computer_are_found_and_a_missing_one_is_named(self):
        self.put(self.system, self.fonts[1:])                    # installed on the computer, none beside the studio, one nowhere
        self.m.keep_up()
        c = Church(self.out, check=False)                        # the folder is made all the same, so the studio can say what is missing
        have = sorted(os.listdir(os.path.join(self.out, "fonts")))
        self.assertEqual(have, sorted(self.fonts[1:] + ["used.woff2"]))       # and only the web font the styling asks for
        named = {os.path.basename(v[0]) for v in (*c.fonts.values(), *c.styles.values()) if not os.path.exists(v[0])}
        self.assertEqual(named, {self.fonts[0]})
        self.put(self.own, self.fonts[:1])                       # it arrives later: the folder takes it in
        self.m.keep_up()
        Church(self.out)


    def test_a_laptop_given_only_the_folder_still_takes_a_new_version(self):
        """The church laptop: the finished folder from the zip, and no design system to make it from."""
        self.put(self.own, self.fonts)
        self.m.keep_up()
        shutil.rmtree(self.m.BRAND)
        path = os.path.join(self.out, "church.json")
        stamp = os.path.getmtime(path)
        self.m.keep_up()                                         # nothing new: nothing is written
        self.assertEqual(os.path.getmtime(path), stamp)
        self.m.CHURCH["captions"]["styles"]["nifemi"]["cap"] = 44
        self.m.CHURCH["speaker"] = "Revivalist O. Dahunsi"
        self.m.keep_up()
        c = Church(self.out)                                     # whole: the logo, rules, styling and fonts are still there
        self.assertEqual((c.styles["nifemi"][1], c.speaker, c.colours["gold"]), (44, "Revivalist O. Dahunsi", (242, 181, 68)))
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
        del d["made_from"]                                       # and one kept by hand is still left alone
        with open(path, "w", encoding="utf-8") as f:
            json.dump(d, f)
        self.m.CHURCH["captions"]["styles"]["nifemi"]["cap"] = 50
        self.m.keep_up()
        self.assertEqual(Church(self.out).styles["nifemi"][1], 44)


class Starter(unittest.TestCase):
    """A fresh copy of the studio starts from a whole folder that names no church, and it becomes that copy's own."""

    def test_the_starter_is_whole_and_names_nobody(self):
        c = Church(os.path.join(PROJECT, "church-starter"))
        self.assertEqual(set(c.styles), {"nifemi", "cci", "forge"})           # every style the studio lets a clip pick
        said = ""
        for name in ("church.json", "clip-rules.md", "studio.css"):
            with open(os.path.join(c.folder, name), encoding="utf-8") as f:
                said += f.read()
        for word in ("Forge International", "Dahunsi", "Badagry", "Champion", "Tusker", "yellowtail"):
            self.assertNotIn(word, said)
        with open(c.rules, encoding="utf-8") as f:
            self.assertIn("four gates", f.read().split("\n## 3.")[1].split("\n## 4.")[0])   # the part Claude is given

    def test_a_fresh_copy_begins_from_it_and_keeps_its_own_changes(self):
        import church
        box = tempfile.mkdtemp(prefix="church-start-")
        self.addCleanup(shutil.rmtree, box, True)
        shutil.copytree(os.path.join(PROJECT, "church-starter"), os.path.join(box, "church-starter"))
        env = {k: v for k, v in os.environ.items() if k != "FORGE_CLIPS_CHURCH"}
        with mock.patch.object(church, "PROJECT", box), mock.patch.dict(os.environ, env, clear=True):
            church.start()
            self.assertEqual(Church().name, "Your Church")
            path = os.path.join(box, "church", "church.json")
            with open(path, encoding="utf-8") as f:
                d = json.load(f)
            d["name"] = "Grace Chapel"
            with open(path, "w", encoding="utf-8") as f:
                json.dump(d, f)
            church.start()                                       # it is theirs now: never put back
            self.assertEqual(Church().name, "Grace Chapel")


class Screens(Folder):
    """The studio's pages take their logo, styling, fonts and name from the folder, at addresses that do not depend on its file names."""

    def test_another_church_is_what_the_pages_get(self):
        self.write()
        with open(os.path.join(self.box, "logo.png"), "wb") as f:
            f.write(b"grace-logo")
        with socket.socket() as k:
            k.bind(("127.0.0.1", 0))
            port = k.getsockname()[1]
        env = {**os.environ, "FORGE_CLIPS_CHURCH": self.box, "PORT": str(port), **{"FORGE_CLIPS_" + n: os.path.join(self.box, n.lower()) for n in ("MESSAGES", "KEPT", "BACKUPS", "SAVED")}}
        srv = subprocess.Popen([sys.executable, os.path.join(PROJECT, "studio", "server.py")], env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        self.addCleanup(srv.wait)
        self.addCleanup(srv.kill)

        def get(path):
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{port}{path}", timeout=5) as r:
                    return r.status, r.read()
            except urllib.error.HTTPError as e:
                return e.code, b""
        for _ in range(100):
            try:
                get("/api/ping")
                break
            except OSError:
                time.sleep(0.2)
        self.assertEqual(get("/church/logo.png"), (200, b"grace-logo"))
        self.assertEqual([get(p)[0] for p in ("/church/studio.css", "/church/mark.png", "/church/mark-dark.png", "/church/caption/plain", "/church/fonts/a.ttf")], [200] * 5)
        self.assertEqual([get(p)[0] for p in ("/church/church.json", "/church/fonts/%2e%2e/church.json", "/church/caption/loud", "/brand/colors.css")], [404] * 4)
        home = json.loads(get("/api/home")[1])
        self.assertEqual((home["church"]["name"], home["church"]["short"], home["speaker"], home["words"]), ("Grace Chapel", "Grace", "Pastor Ada Obi", ["Obi"]))

        def post(what, body):
            r = urllib.request.Request(f"http://127.0.0.1:{port}/api/{what}", json.dumps(body).encode(), {"Content-Type": "application/json"})
            try:
                with urllib.request.urlopen(r, timeout=5) as a:
                    return a.status, json.loads(a.read())
            except urllib.error.HTTPError as e:
                return e.code, json.loads(e.read())
        # the church changes its own words and a colour from the page, and the page has them at once, with no restart
        self.assertEqual(post("church", {"name": "  Grace  Chapel Ibadan ", "short": "Grace", "speaker": "Pastor Bola Ade", "place": "Ibadan, Nigeria", "colours": {"blue": "#AA3300"}})[0], 200)
        home = json.loads(get("/api/home")[1])
        self.assertEqual((home["church"]["name"], home["church"]["place"], home["church"]["colours"]["blue"], home["speaker"]), ("Grace Chapel Ibadan", "Ibadan, Nigeria", "#aa3300", "Pastor Bola Ade"))
        self.assertEqual(Church(self.box).colours["blue"], (170, 51, 0))                       # and the next cut reads the same file
        code, said = post("church", {"name": "", "short": "Grace", "speaker": "Pastor Bola Ade"})
        self.assertEqual((code, said["error"]), (409, "Write the church’s name."))
        self.assertEqual(post("church", {"colours": {"blue": "red"}})[0], 409)
        self.assertEqual(json.loads(get("/api/home")[1])["church"]["name"], "Grace Chapel Ibadan")   # a refused change leaves everything as it was


class Own(Folder):
    """What the studio may change in a church folder, and what it may not."""

    def test_a_starter_becomes_the_churchs_own_and_a_logo_is_taken_in(self):
        import church
        self.write(starter=True)
        self.assertTrue(Church(self.box).starter)
        logo = os.path.join(self.box, "ours.PNG")
        with open(logo, "wb") as f:
            f.write(b"our-logo")
        church.change(self.box, name="Grace Chapel", logo=logo)
        c = Church(self.box)
        self.assertEqual((c.starter, os.path.basename(c.logo)), (False, "logo-own.png"))
        with open(c.logo, "rb") as f:
            self.assertEqual(f.read(), b"our-logo")
        with self.assertRaisesRegex(Wrong, "PNG or WebP"):
            church.change(self.box, logo=os.path.join(self.box, "photo.jpg"))
        with self.assertRaisesRegex(Wrong, "not changed here"):
            church.change(self.box, files="x")

    def test_a_look_from_a_design_system_is_not_changed_in_the_studio(self):
        import church
        self.write(made_from="abc")
        self.assertTrue(Church(self.box).made)
        with self.assertRaisesRegex(Wrong, "design system"):
            church.change(self.box, name="Other")
        self.assertEqual(Church(self.box).name, "Grace Chapel")


@unittest.skipUnless(os.path.exists(os.path.join(PROJECT, "church", "church.json")), "the Forge's folder is only on a laptop that was set up")
class Forge(unittest.TestCase):
    def test_the_forge_look_has_not_moved(self):
        """These are the numbers the Forge's clips were made with before the folder existed. Change one on purpose, never by accident."""
        c = Church(os.path.join(PROJECT, "church"))
        self.assertEqual((c.name, c.speaker, c.place), ("The Forge International", "Revivalist Oluwanifemi Dahunsi", "Badagry, Nigeria"))
        self.assertEqual([c.colours[k] for k in ("cream", "gold", "char", "orange", "smoke", "white", "box", "blue")],
                         [(246, 234, 216), (242, 181, 68), (26, 15, 10), (255, 126, 40), (13, 8, 6), (255, 255, 255), (38, 40, 68), (45, 115, 225)])
        self.assertEqual(c.style, "nifemi")
        self.assertEqual({k: (os.path.basename(v[0]),) + v[1:] for k, v in c.styles.items()},
                         {"nifemi": ("Montserrat-Black.ttf", 38, 0.01, 2), "cci": ("Champion-HTF-Welterweight.otf", 56, 0.05, 3), "forge": ("Champion-HTF-Welterweight.otf", 56, 0.05, 3)})
        self.assertEqual({k: (os.path.basename(v[0]),) + v[1:] for k, v in c.fonts.items()},
                         {"cover": ("TuskerGrotesk-5800Super.ttf", 210, 0), "title": ("Montserrat-Black.ttf", 28, 0.06), "name": ("Montserrat-SemiBold.ttf", 21, 0.03)})
        self.assertEqual(c.words, ["Dahunsi", "Oluwanifemi", "Aradagun", "Badagry", "Honeyland", "LASU"])


if __name__ == "__main__":
    unittest.main()
