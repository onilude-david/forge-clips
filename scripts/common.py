"""Shared pieces for the Forge clip scripts: paths, ffmpeg helpers, the working copy and the face track."""
import hashlib
import json
import os
import shutil
import subprocess
import tempfile
import sys
import threading
import time

import cv2
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
PROJECT = os.path.dirname(HERE)
MESSAGES = os.environ.get("FORGE_CLIPS_MESSAGES") or os.path.join(PROJECT, "messages")         # another folder for the tests
BRAND = os.path.normpath(os.path.join(PROJECT, "..", "..", "design-systems", "the-forge"))
LOGO = os.path.join(BRAND, "assets", "logo", "forge-lockup-white.png")
MAC = sys.platform == "darwin"
if MAC:                                                          # a program opened by a click does not know where Homebrew and Claude live
    for _p in ("/usr/local/bin", os.path.expanduser("~/.local/bin"), "/opt/homebrew/bin", "/opt/homebrew/opt/ffmpeg-full/bin"):
        if _p not in os.environ.get("PATH", "").split(os.pathsep):
            os.environ["PATH"] = _p + os.pathsep + os.environ.get("PATH", "")
# Where a font may be: the studio's own "fonts" folder first (for carrying them to another computer), then where the computer keeps them
FONTS = [os.path.join(PROJECT, "fonts")] + ([os.path.expanduser("~/Library/Fonts"), "/Library/Fonts"] if MAC else [
    os.path.join(os.environ.get("LOCALAPPDATA", ""), "Microsoft", "Windows", "Fonts"), os.path.join(os.environ.get("WINDIR", ""), "Fonts")])


def face(name):
    """The font file itself. When it is nowhere, the first place it should be, so the health check can name it."""
    return next((p for p in (os.path.join(d, name) for d in FONTS) if os.path.exists(p)), os.path.join(FONTS[1], name))


def own_python(name):
    """The Python of a tool that keeps to itself: the voice tool and the word timer."""
    return os.path.join(os.path.expanduser("~"), ".cache", "video-editor", name, *(("Scripts", "python.exe") if os.name == "nt" else ("bin", "python")))


# The caption faces, all from the design system: (file, height of a capital in px, space between letters)
CAPTIONS = {"champion": ("Champion-HTF-Welterweight.otf", 56, 0.05), "montserrat": ("Montserrat-ExtraBold.ttf", 39, 0.01), "tusker": ("TuskerGrotesk-5800Super.ttf", 50, 0.04),
            "nifemi": ("Montserrat-Black.ttf", 38, 0.01)}         # church laptop: as on @nifemidahunsi, white with a blue box on the word being said
# Church laptop, 17 December 2026: his own Instagram caption style (was "champion").
CAPTION_STYLE = os.environ.get("FORGE_CLIPS_CAPTIONS", "nifemi")
WHITE, BOX, BLUE = (255, 255, 255), (38, 40, 68), (45, 115, 225)                     # caption letters, and the dark rounded box behind them
CAPTION_FONT, CAPTION_CAP, CAPTION_AIR = (face(CAPTIONS[CAPTION_STYLE][0]), *CAPTIONS[CAPTION_STYLE][1:])
COVER_FONT = face("TuskerGrotesk-5800Super.ttf")
NAME_FONT = face("Montserrat-SemiBold.ttf")
INFO_FONT = face("Montserrat-Black.ttf")
YUNET = os.path.join(HERE, "models", "face_detection_yunet_2023mar.onnx")

W, H = 1080, 1920
SR = 48000
# design-systems/the-forge/colors.css
CREAM, GOLD, CHAR, ORANGE, SMOKE = (246, 234, 216), (242, 181, 68), (26, 15, 10), (255, 126, 40), (13, 8, 6)


def here(path, *folder):
    """A file written down on another computer, or moved since: the one with the same name in the message's own folder, when there is one."""
    near = os.path.join(*folder, path.replace("\\", "/").rsplit("/", 1)[-1]) if path else path
    return near if path and not os.path.exists(path) and os.path.isfile(near) else path


def die(msg):
    sys.exit(f"STOP: {msg}")


