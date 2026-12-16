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
CAPTIONS = {"champion": ("Champion-HTF-Welterweight.otf", 56, 0.05), "montserrat": ("Montserrat-ExtraBold.ttf", 39, 0.01), "tusker": ("TuskerGrotesk-5800Super.ttf", 50, 0.04)}
CAPTION_STYLE = os.environ.get("FORGE_CLIPS_CAPTIONS", "champion")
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
        if last is None:
            die(f"could not read pictures from {path} at {start:.2f}s")
        yield last
    p.stdout.close()
    p.wait()


class Faces:
    """Where his face is, five times a second, in the working copy's pixels."""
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
        self.found = sum(1 for r in raw if r) / max(1, len(raw))
        self.track = self._follow(raw)

    def _detect(self, path, info):
        sw = min(1280, self.w) if self.w > self.h else min(720, self.w)
        sh = int(round(sw * self.h / self.w / 2)) * 2
        sw = sw // 2 * 2
        det = cv2.FaceDetectorYN.create(YUNET, "", (sw, sh), 0.65, 0.3, 50)
        k, out = self.w / sw, []
        for f in read_frames(path, 0, max(1, int(info["dur"] * self.FPS)), sw, sh, self.FPS, f"fps={self.FPS},scale={sw}:{sh}"):
            _, faces = det.detect(np.ascontiguousarray(f))
            out.append([[float((x + w / 2) * k), float((y + h / 2) * k), float(h * k), float(r[14])]
                        for r in (faces if faces is not None else []) for x, y, w, h in [r[:4]]])
        return out

    def _follow(self, raw):
        """One person through the recording: big and near where he just was beats big alone."""
        prev, rows = None, []
        for faces in raw:
            if not faces:
                rows.append([np.nan] * 3)
                continue
            def score(f):
                s = f[2] * f[3]
                if prev is not None:
                    s *= np.exp(-np.hypot(f[0] - prev[0], f[1] - prev[1]) / (0.18 * self.w))
                return s
            prev = max(faces, key=score)
            rows.append(prev[:3])
        arr = np.array(rows, float)
        good = ~np.isnan(arr[:, 0])
        if not good.any():
            return None
        n = np.arange(len(arr))
        for c in range(3):
            col = np.interp(n, n[good], arr[good, c])
            pad = np.pad(col, 2, mode="edge")
            arr[:, c] = [np.median(pad[i:i + 5]) for i in range(len(col))]
        return arr

    def span(self, a, b):
        i = int(np.clip(a * self.FPS, 0, len(self.track) - 1))
        return self.track[i:max(i + 1, int(np.ceil(b * self.FPS)))]

    def at(self, t):
        x = np.clip(np.asarray(t) * self.FPS, 0, len(self.track) - 1)
        n = np.arange(len(self.track))
        return [np.interp(x, n, self.track[:, c]) for c in range(3)]
