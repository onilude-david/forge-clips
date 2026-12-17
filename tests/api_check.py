"""Is everything good to go? Calls every request the page can make, on a studio of its own, and checks what each one did.

    python tests/api_check.py <a short recording with speech, 20 to 60 seconds> [the link of a stream that is live now]

About 15 to 40 minutes; needs the internet. With a live link it also records from it: stopped, carried on, and finished.
The team's messages are not touched. File pickers and folder windows are answered for it. Prints PASS or FAIL for each request
and leaves with 1 when anything failed or was never called.
"""
import http.client
import json
import os
import shutil
import socket
import sys
import tempfile
import threading
import time
from urllib.parse import quote

HERE = os.path.dirname(os.path.abspath(__file__))
PROJECT = os.path.dirname(HERE)
BOX = tempfile.mkdtemp(prefix="forge-clips-api-")
with socket.socket() as door:                                    # a free place of its own, so two checks never answer each other
    door.bind(("127.0.0.1", 0))
    PORT = door.getsockname()[1]
os.environ.update(PORT=str(PORT), FORGE_CLIPS_MESSAGES=os.path.join(BOX, "messages"), FORGE_CLIPS_KEPT=os.path.join(BOX, "kept"),
                  FORGE_CLIPS_BACKUPS=os.path.join(BOX, "backups"), FORGE_CLIPS_SAVED=os.path.join(BOX, "saved"))
sys.path[:0] = [os.path.join(PROJECT, "studio"), os.path.join(PROJECT, "scripts")]
import desk  # noqa: E402
import server  # noqa: E402

LINK = "https://www.youtube.com/watch?v=jNQXAC9IVRw"                # 19 seconds, public since 2005
film = os.path.abspath(sys.argv[1])
ON_AIR = sys.argv[2] if len(sys.argv) > 2 else None
said, called, opened = [], set(), []


def ask(method, path, body=None, head=None, raw=None):
    c = http.client.HTTPConnection("127.0.0.1", PORT, timeout=900)
    h = {"Host": f"localhost:{PORT}", **({"Content-Type": "application/json"} if method == "POST" else {}), **(head or {})}
    c.request(method, path, raw if raw is not None else json.dumps(body) if body is not None else None, h)
    r = c.getresponse()
    data = r.read()
    c.close()
    if "json" in (r.getheader("Content-Type") or ""):
        data = json.loads(data)
    return r.status, data


def api(what, **body):
    called.add(what)
    return ask("POST", "/api/" + what, body)


def check(name, good, got=""):
    said.append((name, bool(good)))
    print("PASS" if good else "FAIL", name, "" if good else f"   got: {str(got)[:400]}", flush=True)
    return good


def home(n):
    return next(m for m in ask("GET", "/api/home")[1]["messages"] if m["name"] == n)


def until(test, most, what):
    t = time.time()
    while time.time() - t < most:
        if test():
            print(f"     {what}: {time.time() - t:.0f} s", flush=True)
            return True
        time.sleep(2)
    return False


def clip(n, k):
    return next(c for c in home(n)["clips"] if c["id"] == k)