def run(cmd, **kw):
    r = subprocess.run(cmd, capture_output=True, **kw)
    if r.returncode:
        err = r.stderr if isinstance(r.stderr, str) else r.stderr.decode("utf-8", "replace")
        die(f"{cmd[0]} failed:\n{err[-1500:]}")
    return r


class Lost(SystemExit):
    """ffmpeg ended before its work was done, as it does when the laptop runs out of memory. Trying again often works."""

    def __init__(self, why):
        super().__init__(f"STOP: {why}")


class Writer:
    """ffmpeg, fed picture by picture. Keeps what ffmpeg says, so that a stop has a reason."""

    def __init__(self, cmd, log):
        self.log = log
        with open(log, "wb") as f:
            self.p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=f)

    def lost(self):
        code = self.p.wait()
        try:
            self.p.stdin.close()
        except OSError:
            pass
        with open(self.log, encoding="utf-8", errors="replace") as f:
            said = " / ".join(x.strip() for x in f.read().strip().split("\n")[-3:])
        return Lost(f"the video could not be written. {said or f'ffmpeg ended by itself ({code}), most likely for lack of memory. Close other programs and try again.'}")

    def write(self, data):
        try:
            self.p.stdin.write(data)
        except OSError:                                          # it is gone; its own words say why
            raise self.lost() from None

    def close(self):
        try:
            self.p.stdin.close()
        except OSError:
            pass
        if self.p.wait():
            raise self.lost()
        os.remove(self.log)


class Damaged(Exception):
    """A file is there but cannot be read, and neither can its spare copy."""


def _read(path, tries=8):
    for n in range(tries):                                       # a virus scanner or another program can hold a file for a moment
        try:
            with open(path, encoding="utf-8") as f:
                return json.load(f)
        except FileNotFoundError:
            raise
        except (OSError, ValueError):
            if n == tries - 1:
                raise
            time.sleep(0.03)


def load(path):
    """Read one of the studio's files. If a power cut spoiled it, the spare copy from the save before is used."""
    try:
        return _read(path)
    except FileNotFoundError:
        if not os.path.exists(path + ".bak"):
            raise
    except (OSError, ValueError):
        pass
    try:
        data = _read(path + ".bak")
    except (OSError, ValueError):
        raise Damaged(f"{os.path.basename(path)} in “{os.path.basename(os.path.dirname(path))}” is damaged. Nothing was changed. Bring back a copy from the backups folder.") from None
    print(f"{path} could not be read, so the copy from the save before was used", file=sys.stderr, flush=True)
    return data


def save(path, data, spare=True):
    """Write the whole file beside the old one, then swap them, so it is never half written. The last good one stays as .bak."""
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    tmp = f"{path}.{os.getpid()}.{threading.get_ident()}.tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=1)
            f.flush()
            os.fsync(f.fileno())                                 # really on the disk before the old one goes
        if spare and os.path.exists(path):
            try:
                _read(path, 2)
                shutil.copyfile(path, path + ".bak")
            except (OSError, ValueError):
                pass                                             # the old one is spoiled: keep the spare we have
        for n in range(40):                                      # Windows refuses the swap while something reads the file
            try:
                return os.replace(tmp, path)
            except PermissionError:
                if n == 39:
                    raise
                time.sleep(0.03)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


class Live:
    """What the studio page shows while a script runs: work/live.json and a small picture, replaced about once a second."""

    def __init__(self, work, **first):
        self.work, self.state, self.last = work, {"pid": os.getpid(), "started": time.time(), **first}, 0.0
        os.makedirs(work, exist_ok=True)
        self.say()

    def _swap(self, name, data):
        tmp = os.path.join(self.work, name + ".tmp")
        with open(tmp, "wb") as f:
            f.write(data)
        for _ in range(5):                                       # Windows refuses the swap while the page is reading the file
            try:
                os.replace(tmp, os.path.join(self.work, name))
                return
            except PermissionError:
                time.sleep(0.02)

    def say(self, **now):
        self.state.update(now, at=time.time())
        self._swap("live.json", json.dumps(self.state, ensure_ascii=False).encode("utf-8"))

    def due(self, every=0.8):
        return time.time() - self.last >= every

    def picture(self, frame, **now):
        self.last = time.time()
        ok, buf = cv2.imencode(".jpg", cv2.resize(frame, (540, 960), interpolation=cv2.INTER_AREA), [cv2.IMWRITE_JPEG_QUALITY, 82])
        self._swap("live.jpg", buf.tobytes())
        self.say(**now)


