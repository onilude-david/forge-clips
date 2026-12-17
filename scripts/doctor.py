"""Is this laptop ready to make clips? Looks at every program, font and file the studio leans on and says what to do about each gap.

    python scripts/doctor.py

Exits with 1 when something the studio cannot work without is missing. The studio shows the same list under Forge look.
"""
import importlib.util
import os
import platform
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
GB = 1e9
LOW = 5 * GB                                                     # below this the studio warns; a long message needs about this much to breathe
MAC = sys.platform == "darwin"
SETUP, PLUS = ("Run: bash setup.sh", " --") if MAC else ("Run setup.ps1", " with -")                      # setup.sh --voice, setup.ps1 with -Voice
PIP = "Run: bash setup.sh" if MAC else "Run: python -m pip install -r requirements.txt"
INTEL_MAC = MAC and platform.machine() != "arm64"
FFMPEG = "bash setup.sh" if INTEL_MAC else "brew install ffmpeg-full" if MAC else "winget install Gyan.FFmpeg"
MODULES = {"cv2": "opencv-python-headless", "numpy": "numpy", "PIL": "pillow", "faster_whisper": "faster-whisper"}


def programs():
    for p in ("ffmpeg", "ffprobe"):
        if not shutil.which(p):
            return "must", "Video tools", "ffmpeg is not installed.", f"{SETUP}, or: {FFMPEG}. Then open the studio again."
    have = subprocess.run(["ffmpeg", "-hide_banner", "-filters"], capture_output=True, text=True, errors="replace").stdout
    gone = [f for f in ("zscale", "tonemap", "loudnorm", "lut3d") if f" {f} " not in have]
    if gone or "libx264" not in subprocess.run(["ffmpeg", "-hide_banner", "-encoders"], capture_output=True, text=True, errors="replace").stdout:
        return "must", "Video tools", "This ffmpeg is a small build that cannot make the clips" + (f" (no {', '.join(gone)})." if gone else "."), f"Install the full build: {FFMPEG}"
    return "ok", "Video tools", "", ""


def check():
    """[(how bad, what, what is wrong, what to do)]: "must" stops the work, "less" makes it less good, "ok" is fine."""
    try:
        from common import COVER_FONT, INFO_FONT, LOGO, MESSAGES, NAME_FONT, RULES, STYLES, YUNET
    except SystemExit as e:                                      # the church folder cannot be read: nothing else can be checked until it can
        return [("must", "Church folder", str(e).replace("STOP: ", ""), "Put the church folder back beside “studio”, or run the installer again.")]
    out = []
    gone = [pip for mod, pip in MODULES.items() if importlib.util.find_spec(mod) is None]
    out.append(("must", "Python parts", "Missing: " + ", ".join(gone), PIP) if gone else ("ok", "Python parts", "", ""))
    out.append(programs())
    fonts = [os.path.basename(f) for f in dict.fromkeys((*(s[0] for s in STYLES.values()), COVER_FONT, INFO_FONT, NAME_FONT)) if not os.path.exists(f)]
    out.append(("must", "Forge fonts", "Not found: " + ", ".join(fonts), "Put them in the folder \u201cfonts\u201d inside the church folder, or run the installer again.") if fonts else ("ok", "Forge fonts", "", ""))
    brand = [p for p in (LOGO, YUNET, RULES) if not os.path.exists(p)]
    out.append(("must", "Forge files", "Missing: " + ", ".join(map(os.path.basename, brand)), "Put them back in the church folder, or run the installer again.") if brand else ("ok", "Forge files", "", ""))
    hub = os.path.join(os.environ.get("HF_HOME") or os.path.join(os.path.expanduser("~"), ".cache", "huggingface"), "hub")
    ears = [m for m in ("small", "medium") if not os.path.isdir(os.path.join(hub, f"models--Systran--faster-whisper-{m}"))]
    out.append(("less", "The listener", f"Not downloaded yet: {' and '.join(ears)}.", "It downloads by itself the first time, so be on the internet then. It is about 2 GB.") if ears else ("ok", "The listener", "", ""))
    from cut import VOICE
    out.append(("ok", "Voice tool", "", "") if all(map(os.path.exists, VOICE)) else ("less", "Voice tool", "Not on this laptop, so the instruments stay as loud as they were recorded.", f"{SETUP}{PLUS}{'voice' if MAC else 'Voice'}."))
    from prep import WHISPERX
    out.append(("ok", "Exact word times", "", "") if os.path.exists(WHISPERX) else ("less", "Exact word times", "Not on this laptop, so captions can come a little early or late.", "It is not made for Intel Macs any more. Nothing to do." if INTEL_MAC else f"{SETUP}{PLUS}{'words' if MAC else 'Words'}."))
    out.append(("ok", "Claude", "", "") if shutil.which("claude") else ("less", "Claude", "Not set up, so moments are found by sound only and there is no post text.", "Install Claude Code and sign in, then open the studio again."))
    out.append(("ok", "Links", "", "") if importlib.util.find_spec("yt_dlp") else ("less", "Links", "YouTube and Drive links will not open. Camera files still work.", PIP if MAC else "Run: python -m pip install -U yt-dlp"))
    place = MESSAGES if os.path.isdir(MESSAGES) else os.path.dirname(MESSAGES)
    free = shutil.disk_usage(place).free
    out.append(("ok", "Space", f"{free / GB:.0f} GB free.", "") if free > LOW else ("less", "Space", f"Only {free / GB:.1f} GB free.", "Make space below, or move other files off this laptop."))
    try:
        probe = os.path.join(place, f".write-{os.getpid()}-{time.time():.0f}")
        open(probe, "w").close()
        os.remove(probe)
    except OSError:
        out.append(("must", "Saving", "The studio cannot save in its own folder.", "Move The Forge folder into your own user folder."))
    return out


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    bad = [m for m in MODULES if importlib.util.find_spec(m) is None]
    if bad:                                                      # nothing else can be looked at without these
        print("MUST FIX  Python parts. Missing: " + ", ".join(MODULES[m] for m in bad) + "\n          " + PIP)
        sys.exit(1)
    found = check()
    for how, what, wrong, do in found:
        print({"must": "MUST FIX  ", "less": "BETTER    ", "ok": "OK        "}[how] + what + (f". {wrong}" if wrong else "") + (f"\n          {do}" if do else ""))
    sys.exit(any(h == "must" for h, *_ in found))
