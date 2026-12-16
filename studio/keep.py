"""What protects the team's work: daily copies, room on the disk, a laptop that stays awake, and no work left running behind a closed window."""
import ctypes
import glob
import os
import shutil
import signal
import subprocess
import sys
import time
import zipfile

KEEP_DAYS, MB = 30, 1e6
TEXT = ("message.json", "words.json", "sound.json", "clips.json", "moments.md")


# ---------- a copy of every choice, each day ----------
def back_up(messages, kept, folder):
    """Everything a person typed, chose or approved, in one small zip a day. Videos are not in it. Returns its path, or None when nothing changed."""
    files = [(os.path.join(messages, n, f), f"messages/{n}/{f}") for n in (os.listdir(messages) if os.path.isdir(messages) else []) for f in TEXT]
    files += [(p, "kept/" + os.path.basename(p)) for p in glob.glob(os.path.join(glob.escape(kept), "*"))]
    files = [(p, n) for p, n in files if os.path.isfile(p) and not p.endswith((".bak", ".tmp"))]
    path = os.path.join(folder, time.strftime("%Y-%m-%d") + ".zip")
    if not files or (os.path.exists(path) and os.path.getmtime(path) >= max(os.path.getmtime(p) for p, _ in files)):
        return None
    os.makedirs(folder, exist_ok=True)
    part = path + ".part"
    with zipfile.ZipFile(part, "w", zipfile.ZIP_DEFLATED) as z:
        for p, n in files:
            z.write(p, n)
    os.replace(part, path)
    days = sorted(glob.glob(os.path.join(glob.escape(folder), "20??-??-??.zip")))
    for old in days[:-KEEP_DAYS]:
        os.remove(old)
    return path


# ---------- room on the disk ----------
def free(folder):
    while not os.path.isdir(folder):
        folder = os.path.dirname(folder)
    return shutil.disk_usage(folder).free


def spare(messages, busy=()):
    """Files the studio can make again by itself: working copies of the recording, previews, sound in progress. [(path, bytes)]
    Never the recording, the words, the choices or a finished clip. Messages being worked on are left alone."""
    out = []
    for n in os.listdir(messages) if os.path.isdir(messages) else []:
        if n in busy or not os.path.exists(os.path.join(messages, n, "message.json")):
            continue
        for root, _, files in os.walk(os.path.join(messages, n, "work")):
            out += [os.path.join(root, f) for f in files if f.lower().endswith((".mp4", ".wav", ".part", ".faces.json"))]
    inbox = os.path.join(messages, ".dropped")                   # dropped on the page a day ago and never added
    for f in os.listdir(inbox) if os.path.isdir(inbox) else []:
        p = os.path.join(inbox, f)
        if os.path.isfile(p) and time.time() - os.path.getmtime(p) > 86400:
            out.append(p)
    return [(p, os.path.getsize(p)) for p in out if os.path.exists(p)]


def make_space(messages, busy=()):
    won = 0
    for p, size in spare(messages, busy):
        try:
            os.remove(p)
            won += size
        except OSError:                                          # open in the player: it goes next time
            pass
    return won


def needs(kind, seconds=0, height=1080, draft=False, rate=0):
    """About how many bytes a piece of work writes, with a margin."""
    if kind == "cut":
        return (seconds + 8) * (2 if draft else 14) * MB * (1 if height > 1500 else 0.45) + 500 * MB
    if kind == "prep":
        return seconds * 0.13 * MB + 500 * MB
    if kind == "record":                                         # an hour of it, and the copy it is joined into. It stops by itself when the disk fills
        return 3600 * (rate or 0.6 * MB) * 2.2 + 1500 * MB
    if kind == "fetch" and rate:                                 # picture and sound come apart and are joined
        return seconds * rate * 2.2 + 500 * MB
    return {"fetch": 4000 * MB, "suggest": 50 * MB}[kind]


# ---------- the laptop ----------
def awake(on):
    """Keep the computer from sleeping in the middle of a long message. The screen stays on too:
    on a newer laptop the whole machine sleeps as soon as the screen does. Closing the lid still puts it to sleep. Call it from the thread that works."""
    global coffee
    if os.name == "nt":
        ctypes.windll.kernel32.SetThreadExecutionState(0x80000000 | (0x00000003 if on else 0))
    elif sys.platform == "darwin":
        if on and (coffee is None or coffee.poll() is not None):
            coffee = subprocess.Popen(["caffeinate", "-dis", "-w", str(os.getpid())])            # it goes when the studio goes
        elif not on and coffee:
            coffee.terminate(), coffee.wait()
            coffee = None


coffee = None


def below(cmd):
    """How to start a job so the page stays quick, and so that it can be stopped with everything it started: (command, options)."""
    if os.name == "nt":
        return cmd, {"creationflags": subprocess.BELOW_NORMAL_PRIORITY_CLASS}
    return ["nice", "-n", "5", *cmd], {"start_new_session": True}


def stop(p):
    """Stop a job started with below(), and the programs it started."""
    if p and p.poll() is None:
        if os.name == "nt":
            subprocess.run(["taskkill", "/PID", str(p.pid), "/T", "/F"], capture_output=True)
        else:
            try:
                os.killpg(p.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass


def open_folder(path):
    if os.name == "nt":
        os.startfile(path)
    else:
        subprocess.run(["open", path])


def leash():
    """Whatever is tied to it stops when the studio stops, even when its window is closed or it is killed. Windows has job objects for
    this. On a Mac a small watcher looks once a second whether the studio is still there."""
    if os.name != "nt":
        watch = 'while kill -0 "$1" 2>/dev/null && kill -0 "$2" 2>/dev/null; do sleep 1; done; kill -0 "$1" 2>/dev/null || kill -s KILL -- "-$2" 2>/dev/null'
        quiet = {"stdin": subprocess.DEVNULL, "stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL}
        return lambda p: subprocess.Popen(["/bin/sh", "-c", watch, "watch", str(os.getpid()), str(p.pid)], start_new_session=True, **quiet)
    from ctypes import wintypes as w
    k = ctypes.WinDLL("kernel32", use_last_error=True)

    class Basic(ctypes.Structure):
        _fields_ = [("a", ctypes.c_int64), ("b", ctypes.c_int64), ("LimitFlags", w.DWORD), ("c", ctypes.c_size_t), ("d", ctypes.c_size_t),
                    ("e", w.DWORD), ("f", ctypes.c_size_t), ("g", w.DWORD), ("h", w.DWORD)]

    class Extended(ctypes.Structure):
        _fields_ = [("Basic", Basic), ("io", ctypes.c_uint64 * 6), ("m", ctypes.c_size_t * 4)]
    k.CreateJobObjectW.restype = w.HANDLE
    k.CreateJobObjectW.argtypes = [ctypes.c_void_p, w.LPCWSTR]
    k.SetInformationJobObject.argtypes = [w.HANDLE, ctypes.c_int, ctypes.c_void_p, w.DWORD]
    k.AssignProcessToJobObject.argtypes = [w.HANDLE, w.HANDLE]
    job, what = k.CreateJobObjectW(None, None), Extended()
    what.Basic.LimitFlags = 0x2000                               # stop everything in the job when its last handle closes
    if not job or not k.SetInformationJobObject(job, 9, ctypes.byref(what), ctypes.sizeof(what)):
        print("the studio could not tie its work to this window", file=sys.stderr, flush=True)
        return None
    return lambda p: k.AssignProcessToJobObject(job, int(p._handle))