def probe(path):
    """Size (after rotation), frame rate, length, transfer and the first audio track ffmpeg can read."""
    info = json.loads(run(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", path]).stdout)
    video = [s for s in info["streams"] if s["codec_type"] == "video" and not s.get("disposition", {}).get("attached_pic")]
    if not video:
        die(f"no video in {path}")
    v = video[0]
    audio = [s["index"] for s in info["streams"] if s["codec_type"] == "audio" and s.get("codec_name") not in (None, "unknown", "apac")]
    num, den = (float(x) for x in v.get("avg_frame_rate", "30/1").split("/"))
    rot = next((abs(int(d["rotation"])) for d in v.get("side_data_list", []) if "rotation" in d), 0)
    w, h = (v["height"], v["width"]) if rot in (90, 270) else (v["width"], v["height"])
    return {"w": w, "h": h, "fps": num / den if den else 30.0, "dur": float(info["format"]["duration"]),
            "transfer": v.get("color_transfer", ""), "v": v["index"], "a": audio[0] if audio else None}


def out_fps(info):
    """Keep a 24 or 25 fps recording as it is; everything else goes out at 30."""
    return next((f for f in (24, 25) if abs(info["fps"] - f) < 0.2), 30)


def settle_light(x, transfer):
    """Phone HDR (0 to 1) to standard colour. ffmpeg's own route cuts off what a normal screen cannot show, which turned the church's orange-red
    banner into flat crimson. Here the light is rolled off evenly and a colour that is too strong is eased back along its own shade."""
    if transfer == "smpte2084":
        v = np.maximum(x, 0) ** (1 / 78.84375)
        light = (np.maximum(v - 0.8359375, 0) / (18.8515625 - 18.6875 * v)) ** (1 / 0.1593017578125) * 10000 / 203
    else:
        scene = np.where(x <= 0.5, x * x / 3, (np.exp((x - 0.55991073) / 0.17883277) + 0.28466892) / 12)
        light = scene * np.maximum(scene @ np.array([.2627, .678, .0593]), 1e-6)[:, None] ** 0.2 * 1000 / 203
    light = light @ np.array([[1.6605, -.5876, -.0728], [-.1246, 1.1329, -.0083], [-.0182, -.1006, 1.1187]]).T       # 1 is paper white
    top = np.maximum(light.max(1, keepdims=True), 1e-5)
    light = light * np.where(top <= 0.45, 1, (0.45 + 0.55 * (1 - np.exp(-(top - 0.45) / 0.55))) / top)
    grey = np.maximum(light @ np.array([.2126, .7152, .0722]), 1e-5)[:, None]
    far = np.maximum(((grey - light) / grey).max(1, keepdims=True), 1e-6)                                            # past 1 it is off the screen
    light = np.clip(grey + (light - grey) * np.where(far <= 0.6, 1, (0.6 + 0.4 * (1 - np.exp(-(far - 0.6) / 0.4))) / far), 0, 1)
    return np.where(light < 0.018, 4.5 * light, 1.099 * light ** 0.45 - 0.099)


def to_standard(transfer):
    """The filter that brings phone HDR to standard colour. Worked out once for every colour, then looked up."""
    path, n = os.path.join(tempfile.gettempdir(), f"forge-clips-{transfer}-3.cube"), 65
    if not os.path.exists(path):
        g = np.linspace(0, 1, n)
        b, gr, r = np.meshgrid(g, g, g, indexing="ij")           # red changes fastest, as a .cube file wants
        table = settle_light(np.stack([r, gr, b], -1).reshape(-1, 3), transfer)
        with open(f"{path}.{os.getpid()}", "w", encoding="ascii") as f:
            f.write(f"LUT_3D_SIZE {n}\n" + "\n".join("%.6f %.6f %.6f" % tuple(v) for v in table) + "\n")
        os.replace(f"{path}.{os.getpid()}", path)
    name = path.replace("\\", "/").replace(":", "\\:")
    return (f"zscale=m=gbr:r=pc,format=gbrp16le,lut3d=file='{name}':interp=tetrahedral,"
            "setparams=color_primaries=bt709:color_trc=bt709:colorspace=gbr:range=pc,zscale=m=bt709:r=tv")


def mezz(source, a, b, folder):
    """A steady working copy of source seconds a..b: fixed frame rate, standard colour, no bigger than the cut needs. Cached."""
    info, fps = probe(source), None
    fps = out_fps(info)
    key = hashlib.sha1(f"{os.path.abspath(source)}|{os.path.getmtime(source)}|{a:.2f}|{b:.2f}|{fps}|5".encode()).hexdigest()[:10]
    os.makedirs(folder, exist_ok=True)
    mp4, wav = os.path.join(folder, key + ".mp4"), os.path.join(folder, key + ".wav")
    if not (os.path.exists(mp4) and os.path.exists(wav)):
        vf = [f"fps={fps}"]
        short, most = min(info["w"], info["h"]), 2160                       # every real pixel of a 4K recording is kept for the close shot
        if short > most:
            vf.append(f"scale=-2:{most}" if info["w"] > info["h"] else f"scale={most}:-2")
        if info["transfer"] in ("arib-std-b67", "smpte2084"):     # phone HDR: bring it to standard colour
            vf.append(to_standard(info["transfer"]))
        vf.append("format=yuv420p")
        tmp = mp4 + ".part.mp4"
        run(["ffmpeg", "-v", "error", "-y", "-ss", f"{a:.3f}", "-i", source, "-t", f"{b - a:.3f}", "-map", f"0:{info['v']}",
             "-vf", ",".join(vf), "-c:v", "libx264", "-preset", "veryfast", "-crf", "12", "-g", "15", "-an", tmp])
        if info["a"] is None:
            die("the recording has no sound track")
        run(["ffmpeg", "-v", "error", "-y", "-ss", f"{a:.3f}", "-i", source, "-t", f"{b - a:.3f}", "-map", f"0:{info['a']}",
             "-ac", "1", "-ar", str(SR), "-c:a", "pcm_s16le", wav])
        os.replace(tmp, mp4)
    return mp4, wav, fps


def light(source, a, b, folder):
    """A small copy of source seconds a..b that a browser plays and can jump around in. The preview and quick drafts use it."""
    info = probe(source)
    fps = out_fps(info)
    key = hashlib.sha1(f"{os.path.abspath(source)}|{os.path.getmtime(source)}|{a:.2f}|{b:.2f}|{fps}|light2".encode()).hexdigest()[:10]
    os.makedirs(folder, exist_ok=True)
    mp4, wav = os.path.join(folder, key + ".mp4"), os.path.join(folder, key + ".wav")
    if info["a"] is None:
        die("the recording has no sound track")
    if not (os.path.exists(mp4) and os.path.exists(wav)):
        vf = [f"fps={fps}", "scale=-2:720" if info["w"] > info["h"] else "scale=540:-2"]
        if info["transfer"] in ("arib-std-b67", "smpte2084"):
            vf.append(to_standard(info["transfer"]))
        tmp, snd = f"{mp4}.{os.getpid()}.mp4", f"{wav}.{os.getpid()}.wav"
        run(["ffmpeg", "-v", "error", "-y", "-ss", f"{a:.3f}", "-i", source, "-t", f"{b - a:.3f}", "-map", f"0:{info['v']}", "-map", f"0:{info['a']}",
             "-vf", ",".join(vf + ["format=yuv420p"]), "-c:v", "libx264", "-preset", "ultrafast", "-crf", "21", "-g", "10", "-c:a", "aac", "-b:a", "128k",
             "-ac", "1", "-movflags", "+faststart", tmp, "-map", f"0:{info['a']}", "-vn", "-ac", "1", "-ar", str(SR), "-c:a", "pcm_s16le", snd])
        os.replace(snd, wav)
        os.replace(tmp, mp4)
    return mp4, wav, fps


def read_frames(path, start, count, w, h, fps, vf=""):
    """Yield `count` BGR frames from `start` seconds. The last good frame repeats if the file runs out."""
    filters = ([vf] if vf else []) + ["scale=in_color_matrix=bt709:out_range=pc", "format=bgr24"]
    p = subprocess.Popen(["ffmpeg", "-v", "error", "-ss", f"{max(0, start):.4f}", "-i", path, "-vf", ",".join(filters),
                          "-frames:v", str(count), "-f", "rawvideo", "-"], stdout=subprocess.PIPE)
    last = None
    for _ in range(count):
        buf = p.stdout.read(w * h * 3)
        if len(buf) == w * h * 3:
            last = np.frombuffer(buf, np.uint8).reshape(h, w, 3)
        elif p.wait():                                           # it did not run out, it broke: never go on with a frozen picture
            raise Lost(f"the recording could not be read to the end: {os.path.basename(path)}")
        if last is None:
            die(f"could not read pictures from {path} at {start:.2f}s")
        yield last
    p.stdout.close()
    p.wait()


def camera_changes(f, fps):
    """Where a recording that was already edited, such as a stream, goes to another camera: the frame each new picture begins at.
    f is every frame as 64 x 36 colour points. A camera that swings is not a change: its frames move as much before and after, and its
    colours stay. In a fade the middle is a mix of both ends, so it has less contrast than either. Only the points that differ are
    compared, so a logo or a scripture banner that stays on the screen hides nothing."""
    f, out, every = f.reshape(len(f), -1), [], max(1, round(fps / 15))

    def colours(a, b):
        q = f[max(0, a):b].reshape(-1, 3) // 43
        return np.bincount(q[:, 0].astype(int) * 36 + q[:, 1] * 6 + q[:, 2], minlength=216) / max(1, len(q))

    def kept(i, j):
        """How much of the colour before i is still there from j on."""
        return float(np.minimum(colours(i - 3, i + 1), colours(j, j + 4)).sum())

    def contrast(v, where):
        v = v.reshape(-1, 3)[where]
        return float(np.sqrt(((v - v.mean(0)) ** 2).mean()))

    step = np.concatenate([np.abs(np.diff(f[k:k + 1001].astype(np.int16), axis=0)).mean(1) for k in range(0, max(1, len(f) - 1), 1000)]) if len(f) > 1 else np.zeros(0)
    for i in np.where(step > 6)[0]:
        if 3 <= i < len(step) - 3 and step[i] > 2.2 * max(step[max(0, i - 4):i].max(), step[i + 1:i + 5].max()) and kept(i, i + 1) < 0.8 and kept(i, i + 3) < 0.8:      # a flash comes back
            out.append(int(i) + 1)
    found = []
    for w in (round(fps * s) for s in (0.33, 0.53, 0.8, 1.13, 1.53)):
        for i in range(0, len(f) - w, every):
            a, b = f[i].astype(np.float32), f[i + w].astype(np.float32)
            d = b - a
            size = float((d * d).mean())
            if size < 500 or any(i - 3 <= c <= i + w + 3 for c in out):
                continue
            share, off = [], []
            for k in (0.25, 0.5, 0.75):
                m = f[i + round(w * k)] - a
                share.append(float(m @ d / (d @ d)))
                off.append(float(((m - share[-1] * d) ** 2).mean() / size))
            if max(off) > 0.2 or not (0.25 < share[1] < 0.75 and share[0] < share[1] < share[2]):
                continue
            where = np.abs(d).reshape(-1, 3).max(1) > 30
            stay = kept(i, i + w)
            if not (max(off) < 0.12 and stay < 0.72 or stay < 0.5 and where.mean() > 0.6):
                continue
            mix = contrast(a + share[1] * d, where)
            over = (contrast(f[i + w // 2].astype(np.float32), where) - mix) / ((contrast(a, where) + contrast(b, where)) / 2 - mix + 1e-3)
            if -0.3 < over < 0.5:
                found.append((max(off) + abs(share[1] - 0.5) * 0.2, int(i + w // 2), w))
    for _, c, w in sorted(found):
        if all(abs(c - x) > max(w, fps * 0.6) for x in out):
            out.append(c)
    return sorted(out)


class Faces:
    """Where his face is, five times a second, in the working copy's pixels. cuts are the seconds where the recording itself changes camera."""
    FPS = 5

    def __init__(self, path):
        info = probe(path)
        self.w, self.h = info["w"], info["h"]
        cache = path + ".faces.json"
        if os.path.exists(cache):
            raw = load(cache)
        else:
            raw = self._detect(path, info)
            save(cache, raw, spare=False)
        if isinstance(raw, list):                                # kept from before edited recordings were understood
            raw = {"faces": raw, "cuts": []}
        self.cuts, raw = raw["cuts"], raw["faces"]
        self.found = sum(1 for r in raw if r) / max(1, len(raw))
        self.track = self._follow(raw)

    def _detect(self, path, info):
        sw = min(1280, self.w) if self.w > self.h else min(720, self.w)
        sh = int(round(sw * self.h / self.w / 2)) * 2
        sw = sw // 2 * 2
        det = cv2.FaceDetectorYN.create(YUNET, "", (sw, sh), 0.65, 0.3, 50)
        k, out, clothes = self.w / sw, [], []
        small = f"{path}.{os.getpid()}.tiny"                     # read once, used twice: the faces, and every frame tiny for the camera changes
        p = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-i", path, "-map", "0:v:0", "-vf", f"fps={self.FPS},scale={sw}:{sh},scale=in_color_matrix=bt709:out_range=pc,format=bgr24",
                              "-f", "rawvideo", "-", "-map", "0:v:0", "-vf", "scale=64:36:flags=area,format=rgb24", "-f", "rawvideo", small], stdout=subprocess.PIPE)
        try:
            while len(buf := p.stdout.read(sw * sh * 3)) == sw * sh * 3:
                f = np.frombuffer(buf, np.uint8).reshape(sh, sw, 3)
                _, faces = det.detect(np.ascontiguousarray(f))
                faces = faces if faces is not None else []
                out.append([[float((x + w / 2) * k), float((y + h / 2) * k), float(h * k), float(r[14])] for r in faces for x, y, w, h in [r[:4]]])
                clothes.append([self._wears(f, *r[:4]) for r in faces])
            p.stdout.close()
            if p.wait() or not out:
                die(f"could not read pictures from {path}")
            cuts = [round(c / info["fps"], 3) for c in camera_changes(np.fromfile(small, np.uint8).reshape(-1, 36, 64, 3), info["fps"])]
        finally:
            if os.path.exists(small):
                os.remove(small)
        if cuts:                                                 # other people may be on the screen: know him by what he wears
            out = [[f + [c] for f, c in zip(a, b)] for a, b in zip(out, clothes)]
        return {"faces": out, "cuts": cuts}

    @staticmethod
    def _wears(f, x, y, w, h):
        """The colours just below a face, as 40 shares."""
        box = f[int(max(0, y + h * 1.25)):int(max(0, y + h * 2.6)), int(max(0, x - w * 0.5)):int(max(0, x + w * 1.5))]
        if box.shape[0] < 4 or box.shape[1] < 4:
            return None
        hsv = cv2.cvtColor(cv2.resize(box, (24, 24), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2HSV).reshape(-1, 3).astype(int)
        plain = (hsv[:, 1] < 50) | (hsv[:, 2] < 45)              # white, grey and black have no hue
        at = np.where(plain, 36 + np.minimum(3, hsv[:, 2] // 64), hsv[:, 0] // 15 * 3 + np.minimum(2, hsv[:, 2] // 86))
        return [round(float(v), 3) for v in np.bincount(at, minlength=40) / len(at)]

    def _spans(self, n):
        """The samples that belong to each camera: [(first, last + 1)]"""
        at = [0] + [min(n, int(np.ceil(c * self.FPS - 1e-6))) for c in self.cuts] + [n]
        return list(zip(at, at[1:]))

    def _follow(self, raw):
        """One person through the recording: big and near where he just was beats big alone. After a camera change it is the one in his clothes.
        Where he is not to be seen, away says so and the place is the middle of the picture."""
        spans = self._spans(len(raw))
        self.away, still = np.zeros(len(spans), bool), np.zeros(len(spans), bool)

        def walk(a, b, him=None):
            prev, rows, worn = None, [], []
            for faces in raw[a:b]:
                def score(f):
                    s = f[2] * f[3]
                    if prev is not None:
                        s *= np.exp(-np.hypot(f[0] - prev[0], f[1] - prev[1]) / (0.18 * self.w))
                    if him is not None:
                        s *= 0.02 + (np.minimum(him, f[4]).sum() if f[4] else 0.2) ** 2
                    return s
                prev = max(faces, key=score) if faces else prev
                rows.append(prev[:3] if faces else [np.nan] * 3)
                if faces and len(prev) > 4 and prev[4]:
                    worn.append(prev[4])
            return np.array(rows, float).reshape(-1, 3), np.median(worn, 0) if worn else None
        seen = [walk(a, b) for a, b in spans]
        if self.cuts:
            same = lambda x, y: 0.0 if x is None or y is None else float(np.minimum(x, y).sum())     # noqa: E731
            long = [np.sum(~np.isnan(r[:, 0])) * (np.nanmedian(r[:, 2]) / self.h if (~np.isnan(r[:, 0])).any() else 0) for r, _ in seen]
            him = seen[int(np.argmax([sum(n for (_, v), n in zip(seen, long) if same(u, v) > 0.6) for _, u in seen]))][1]
            if him is not None:
                for i, (a, b) in enumerate(spans):
                    seen[i] = walk(a, b, him)
                    like, crowd = same(him, seen[i][1]), np.median([len(r) for r in raw[a:b]] or [0])
                    others = [f[2] for r in raw[a:b] for f in r]
                    stands_out = crowd < 8 or np.nanmedian(seen[i][0][:, 2]) > 1.5 * np.median(others)
                    xs = seen[i][0][:, 0]
                    xs = xs[~np.isnan(xs)]
                    still[i] = like < 0.62 and (len(xs) < 0.6 * (b - a) or len(xs) > 1 and np.abs(np.diff(xs)).max() > 0.1 * self.w)     # not surely him, and the eye jumps from one face to the next
                    self.away[i] = crowd >= 5 and (like < 0.62 or not stands_out)     # many faces of one size is the congregation. With few, the best one is followed
        arr = np.concatenate([r for r, _ in seen]) if seen else np.zeros((0, 3))
        if np.isnan(arr[:, 0]).all():
            return None
        for i, (a, b) in enumerate(spans):
            good = ~np.isnan(arr[a:b, 0])
            if b <= a:
                continue
            if self.cuts and (self.away[i] or not good.any()):
                self.away[i] = True
                arr[a:b] = self.w / 2, self.h * 0.3, self.h * 0.1
                continue
            if still[i]:                                         # so the picture holds where most of it was
                arr[a:b] = np.nanmedian(arr[a:b], 0)
                continue
            n = np.arange(b - a)
            for c in range(3):
                pad = np.pad(np.interp(n, n[good], arr[a:b, c][good]), 2, mode="edge")
                arr[a:b, c] = [np.median(pad[k:k + 5]) for k in n]
        return arr

    def camera(self, t):
        """Which stretch between camera changes a second falls in."""
        return np.searchsorted(self.cuts, np.asarray(t) + 1e-4, side="right")

    def sees(self, t):
        """Is he the one on the screen?"""
        return bool(self.track is not None and not self.away[int(self.camera(t))])

    def at(self, t):
        spans = np.array(self._spans(len(self.track)))[self.camera(t)]
        low = np.minimum(spans[..., 0], len(self.track) - 1)
        x = np.clip(np.asarray(t) * self.FPS, low, np.maximum(low, spans[..., 1] - 1))
        n = np.arange(len(self.track))
        return [np.interp(x, n, self.track[:, c]) for c in range(3)]