def main():
    os.makedirs(desk.MESSAGES)
    flyer = os.path.join(PROJECT, "..", "..", "design-systems", "the-forge")
    flyer = next(os.path.join(d, f) for d, _, fs in os.walk(flyer) for f in fs if f.lower().endswith((".jpg", ".png")))
    desk.choose = lambda kind: flyer if kind == "flyer" else film
    server.guard.open_folder = opened.append
    threading.Thread(target=desk.worker, daemon=True).start()
    threading.Thread(target=desk.watch_over, daemon=True).start()
    web = server.Desk(("127.0.0.1", PORT), server.Page)
    threading.Thread(target=web.serve_forever, daemon=True).start()

    # ---------- the page itself, and who may use it ----------
    s, d = ask("GET", "/")
    check("the page opens", s == 200 and b"<html" in d.lower(), s)
    check("its script and brand files open", ask("GET", "/app/main.js")[0] == 200, "")
    check("ping", ask("GET", "/api/ping") == (200, {"studio": "forge clips"}))
    s, d = ask("GET", "/api/health")
    check("health: every part is in place", s == 200 and len(d["checks"]) >= 8 and all(c["how"] == "ok" for c in d["checks"]), d)
    check("home starts empty", ask("GET", "/api/home")[1]["messages"] == [])
    check("another website is refused", ask("POST", "/api/space", {}, {"Origin": "https://example.com"})[0] == 403)
    check("another address is refused", ask("GET", "/api/home", head={"Host": "example.com"})[0] == 403)
    check("files outside the studio are refused", ask("GET", "/app/..%2Fdesk.py")[0] == 404)
    check("a message that is not there", ask("GET", "/api/message?name=nothing")[0] == 404)
    check("an unknown request", ask("POST", "/api/nothing", {"message": "x"})[0] == 404)

    # ---------- Forge look and adding ----------
    api("words", words=["Dahunsi", "Aradagun", "Dahunsi"])
    check("words", ask("GET", "/api/home")[1]["words"] == ["Dahunsi", "Aradagun"])
    api("flyer")
    f = ask("GET", "/api/home")[1]["flyer"]
    check("flyer", f and ask("GET", f)[0] == 200, f)
    s, d = api("space")
    check("space", s == 200 and d["free"] > 0 and "won" in d, d)
    os.makedirs(desk.saved_to(), exist_ok=True)
    api("reveal")
    check("reveal", opened == [desk.saved_to()], opened)
    s, d = api("check", link=LINK)
    check("check: a YouTube link", s == 200 and d["seconds"] == 19 and d["name"], d)
    s, d = api("check", link="https://example.com/video")
    check("check: a link from elsewhere is refused in words", s == 409 and "YouTube" in d["error"], d)
    s, d = api("pick")
    check("pick", s == 200 and d["file"] == film and d["seconds"] > 5, d)
    with open(film, "rb") as f:
        raw = f.read()
    s, d = ask("PUT", "/api/drop?name=" + quote("my message.mov"), raw=raw)
    check("drop: a video", s == 200 and os.path.exists(d["file"]), d)
    check("drop: something that is not a video", ask("PUT", "/api/drop?name=notes.txt", raw=b"hello")[0] == 409)
    dropped = d["file"]
    s, d = api("add", title="", file=dropped)
    check("add: no title is refused", s == 409, d)

    # ---------- a link, all the way to words ----------
    s, d = api("add", title="Link test", link=LINK, setup="hand")
    link = d.get("name")
    check("add: a link", s == 200 and link, d)
    ok = until(lambda: home(link)["ready"] or home(link)["error"], 900, "link fetched and read")
    check("a link is fetched and read", ok and home(link)["ready"], home(link))
    s, d = api("finish", message=link)
    check("finish: nothing is being recorded", s == 409 and "recorded" in d["error"], d)
    part = api("add", title="Part test", link=LINK, setup="hand", **{"from": "0:05", "to": "0:15"})[1]["name"]
    ok = until(lambda: home(part)["ready"] or home(part)["error"], 900, "part fetched and read")
    long = desk.note(part).get("length") or 0
    check("only the part asked for is fetched", ok and home(part)["ready"] and 9 <= long < 18, (long, home(part)))
    check("a start after the end is refused", api("add", title="x", link=LINK, setup="hand", **{"from": "5:00"})[0] == 409)

    # ---------- a stream that is live ----------
    if ON_AIR:
        s, d = api("check", link=ON_AIR)
        check("check: a live stream", s == 200 and d["live"] and d["height"], d)
        air = api("add", title="Live test", link=ON_AIR, setup="hand", back=1)[1]["name"]
        job = lambda: home(air)["job"] or {}                     # noqa: E731
        check("a live stream is recorded", until(lambda: job().get("secs", 0) >= 20 or home(air)["error"], 240, "20 seconds recorded") and not home(air)["error"], home(air))
        api("stop", message=air)
        until(lambda: not home(air)["job"], 60, "recording stopped")
        had = sum(p["long"] for p in desk.load(desk.at(air, "recording", "tape.json"))["parts"])
        check("stop keeps what is recorded", had >= 20 and home(air)["error"] == "Stopped.", (had, home(air)))
        api("resume", message=air)
        check("carry on goes on from there", until(lambda: job().get("secs", 0) > had, 240, "carried on"), (had, home(air)))
        api("finish", message=air)
        check("finish", job().get("ending") or job().get("kind") == "prep", home(air))
        if job().get("kind") == "record":
            api("finish", message=air)                           # twice: end it now
        ok = until(lambda: home(air)["ready"] or home(air)["error"], 900, "recording read")
        long = desk.note(air).get("length") or 0
        check("the recording is whole and read", ok and home(air)["ready"] and long > had and not os.path.exists(desk.at(air, "recording")), (had, long, home(air)))

    # ---------- a file, stopped, started again, read, and moments found ----------
    s, d = api("add", title="Api test", file=dropped, setup="teach", speaker="Revivalist Oluwanifemi Dahunsi", options={"pauses": True, "captions": True, "card": True})
    n = d.get("name")
    check("add: a file", s == 200 and n, d)
    until(lambda: (home(n)["job"] or {}).get("stage") not in (None, "Waiting its turn", "Starting"), 120, "work began")
    api("stop", message=n)
    ok = until(lambda: home(n)["job"] is None, 60, "stopped")
    check("stop", ok and home(n)["error"] == "Stopped.", home(n))
    check("resume", api("resume", message=n)[0] == 200 and home(n)["job"])
    ok = until(lambda: home(n)["ready"] and not home(n)["job"] or home(n)["error"], 1500, "read, and moments found")
    m = ask("GET", "/api/message?name=" + n)[1]
    check("the message is read", ok and len(m.get("words", [])) > 10, home(n))
    check("moments are found by Claude", m.get("how") == "words", {k: m.get(k) for k in ("how", "found")})
    words = m["words"]
    first = " ".join(w[0] for w in words[2:4])
    s, d = ask("GET", "/api/find?q=" + quote(first))
    check("find", s == 200 and any(x["message"] == n for x in d), (first, d))
    s, d = api("suggest", message=n, look="anything about money")
    ok = until(lambda: not home(n)["job"], 900, "looked again")
    check("suggest", s == 200 and ok and ask("GET", "/api/message?name=" + n)[1]["looks"] == 2 and not home(n)["error"], home(n)["error"])

    # ---------- one clip, from choice to post ----------
    last = next((i for i, w in enumerate(words) if w[2] - words[0][1] > 11), len(words) - 1)
    s, d = api("new", message=n, a=0, b=last)
    k = d.get("id")
    check("new", s == 200 and k and d["secs"] > 3, d)
    s, d = api("edit", message=n, clip=k, set={"title": "Api clip", "gold": [1], "headline": "Your money is God's money", "corrections": {"0": words[0][0]}})
    check("edit", s == 200 and d["title"] == "Api clip" and d["gold"] == [1] and d["cover"], d)
    check("edit: a broken change is refused", api("edit", message=n, clip=k, set={"gold": [99999]})[0] == 409)
    s, d = api("line", message=n, sermon="The Lord Is My Shepherd", speaker="Revivalist Oluwanifemi Dahunsi")
    check("line", s == 200 and ask("GET", "/api/message?name=" + n)[1]["sermon"] == "The Lord Is My Shepherd", d)
    api("crowd", message=n)
    c = ask("GET", "/api/message?name=" + n)[1]["crowd"]
    check("crowd", len(c) == 1 and ask("GET", c[0]["pic"])[1][:2] == b"\xff\xd8", c)
    s, d = api("preview", message=n, clip=k)
    ok = s == 200 and d["videos"] and d["crop"]
    check("preview", ok and ask("GET", d["videos"][0], head={"Range": "bytes=0-99"})[0] == 206, d)
    check("pictures of the message and the clip", all(ask("GET", p)[1][:2] == b"\xff\xd8" for p in (home(n)["pic"], clip(n, k)["pic"])))
    check("approve: not before it is cut", api("approve", message=n, clip=k)[0] == 409)
    check("save: not before it is approved", api("save", message=n, clip=k)[0] == 409)
    api("cut", message=n, clip=k, draft=False)
    until(lambda: (clip(n, k)["job"] or {}).get("stage") not in (None, "Waiting its turn", "Starting"), 120, "cut began")
    api("stopcut", message=n, clip=k)
    ok = until(lambda: clip(n, k)["job"] is None, 60, "cut stopped")
    check("stopcut", ok and clip(n, k)["state"] == "new", clip(n, k))
    api("cut", message=n, clip=k, draft=True)
    until(lambda: clip(n, k)["job"] is None, 1500, "quick copy")
    c = clip(n, k)
    check("cut: a quick copy", c["state"] == "review" and c["video"] and not c["final"], c)
    api("approve", message=n, clip=k)
    check("approve: the real one is cut by itself", (clip(n, k)["job"] or {}).get("kind") == "cut", clip(n, k))
    until(lambda: clip(n, k)["job"] is None, 2400, "full quality")
    c = clip(n, k)
    check("cut: full quality", c["final"] and c["state"] == "approved" and not c["fix"], {x: c[x] for x in ("state", "final", "fix", "error", "look")})
    s, d = ask("GET", c["video"], head={"Range": "bytes=0-999"})
    check("the finished video plays", s == 206 and len(d) == 1000 and b"ftyp" in d[:64], s)
    api("back", message=n, clip=k, note="Check the last word")
    check("back", clip(n, k)["state"] == "back", clip(n, k)["state"])
    api("again", message=n, clip=k)
    check("again", clip(n, k)["state"] == "review", clip(n, k)["state"])
    s, d = api("rewrite", message=n, clip=k)
    check("rewrite: post text from Claude", s == 200 and all(d["post"].values()), d)
    api("approve", message=n, clip=k)
    api("plan", message=n, clip=k, day="2027-01-03", hour="18:00")
    check("plan", clip(n, k)["state"] == "scheduled" and clip(n, k)["day"] == "2027-01-03", clip(n, k))
    s, d = api("save", message=n, clip=k)
    have = sorted(os.listdir(desk.saved_to()))
    check("save: video, cover and post text", s == 200 and len(have) == 3, have)
    api("posted", message=n, clip=k, posted=True)
    check("posted", clip(n, k)["state"] == "posted", clip(n, k)["state"])
    api("off", message=n, clip=k, off=True)
    check("off", all(c["id"] != k for c in home(n)["clips"]) and ask("GET", "/api/message?name=" + n)[1]["gone"])
    api("off", message=n, clip=k, off=False)
    check("off, and back on", clip(n, k)["id"] == k)
    if os.environ.get("KEEP_CLIP"):
        shutil.copy2(desk.at(n, "out", k + ".mp4"), os.environ["KEEP_CLIP"])

    missed = {*server.ASK, *server.MESSAGE, *server.CLIP} - called
    check("every request was called", not missed, missed)
    bad = [x for x, good in said if not good]
    print(f"\n{len(said) - len(bad)} of {len(said)} passed, {len(called)} requests called" + (f". FAILED: {', '.join(bad)}" if bad else ". Good to go."))
    return bool(bad)


if __name__ == "__main__":
    code = 1
    try:
        code = main()
    finally:
        for job in list(desk.queue):
            desk.guard.stop(job["proc"])
        shutil.rmtree(BOX, ignore_errors=True)
    sys.stdout.flush()
    os._exit(code)
