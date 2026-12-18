"""The studio: a page on this computer where the media team turns a message into finished clips.

    python studio/server.py            then open http://localhost:4388   (--open opens it for you)

Only this computer can open it. desk.py does the work; this file only answers the page.
"""
import json
import mimetypes
import os
import re
import shutil
import socket
import sys
import threading
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlparse

import desk
import keep as guard
from desk import MESSAGES, No, at

HERE = os.path.dirname(os.path.abspath(__file__))
CHURCH = desk.CHURCH                                             # whose studio this is: its logo, styling and fonts are served under /church/
PORT = int(os.environ.get("PORT", 4388))

# What the page may ask for. n is the message, k the clip, d everything else it sent.
ASK = {
    "check": lambda d: desk.look_up(str(d["link"]).strip()),
    "pick": lambda d: (lambda p: desk.look_at_file(p) if p else {})(desk.choose("video")),
    "add": lambda d: {"name": desk.add_message(d)},
    "words": lambda d: desk.settings(words=[w for w in dict.fromkeys(" ".join(str(x).split())[:40] for x in d["words"]) if w][:200]) and None,
    "flyer": lambda d: desk.set_flyer(),
    "church": lambda d: desk.set_church(d),
    "logo": lambda d: desk.set_logo(),
    "space": lambda d: desk.make_space(),
    "reveal": lambda d: guard.open_folder(desk.saved_to()) if os.path.isdir(desk.saved_to()) else None,
}
MESSAGE = {
    "resume": lambda n, d: desk.carry_on(n),
    "stop": lambda n, d: desk.stop(n),
    "finish": lambda n, d: desk.finish(n),
    "suggest": lambda n, d: (desk.note(n, look=str(d.get("look", ""))[:300]), desk.add_job(n, "suggest"))[1],
    "new": lambda n, d: desk.add_clip(n, d["a"], d["b"]),
    "crowd": lambda n, d: desk.add_crowd(n),
    "line": lambda n, d: desk.set_line(n, d.get("sermon"), d.get("speaker")),
}
CLIP = {
    "edit": lambda n, k, d: desk.edit(n, k, d["set"]),
    "preview": lambda n, k, d: desk.preview(n, k),
    "cut": lambda n, k, d: desk.add_job(n, "cut", k, bool(d.get("draft"))),
    "stopcut": lambda n, k, d: desk.stop(n, k),
    "approve": lambda n, k, d: desk.approve(n, k),
    "again": lambda n, k, d: desk.again(n, k),
    "back": lambda n, k, d: desk.change(n, k, back=str(d["note"]).strip()[:600], approved=None) and None,
    "off": lambda n, k, d: desk.change(n, k, off=bool(d["off"])) and None,
    "plan": lambda n, k, d: desk.plan(n, k, d.get("day"), d.get("hour")) and None,
    "posted": lambda n, k, d: desk.change(n, k, posted=bool(d["posted"])) and None,
    "rewrite": lambda n, k, d: desk.rewrite(n, k),
    "save": lambda n, k, d: {"file": desk.save_out(n, k)},
}


