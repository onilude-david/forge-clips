"""What the studio promises the media team, tested without touching their messages.

    python -m unittest discover tests            about a minute, on a folder of its own
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
import zipfile
from pathlib import Path
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
PROJECT = os.path.dirname(HERE)
BOX = tempfile.mkdtemp(prefix="forge-clips-test-")
os.environ.update(FORGE_CLIPS_MESSAGES=os.path.join(BOX, "messages"), FORGE_CLIPS_KEPT=os.path.join(BOX, "kept"),
                  FORGE_CLIPS_BACKUPS=os.path.join(BOX, "backups"), FORGE_CLIPS_SAVED=os.path.join(BOX, "saved"))
sys.path[:0] = [os.path.join(PROJECT, "studio"), os.path.join(PROJECT, "scripts")]
import common  # noqa: E402
import cut  # noqa: E402
import desk  # noqa: E402
import keep  # noqa: E402
import suggest  # noqa: E402

SAID = "I am telling you today that God is faithful. He will never leave you. So rise and pray with me now. Nobody can stop what He has started in your life."


def tearDownModule():
    shutil.rmtree(BOX, ignore_errors=True)


class Studio(unittest.TestCase):
    def setUp(self):
        shutil.rmtree(BOX, ignore_errors=True)
        os.makedirs(common.MESSAGES)
        desk.queue.clear(), desk.failed.clear(), desk.seen.clear(), desk.warm.clear()
        self.n = "2026-01-04-test"
        words, t = [], 0.0
        for w in SAID.split():
            words.append({"w": w, "s": round(t, 2), "e": round(t + 0.35, 2), "p": 0.95})
            t += 1.4 if w.endswith(".") else 0.4
        self.words = words
        self.video = os.path.join(BOX, "recording.mp4")
        Path(self.video).write_bytes(b"0" * 5000)
        common.save(desk.at(self.n, "words.json"), words)
        common.save(desk.at(self.n, "message.json"), {"title": "Faithful", "speaker": "A Preacher", "source": self.video, "length": t + 2, "fps": 30, "size": [1920, 1080], "to": t, "from": 0, "added": 1})
        common.save(desk.at(self.n, "clips.json"), {})
        self.key = desk.add_clip(self.n, 0, len(words) - 1)["id"]

    def clip(self):
        return common.load(desk.at(self.n, "clips.json"))[self.key]

    def cut_it(self, draft=False):
        """As if cut.py had run."""
        desk.add_job(self.n, "cut", self.key, draft)
        j = desk.queue[0]
        desk.command(j)
        os.makedirs(desk.at(self.n, "out"), exist_ok=True)
        film = desk.at(self.n, "out", self.key + ".mp4")
        Path(film).write_bytes(b"1" * 3000)
        common.save(desk.at(self.n, "out", self.key + ".report.json"), {"file": film, "draft": draft, "fix": [], "look": []})
        desk.finished(j)
        desk.queue.clear()

    def state(self):
        return desk.state(self.n, self.key, self.clip())[0]

    # ---------- nothing is lost ----------
    def test_damaged_file_comes_back_from_the_spare(self):
        path = desk.at(self.n, "clips.json")
        desk.edit(self.n, self.key, {"title": "First name"})
        desk.edit(self.n, self.key, {"title": "Second name"})
        Path(path).write_text('{"half": ')
        self.assertEqual(desk.read(path)[self.key]["title"], "First name")

    def test_damaged_file_without_a_spare_is_never_overwritten(self):
        path = desk.at(self.n, "clips.json")
        for p in (path, path + ".bak"):
            Path(p).write_text("xx")
        with self.assertRaises(desk.No):
            desk.edit(self.n, self.key, {"title": "New"})
        with self.assertRaises(desk.No):
            desk.change(self.n, self.key, day="2026-01-05")
        self.assertEqual(Path(path).read_text(), "xx")

    def test_one_damaged_message_does_not_close_the_others(self):
        common.save(desk.at("2026-01-05-other", "message.json"), {"title": "Other", "added": 2})
        for p in ("message.json", "message.json.bak"):
            Path(desk.at("2026-01-05-other", p)).write_text("{")
        home = {m["name"]: m for m in desk.home()["messages"]}
        self.assertTrue(home["2026-01-05-other"]["broken"])
        self.assertEqual(len(home[self.n]["clips"]), 1)

    def test_a_failed_save_leaves_the_old_file(self):
        path = desk.at(self.n, "clips.json")
        before = Path(path).read_text(encoding="utf-8")
        with mock.patch("common.json.dump", side_effect=OSError("disk full")), self.assertRaises(OSError):
            common.save(path, {"a": 1})
        self.assertEqual(Path(path).read_text(encoding="utf-8"), before)
        self.assertFalse([f for f in os.listdir(desk.at(self.n)) if f.endswith(".tmp")])

    def test_daily_copy(self):
        made = keep.back_up(common.MESSAGES, desk.SETTINGS, desk.BACKUPS)
        with zipfile.ZipFile(made) as z:
            self.assertIn(self.key, json.loads(z.read(f"messages/{self.n}/clips.json")))
            self.assertFalse([n for n in z.namelist() if n.endswith((".mp4", ".bak"))])
        self.assertIsNone(keep.back_up(common.MESSAGES, desk.SETTINGS, desk.BACKUPS))
        for d in range(1, 29):
            for m in (1, 2):
                open(os.path.join(desk.BACKUPS, f"2020-0{m}-{d:02}.zip"), "w").close()
        time.sleep(0.05)
        desk.edit(self.n, self.key, {"title": "Changed"})
        os.utime(desk.at(self.n, "clips.json"), (time.time() + 5,) * 2)
        self.assertTrue(keep.back_up(common.MESSAGES, desk.SETTINGS, desk.BACKUPS))
        self.assertEqual(len(os.listdir(desk.BACKUPS)), keep.KEEP_DAYS)

    # ---------- room ----------
    def test_make_space_removes_only_what_can_be_made_again(self):
        gone = [desk.at(self.n, "work", "copies", "a.mp4"), desk.at(self.n, "work", "b.wav"), desk.at(self.n, "work", "preview", "c.mp4")]
        stay = [desk.at(self.n, "work", "words.raw.json"), desk.at(self.n, "out", "final.mp4"), desk.at(self.n, "source.mov"), self.video, os.path.join(desk.inbox(), "new.mp4")]
        for p in gone + stay[:-2] + stay[-1:]:
            os.makedirs(os.path.dirname(p), exist_ok=True)
            Path(p).write_bytes(b"x" * 1000)
        self.assertEqual(desk.make_space()["won"], 3000)
        self.assertFalse(any(map(os.path.exists, gone)))
        self.assertTrue(all(map(os.path.exists, stay)))

    def test_make_space_leaves_the_message_being_worked_on(self):
        p = desk.at(self.n, "work", "b.wav")
        os.makedirs(os.path.dirname(p), exist_ok=True)
        Path(p).write_bytes(b"x")
        desk.add_job(self.n, "cut", self.key)
        desk.make_space()
        self.assertTrue(os.path.exists(p))

    def test_a_full_disk_is_said_before_the_work_starts(self):
        with mock.patch("keep.free", return_value=1e8), self.assertRaises(desk.No) as e:
            desk.add_job(self.n, "cut", self.key)
        self.assertIn("Make space", str(e.exception))
        self.assertEqual(desk.queue, [])

    # ---------- approval ----------
    def test_approval_is_lost_when_the_clip_changes(self):
        self.assertEqual(self.state(), "new")
        with self.assertRaises(desk.No):
            desk.approve(self.n, self.key)
        self.cut_it()
        self.assertEqual(self.state(), "review")
        with self.assertRaises(desk.No):
            desk.save_out(self.n, self.key)
        desk.approve(self.n, self.key)
        self.assertEqual(self.state(), "approved")
        self.assertTrue(os.path.exists(os.path.join(desk.saved_to(), desk.save_out(self.n, self.key))))
        desk.edit(self.n, self.key, {"drop": [3]})
        self.assertEqual(self.state(), "changed")

    def test_new_sermon_title_sends_cut_clips_back(self):
        self.cut_it()
        desk.approve(self.n, self.key)
        desk.set_line(self.n, "Faithful", "A Preacher")
        self.assertEqual(self.state(), "approved")
        desk.set_line(self.n, "The Faithful God", "A Preacher")
        self.assertEqual(self.state(), "changed")
        self.assertEqual(desk.message(self.n)["sermon"], "The Faithful God")

    def test_approving_a_quick_copy_queues_the_real_one(self):
        self.cut_it(draft=True)
        desk.approve(self.n, self.key)
        self.assertEqual([(j["kind"], j["draft"]) for j in desk.queue], [("cut", False)])

    # ---------- the queue ----------
    def test_the_queue_survives_a_restart(self):
        desk.add_job(self.n, "cut", self.key, True)
        desk.queue.clear()
        desk.pick_up()
        self.assertEqual([(j["clip"], j["draft"]) for j in desk.queue], [(self.key, True)])

    def test_work_stops_when_the_studio_is_killed(self):
        code = ("import sys,subprocess,time;sys.path[:0]=[%r,%r];import keep;t=keep.leash();c,how=keep.below([sys.executable,'-c','import time;time.sleep(60)']);p=subprocess.Popen(c,**how);"
                "t(p);print(p.pid,flush=True);time.sleep(60)") % (os.path.join(PROJECT, "studio"), os.path.join(PROJECT, "scripts"))
        s = subprocess.Popen([sys.executable, "-c", code], stdout=subprocess.PIPE, text=True)
        child = s.stdout.readline().strip()
        self.assertIn(child, self.running(child))
        s.kill(), s.wait(), s.stdout.close()
        self.gone(child)

    def test_stopping_a_job_stops_what_it_started(self):
        code = "import subprocess,sys,time;p=subprocess.Popen([sys.executable,'-c','import time;time.sleep(60)']);print(p.pid,flush=True);time.sleep(60)"
        cmd, how = keep.below([sys.executable, "-c", code])
        p = subprocess.Popen(cmd, stdout=subprocess.PIPE, text=True, **how)
        child = p.stdout.readline().strip()
        self.assertIn(child, self.running(child))
        keep.stop(p)
        p.wait(5), p.stdout.close()
        self.gone(child)
        keep.stop(p)                                             # a second press does no harm

    def gone(self, pid, wait=5):
        end = time.time() + wait
        while pid in self.running(pid) and time.time() < end:
            time.sleep(0.2)
        self.assertNotIn(pid, self.running(pid))

    def running(self, pid):
        if os.name == "nt":
            return subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/NH"], capture_output=True, text=True).stdout
        said = subprocess.run(["ps", "-o", "pid=,stat=", "-p", pid], capture_output=True, text=True).stdout
        return "" if " Z" in said else said                      # stopped, and only waiting to be counted

    # ---------- on a Mac ----------
    def test_a_message_from_another_computer_still_plays(self):
        self.cut_it()
        self.assertTrue(desk.message(self.n)["clips"][0]["final"])
        rep = desk.at(self.n, "out", self.key + ".report.json")
        common.save(rep, {**common.load(rep), "file": "C:\\Users\\gone\\The Forge\\out\\" + self.key + ".mp4"})
        desk.seen.clear()
        self.assertIn(f"/out/{self.key}.mp4?", desk.message(self.n)["clips"][0]["video"])
        desk.note(self.n, source="C:\\Users\\gone\\Downloads\\IMG_1.MOV")
        self.assertIn("gone", desk.note(self.n)["source"])
        Path(desk.at(self.n, "IMG_1.MOV")).write_bytes(b"0")     # the recording, brought along in the message's own folder
        self.assertEqual(desk.note(self.n)["source"], desk.at(self.n, "IMG_1.MOV"))

    def test_a_mac_is_told_the_right_things(self):
        code = ("import sys;sys.platform='darwin';sys.path[:0]=[%r,%r];import common,doctor,desk,choose;"
                "print(common.FONTS[1:],common.os.environ['PATH'].split(common.os.pathsep)[0],doctor.SETUP+doctor.PLUS,desk.saved_to(),choose.mac('T','mp4 mov')[-1],sep='\\n')") % (os.path.join(PROJECT, "studio"), os.path.join(PROJECT, "scripts"))
        env = {k: v for k, v in os.environ.items() if k != "FORGE_CLIPS_SAVED"}
        r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, env=env)
        self.assertEqual(r.returncode, 0, r.stderr)
        fonts, first, setup, saved, ask = r.stdout.splitlines()
        self.assertIn("Library/Fonts", fonts)
        self.assertEqual(first, "/opt/homebrew/opt/ffmpeg-full/bin")           # the full ffmpeg before any smaller one
        self.assertEqual(setup, "Run: bash setup.sh --")
        self.assertIn("Movies", saved)
        self.assertEqual(ask, 'POSIX path of (choose file with prompt "T" of type {"mp4", "mov"})')

    def test_a_mac_stays_awake_only_while_it_works(self):
        cup = mock.Mock(**{"poll.return_value": None})
        with mock.patch.object(keep, "os", mock.Mock(**{"name": "posix", "getpid.return_value": 7})), mock.patch.object(keep.sys, "platform", "darwin"), \
                mock.patch.object(keep.subprocess, "Popen", return_value=cup) as start:
            keep.awake(True), keep.awake(True)
            start.assert_called_once_with(["caffeinate", "-dis", "-w", "7"])
            keep.awake(False), keep.awake(False)
            cup.terminate.assert_called_once()

    # ---------- choosing moments ----------
    def test_claude_missing_or_slow_falls_back_to_sound(self):
        with mock.patch("suggest.shutil.which", return_value="claude"), mock.patch("suggest.subprocess.run", side_effect=subprocess.TimeoutExpired("claude", 900)):
            self.assertIsNone(suggest.ask("s", "t", {}))

    def test_longer_excerpts_are_kept_and_words_are_his(self):
        words = [{"w": w, "s": n * 0.5, "e": n * 0.5 + 0.4, "p": 1} for n, w in enumerate((SAID + " ") .split() * 12)]
        lines = [[a, min(a + 11, len(words) - 1), 0, 0] for a in range(0, len(words), 12)]
        base = {"headline": "God is faithful", "gold": ["faithful"], "reference": "John 3:16", "why": "w", "care": "", "passes_all_four_gates": True, "misheard": [],
                "post": {p: "" for p in desk.PLACES}, "hook": 25, "weight": 20, "fire": 15, "use": 10, "share": 5}
        got = {"clips": [{**base, "first": 0, "last": 24, "title": "Words he never said"}]}
        with mock.patch("suggest.ask", return_value=got):
            (title, head, gold, ranges), more = suggest.by_claude(words, lines, {"title": "T"}, "")[0]
        self.assertGreater(words[ranges[0][1]]["e"], 120)
        self.assertNotIn("never said", title)
        self.assertEqual(head, "God is faithful")
        self.assertEqual((more["scripture"], more["maybe"]), ([], "John 3:16"))

    def test_a_stream_still_live_is_refused_and_a_finished_one_opens(self):
        def says(status):
            return mock.Mock(stdout=json.dumps({"title": "Sunday", "duration": None if status == "is_live" else 5400, "height": 1080, "live_status": status}))
        link = "https://www.youtube.com/watch?v=x"
        with mock.patch.object(desk.subprocess, "run", return_value=says("is_live")), self.assertRaisesRegex(desk.No, "not finished"):
            desk.look_up(link)
        with mock.patch.object(desk.subprocess, "run", return_value=says("was_live")):
            self.assertEqual(desk.look_up(link)["seconds"], 5400)

    def test_bad_changes_are_refused(self):
        for bad in ({"drop": [999]}, {"gold": ["1"]}, {"drop": list(range(len(self.words)))}):
            with self.assertRaises(desk.No):
                desk.edit(self.n, self.key, bad)

    # ---------- the picture ----------
    def test_captions_fit_and_the_low_line_stands(self):
        g = [{"words": [{"text": t, "gold": False} for t in ("RIGHTEOUSNESS", "EVERLASTING")]}]
        self.assertLessEqual(cut.draw_captions(g)[0]["img"].shape[1] - 88, 800)
        blank, full = cut.standing_layer("", ""), cut.standing_layer("A long sermon title that would run off the side of a phone", "Revivalist Oluwanifemi Dahunsi")
        self.assertGreater(abs(full.astype(int) - blank).max(), 100)
        self.assertEqual(abs(full[1440:1600, :100].astype(int) - blank[1440:1600, :100]).max() // 3, 0)         # 1 or 2 of 255 is only rounding


if __name__ == "__main__":
    unittest.main()
