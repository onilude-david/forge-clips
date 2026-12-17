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

import cv2
import numpy as np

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
import record  # noqa: E402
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
                "print(common.COVER_FONT,common.os.environ['PATH'].split(common.os.pathsep)[0],doctor.SETUP+doctor.PLUS,desk.saved_to(),choose.mac('T','mp4 mov')[-1],sep='\\n')") % (os.path.join(PROJECT, "studio"), os.path.join(PROJECT, "scripts"))
        env = {k: v for k, v in os.environ.items() if k != "FORGE_CLIPS_SAVED"}
        r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, env=env)
        self.assertEqual(r.returncode, 0, r.stderr)
        fonts, first, setup, saved, ask = r.stdout.splitlines()
        self.assertIn(os.path.join("church", "fonts"), fonts)                  # a font comes from the church folder, on a Mac as on Windows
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

    def test_a_live_stream_is_recorded_and_a_finished_one_is_fetched_in_part(self):
        def says(status):
            return mock.Mock(stderr="", stdout=json.dumps({"title": "Sunday", "duration": None if status == "is_live" else 5400, "height": 1080, "tbr": 2000, "live_status": status}))
        link = "https://www.youtube.com/watch?v=x"
        with mock.patch.object(desk.subprocess, "run", return_value=says("is_live")), mock.patch.object(desk.stream, "how_far_back", return_value=(1800, {"height": 720, "rate": 3e5})):
            self.assertTrue(desk.look_up(link)["live"])
        with mock.patch.object(desk, "add_job") as job:
            n = desk.add_message({"title": "Live one", "link": link, "back": 45})
            self.assertEqual((job.call_args[0][1], desk.note(n)["live"]), ("record", {"back": 30}))     # no further back than there is
        with mock.patch.object(desk.subprocess, "run", return_value=says("was_live")):
            self.assertEqual(desk.look_up(link)["seconds"], 5400)
        with mock.patch.object(desk, "add_job") as job:
            n = desk.add_message({"title": "Finished one", "link": link, "from": "1:00:00", "to": "2:00:00"})
            i = desk.note(n)
            self.assertEqual((job.call_args[0][1], i["part"], i["start"], i["stop"]), ("fetch", [3600, 5400], None, None))
            self.assertRaises(desk.No, desk.add_message, {"title": "Too late", "link": link, "from": "1:40:00"})
        with mock.patch.object(desk.subprocess, "run", return_value=says("post_live")), self.assertRaisesRegex(desk.No, "still saving"):
            desk.look_up(link)

    def test_a_recording_runs_beside_the_queue_and_finish_marks_it(self):
        self.assertRaises(desk.No, desk.finish, self.n)
        desk.queue.append({"message": self.n, "kind": "record", "clip": None, "draft": False, "proc": None, "log": "", "stop": False})
        desk.add_job(self.n, "cut", self.key)
        self.assertEqual(desk.progress(desk.queue[1])["waiting"], 1)                                  # only itself is in the line
        self.assertEqual(desk.progress(desk.queue[0])["kind"], "record")
        desk.finish(self.n)
        mark = Path(desk.at(self.n, "recording", "finish"))
        self.assertEqual(mark.read_text(), "soon")
        desk.finish(self.n)
        self.assertEqual(mark.read_text(), "now")

    def test_a_camera_change_is_found_and_a_swinging_camera_is_not(self):
        rnd = np.random.default_rng(4)
        def room(tint):                                          # a long wall the camera can pass over
            w = cv2.GaussianBlur(rnd.integers(0, 255, (36, 400), np.uint8), (0, 0), 2.5).astype(float)
            return ((w - w.min()) / np.ptp(w))[..., None] * tint
        hall, stage = room(np.array([230, 190, 120])), room(np.array([40, 70, 250]))
        def look(wall, x):
            m = np.array([[1, 0, -x], [0, 1, 0]], float)         # a little of a point at a time, as a real camera moves
            p = cv2.warpAffine(wall, m, (64, 36), flags=cv2.INTER_LINEAR)
            p[30:] = (20, 160, 160)                              # a banner that never leaves the screen
            return p
        a, b = [look(hall, 10 + i * 0.1) for i in range(60)], [look(stage, 50 + i * 0.1) for i in range(60)]
        film = lambda frames: np.array(frames).astype(np.uint8)      # noqa: E731
        self.assertEqual(common.camera_changes(film(a + b), 30), [60])
        fade = [p * (1 - t) + q * t for p, q, t in zip(a[-15:], b[:15], np.linspace(0, 1, 15))]
        got = common.camera_changes(film(a[:-15] + fade + b[15:]), 30)
        self.assertEqual(len(got), 1)
        self.assertAlmostEqual(got[0], 52, delta=3)
        for speed in (0.1, 1, 3):
            self.assertEqual(common.camera_changes(film([look(hall, i * speed) for i in range(100)]), 30), [], speed)
        flash = a[:30] + [np.full((36, 64, 3), 250.0)] + a[31:]
        self.assertEqual(common.camera_changes(film(flash), 30), [])

    def test_shots_change_where_the_stream_does_and_never_across_it(self):
        f = common.Faces.__new__(common.Faces)
        f.w, f.h, f.cuts = 1280, 720, [2.0, 4.0]
        him, them = [0.0] * 39 + [1.0], [1.0] + [0.0] * 39
        one = [[900.0, 200.0, 150.0, 0.9, him]]
        crowd = [[100.0 * k, 400.0, 40.0, 0.9, them] for k in range(1, 12)]
        f.track = f._follow([one] * 10 + [crowd] * 10 + [one] * 10)
        self.assertEqual(list(f.away), [False, True, False])
        self.assertAlmostEqual(float(f.at(1.99)[0]), 900)                                             # right up to the change, not sliding towards it
        self.assertAlmostEqual(float(f.at(2.01)[0]), 640)
        two = [[[300.0, 300.0, 90.0, 0.9, them]], [[900.0, 320.0, 90.0, 0.9, them]]] * 5                # two listeners, seen in turn: the picture may not swing between them
        t = f._follow([one] * 10 + two + [one] * 10)
        self.assertEqual(float(np.ptp(t[10:20, 0])), 0)
        f.track = f._follow([one] * 10 + [crowd] * 10 + [one] * 10)
        piece = {"mp4": "x", "src": 0.0, "f0": 0, "f1": 180, "at": 0, "until": 6}
        shots = [{"f0": 0, "f1": 66, "size": "medium"}, {"f0": 66, "f1": 180, "size": "medium"}]       # ours would change 6 frames after the stream did
        got = cut.keep_cuts(shots, [piece], {"x": f}, 30)
        self.assertEqual([(s["f0"], s["f1"], s["size"]) for s in got], [(0, 60, "medium"), (60, 120, "wide"), (120, 180, "medium")])
        f.cuts = []
        f.track = f._follow([one] * 30)
        self.assertEqual(cut.keep_cuts(shots, [piece], {"x": f}, 30), shots)                       # one camera: nothing changes

    def test_a_recording_that_went_smaller_midway_is_still_one_video(self):
        t = record.Tape(os.path.join(BOX, "tape2"))
        for n, (w, h) in enumerate(((1280, 720), (854, 480), (640, 360))):                            # YouTube's own sizes are not quite one shape
            v, s = os.path.join(BOX, f"{n}.ts"), os.path.join(BOX, f"{n}.aac")
            common.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"testsrc=s={w}x{h}:r=30:d=2", "-f", "lavfi", "-i", "sine=d=2:r=44100",
                        "-map", "0:v", "-c:v", "libx264", "-pix_fmt", "yuv420p", v, "-map", "1:a", "-c:a", "aac", s])
            t.size(h)
            t.add(10 + n, Path(v).read_bytes(), Path(s).read_bytes(), 2)
        self.assertEqual(len(t.s["parts"]), 3)
        out = os.path.join(BOX, "whole.mkv")
        t.join(out)
        i = common.probe(out)
        self.assertEqual((i["w"], i["h"]), (1280, 720))
        self.assertAlmostEqual(i["dur"], 6, delta=0.3)

    def test_a_lost_encoder_says_why_and_the_cut_is_tried_once_more(self):
        log = os.path.join(BOX, "encoder.log")
        w = common.Writer(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", "64x64", "-i", "-", os.path.join(BOX, "no such folder", "x.mp4")], log)
        with self.assertRaisesRegex(common.Lost, "No such file"):
            for _ in range(4000):
                w.write(bytes(64 * 64 * 3))
            w.close()
        w = common.Writer([sys.executable, "-c", "import os,sys; sys.stdin.buffer.read(9); os._exit(3)"], log)
        with self.assertRaisesRegex(common.Lost, "lack of memory"):
            for _ in range(4000):
                w.write(bytes(64 * 64 * 3))
            w.close()
        with mock.patch.object(cut.time, "sleep"):
            go = mock.Mock(side_effect=[common.Lost("gone"), "made"])
            self.assertEqual(cut.twice(go), "made")
            full = mock.Mock(side_effect=common.Lost("No space left on device"))
            self.assertRaises(common.Lost, cut.twice, full)
            self.assertEqual(full.call_count, 1)

    def test_a_refusal_by_youtube_is_not_blamed_on_the_link(self):
        no = mock.Mock(stdout="null", stderr="ERROR: [youtube] abc: Sign in to confirm you\u2019re not a bot.")
        with mock.patch.object(desk.subprocess, "run", return_value=no), self.assertRaisesRegex(desk.No, "Nothing is wrong with the link"):
            desk.look_up("https://www.youtube.com/watch?v=abc")
        self.assertFalse(desk.stream.refused("Private video. Sign in if you've been granted access"))

    def test_the_natural_look_keeps_every_colours_own_shade(self):
        skin, wall = (150, 96, 66), (214, 52, 44)                # red, green, blue
        frame = np.zeros((200, 200, 3), np.uint8)
        frame[:100], frame[100:] = skin[::-1], wall[::-1]
        frame[:, :20] = 8
        f = mock.Mock(w=200, h=200, sees=lambda t: True, at=lambda t: (110, 50, 60))
        with mock.patch.object(cut, "read_frames", return_value=[frame]):
            table, about = cut.grade_table([{"mp4": "x", "src": 0}], {"x": f})
        self.assertEqual(about["look"], "natural")
        for was in (skin, wall):
            now = cut.grade(np.full((4, 4, 3), was[::-1], np.uint8), table)[0, 0][::-1].astype(float)
            hue, colour = (lambda c: (c[1] - c[2]) / (c[0] - c[2])), (lambda c: (max(c) - min(c)) / max(c))
            self.assertAlmostEqual(hue(now), hue(was), delta=0.04)
            self.assertLess(colour(now), colour(was) * 1.06)
        lit = cut.relight(np.full((4, 4, 3), skin[::-1], np.uint8), 1.3)[0, 0][::-1].astype(float)
        self.assertAlmostEqual(lit[0] / lit[1], skin[0] / skin[1], delta=0.04)

    def test_a_tape_starts_a_new_part_where_the_stream_jumped(self):
        def film(t):                                             # one packet of a piece, with its time inside
            p = int(t * 90000)
            head = bytes([0x47, 0x40, 0, 0x10, 0, 0, 1, 0xE0, 0, 0, 0x80, 0x80, 5, 0x21 | p >> 29 & 0xE, p >> 22 & 255, 1 | p >> 14 & 0xFE, p >> 7 & 255, 1 | p << 1 & 0xFE])
            return head + bytes(188 - len(head))
        self.assertEqual(record.stream.film_clock(film(6713.5)), int(6713.5 * 90000))
        t = record.Tape(os.path.join(BOX, "tape"))
        for seq, at in ((7, 100), (8, 105), (10, 115), (11, 300)):                                   # 9 was lost, and at 11 the church restarted the stream
            t.add(seq, film(at), None, 5)
        self.assertEqual([(p["n"], p["long"]) for p in t.s["parts"]], [(1, 10), (2, 5), (3, 5)])
        with open(t.path(t.s["parts"][-1], "v"), "ab") as f:
            f.write(b"half a piece")                             # the power went while it was written
        again = record.Tape(t.folder)
        self.assertEqual((again.seconds(), os.path.getsize(t.path(again.s["parts"][-1], "v"))), (20, 188))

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
        self.assertEqual(abs(full[1600:].astype(int) - blank[1600:]).max(), 0)                                  # Instagram's own words and buttons go there
        self.assertEqual(abs(full[1440:1600, :100].astype(int) - blank[1440:1600, :100]).max() // 3, 0)         # 1 or 2 of 255 is only rounding

    def test_each_caption_style(self):
        said = [{"i": i, "w": w, "s": i * 0.3, "e": i * 0.3 + 0.25} for i, w in enumerate("he is able to keep you".split())]
        for style, most, pictures in (("nifemi", 2, 2), ("cci", 3, 1), ("forge", 3, 1)):
            groups = cut.draw_captions(cut.group_captions(said, {"caption_style": style}), style)
            self.assertEqual([w["text"] for g in groups for w in g["words"]], "HE IS ABLE TO KEEP YOU".split())
            self.assertEqual(max(len(g["words"]) for g in groups), most)
            self.assertEqual(max(len(g["imgs"]) for g in groups), pictures)
        self.assertEqual(cut.style_of({"caption_style": "gone"}), cut.STYLE)
        c = dict(desk.view(self.n, self.key))
        same = desk.mark({**c, "caption_style": "nifemi"})
        self.assertEqual(desk.mark({**c, "caption_style": None}), same)                                         # clips cut before there was a choice stay as they are
        self.assertNotEqual(desk.mark({**c, "caption_style": "cci"}), same)
        desk.edit(self.n, self.key, {"caption_style": "cci"})
        self.assertEqual(desk.view(self.n, self.key)["caption_style"], "cci")


if __name__ == "__main__":
    unittest.main()