class Page(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def answer(self, code, body, kind="application/json", extra=None):
        if not isinstance(body, bytes):
            body = (body if isinstance(body, str) else json.dumps(body, ensure_ascii=False)).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", kind + ("; charset=utf-8" if kind.startswith(("text/", "application/json")) else ""))
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def local(self):
        """Other websites open in the same browser must not be able to use this server."""
        good = {f"localhost:{PORT}", f"127.0.0.1:{PORT}"}
        origin = self.headers.get("Origin")
        return self.headers.get("Host") in good and (origin is None or urlparse(origin).netloc in good)

    def file(self, root, rel):
        path = os.path.realpath(os.path.join(root, rel))
        if not path.startswith(os.path.realpath(root) + os.sep) or not os.path.isfile(path):
            return self.answer(404, {"error": "not found"})
        kind = {".woff2": "font/woff2", ".srt": "text/plain", ".js": "text/javascript"}.get(os.path.splitext(path)[1]) or mimetypes.guess_type(path)[0] or "application/octet-stream"
        size, want = os.path.getsize(path), re.match(r"bytes=(\d*)-(\d*)$", self.headers.get("Range") or "")
        a, b = 0, size - 1
        if want and any(want.groups()):
            if want[1]:
                a, b = int(want[1]), min(int(want[2]), size - 1) if want[2] else size - 1
            else:
                a = max(0, size - int(want[2]))
            if a > b:
                return self.answer(416, b"", kind, {"Content-Range": f"bytes */{size}"})
        with open(path, "rb") as f:
            f.seek(a)
            self.send_response(206 if want else 200)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(b - a + 1))
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Cache-Control", "no-store")
            if want:
                self.send_header("Content-Range", f"bytes {a}-{b}/{size}")
            self.end_headers()
            left = b - a + 1
            while left > 0 and self.command != "HEAD":
                part = f.read(min(1 << 18, left))
                if not part:
                    break
                self.wfile.write(part)
                left -= len(part)

    def safely(self, work):
        """Run one request and turn anything that goes wrong into a sentence for the screen."""
        try:
            return work()
        except (ConnectionError, TimeoutError):                  # the page moved on, or the video was skipped
            self.close_connection = True
        except (No, SystemExit) as e:
            self.answer(409, {"error": str(e).replace("STOP: ", "")[:400]})
        except (KeyError, TypeError, ValueError, AttributeError, IndexError) as e:
            print("bad request:", self.path, repr(e), file=sys.stderr, flush=True)
            self.answer(400, {"error": "That did not work. Try again."})
        except OSError as e:
            print("disk:", self.path, repr(e), file=sys.stderr, flush=True)
            self.answer(500, {"error": "The laptop could not read or save that. Check that the disk is not full."})

    def do_GET(self):
        self.safely(self.get)

    do_HEAD = do_GET

    def get(self):
        if not self.local():
            return self.answer(403, {"error": "this page only opens on this computer"})
        u = urlparse(self.path)
        path, q = unquote(u.path), parse_qs(u.query)
        if path == "/":
            return self.file(os.path.join(HERE, "app"), "index.html")
        if path.startswith("/church/"):                          # fixed addresses, whatever the files are called in the church folder
            name = path[len("/church/"):]
            one = {"studio.css": CHURCH.css, "logo.png": CHURCH.logo, "mark.png": CHURCH.mark, "mark-dark.png": CHURCH.mark_dark,
                   **{"caption/" + k: v[0] for k, v in CHURCH.styles.items()}}.get(name)
            return self.file(*os.path.split(one)) if one else self.file(os.path.join(CHURCH.folder, "fonts"), name[len("fonts/"):]) if name.startswith("fonts/") else self.answer(404, {"error": "not found"})
        for start, root in (("/app/", os.path.join(HERE, "app")), ("/kept/", desk.SETTINGS)):
            if path.startswith(start):
                return self.file(root, path[len(start):])
        if path == "/api/ping":
            return self.answer(200, {"studio": "forge clips"})
        if path == "/api/health":
            return self.answer(200, desk.health())
        if path == "/api/home":
            return self.answer(200, desk.home())
        if path == "/api/find":
            return self.answer(200, desk.find((q.get("q") or [""])[0][:80]))
        if path == "/api/message":
            n = (q.get("name") or [""])[0]
            return self.answer(200, desk.message(n)) if n in desk.names() else self.answer(404, {"error": "That message is not here."})
        m = re.match(r"/media/([^/]+)/(?:(out/[^/]+|work/live\.jpg)|preview/([0-9a-f]+\.mp4)|thumb/([^/]+)\.jpg|(thumb)\.jpg|crowd/(\d+)\.jpg)$", path)
        if m and m[1] in desk.names():
            n, pic = m[1], None
            if m[2]:
                return self.file(at(n), m[2])
            if m[3]:
                return self.file(at(n, "work", "preview"), m[3])
            if m[6]:
                c = desk.note(n)["crowd"][int(m[6])]
                pic = desk.still(c["file"], 1, at(n, "work", "pics", f"crowd-{m[6]}.jpg"))
            else:
                pic = desk.thumb(n, m[4])
            if pic:
                return self.file(os.path.dirname(pic), os.path.basename(pic))
        self.answer(404, {"error": "not found"})

    def do_POST(self):
        self.safely(self.post)

    def post(self):
        body = self.rfile.read(min(int(self.headers.get("Content-Length") or 0), 2_000_000))
        if not self.local() or self.headers.get("Content-Type") != "application/json":
            return self.answer(403, {"error": "this page only works on this computer"})
        d, what = json.loads(body), self.path.removeprefix("/api/")
        if what in ASK:
            return self.answer(200, ASK[what](d) or {"ok": True})
        n, k = d.get("message"), d.get("clip")
        if n not in desk.names() or (what in CLIP and k not in desk.read(at(n, "clips.json"), {})):
            return self.answer(404, {"error": "That is no longer here. Refresh the page."})
        if what in MESSAGE:
            return self.answer(200, MESSAGE[what](n, d) or {"ok": True})
        if what in CLIP:
            return self.answer(200, CLIP[what](n, k, d) or {"ok": True})
        self.answer(404, {"error": "not found"})

    def do_PUT(self):
        self.safely(self.drop)

    def drop(self):
        """A file dropped on the page. The browser does not say where it lives, so it is copied in."""
        u, left = urlparse(self.path), int(self.headers.get("Content-Length") or 0)
        name = os.path.basename((parse_qs(u.query).get("name") or [""])[0])
        ext = os.path.splitext(name)[1].lower()
        self.close_connection = True
        if not self.local() or u.path != "/api/drop":
            return self.answer(403, {"error": "this page only works on this computer"})
        if ext not in desk.VIDEO:
            raise No("That is not a video. Drop the camera file, such as an MP4 or MOV.")
        os.makedirs(desk.inbox(), exist_ok=True)
        if shutil.disk_usage(desk.inbox()).free < left * 1.2:
            raise No("There is not enough space on this laptop to copy that file. Use “Choose a file” instead: it is not copied.")
        path = os.path.join(desk.inbox(), re.sub(r'[<>:"/\\|?*\x00-\x1f]', "", os.path.splitext(name)[0])[:80] + ext)
        with open(path, "wb") as f:
            while left > 0:
                part = self.rfile.read(min(1 << 20, left))
                if not part:
                    break
                f.write(part)
                left -= len(part)
        if left:
            os.remove(path)
            raise No("The copy was cut short. Drop the file again.")
        self.answer(200, desk.look_at_file(path))


class Desk(ThreadingHTTPServer):
    def handle_error(self, request, where):
        if not isinstance(sys.exc_info()[1], ConnectionError):   # a closed tab is not a fault worth showing
            super().handle_error(request, where)


def ours():
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{PORT}/api/ping", timeout=4) as r:
            return json.loads(r.read()).get("studio") == "forge clips"
    except (OSError, ValueError, AttributeError):
        return False


if __name__ == "__main__":
    page = f"http://localhost:{PORT}"
    with socket.socket() as s:
        s.settimeout(2)
        already = s.connect_ex(("127.0.0.1", PORT)) == 0
    if already and not ours():
        sys.exit(f"Another program on this laptop is using the studio's place ({PORT}). Restart the laptop, then open the studio again.")
    if "--open" in sys.argv:
        threading.Timer(0 if already else 1.5, webbrowser.open, [page]).start()
    if already:
        print(f"The studio is already open at {page}")
        sys.exit()
    os.makedirs(MESSAGES, exist_ok=True)
    desk.pick_up()
    threading.Thread(target=desk.worker, daemon=True).start()
    threading.Thread(target=desk.watch_over, daemon=True).start()
    print(f"{CHURCH.short} clip studio: {page}\nKeep this window open while you work.", flush=True)
    Desk(("127.0.0.1", PORT), Page).serve_forever()
