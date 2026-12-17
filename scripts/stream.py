"""A stream that is still live: what can be taken from it, and the reading of its pieces. record.py and the studio use it.

YouTube cuts a live stream into pieces of a few seconds, sound and picture apart, numbered alike. It keeps the last 30 seconds, or about the
last hour when the church left rewinding on.
"""
import gzip
import re
import time

TICK, WRAP = 90000, 1 << 33                                      # the clock inside the pieces: 90,000 a second, and it starts again after a day


BUSY = "YouTube is refusing this laptop for now: it has had many requests from here. Nothing is wrong with the link. Try again in an hour, or use the camera file."


def refused(why):
    """YouTube asks for proof of a person when one place asks too often. It passes by itself."""
    return bool(re.search(r"not a bot|too many requests|HTTP Error 429", why or "", re.I))


def get(url, tries=3):
    import urllib.error
    import urllib.request
    for n in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0", "Accept-Encoding": "gzip"}), timeout=20) as r:
                data = r.read()
                return gzip.decompress(data) if r.headers.get("Content-Encoding") == "gzip" else data      # the list of an hour is long: packed, it is small
        except OSError as e:
            if n == tries - 1 or (isinstance(e, urllib.error.HTTPError) and e.code in (403, 404, 410)):      # it has gone: asking again will not help
                raise
            time.sleep(1 + n)


def tracks(info, most=1080):
    """The picture (no taller than most) and the sound to record, from what yt-dlp says about the link. None when the stream cannot be
    recorded piece by piece."""
    have = [f for f in info.get("formats") or [] if str(f.get("protocol")).startswith("m3u8") and f.get("url")]
    film = [f for f in have if str(f.get("vcodec")).startswith("avc1") and (f.get("height") or 0) <= 1080]
    if not film:
        return None
    film = [f for f in film if (f.get("height") or 0) <= most] or [min(film, key=lambda f: f.get("height") or 0)]
    v = max(film, key=lambda f: ((f.get("height") or 0), (f.get("fps") or 0), (f.get("tbr") or 0)))
    alone = str(v.get("acodec")) in ("none", "None", "")
    sound = [f for f in have if str(f.get("vcodec")) == "none"]
    if alone and not sound:
        return None
    a = max(sound, key=lambda f: (f.get("quality") or 0, str(f["format_id"]))) if alone else None
    return {"v": v["url"], "a": a and a["url"], "height": v.get("height") or 0, "rate": (v.get("tbr") or 4000) * 125,
            "sizes": sorted({f.get("height") or 0 for f in have if str(f.get("vcodec")).startswith("avc1")})}


def pieces(url):
    """({number: address}, seconds in each, has the stream ended)"""
    text = get(url).decode("utf-8", "replace")
    first = int((re.search(r"MEDIA-SEQUENCE:(\d+)", text) or [0, 0])[1])
    every = [float(x) for x in re.findall(r"#EXTINF:([\d.]+)", text)]
    files = [x.strip() for x in text.splitlines() if x.strip() and not x.startswith("#")]
    return {first + n: u for n, u in enumerate(files)}, (sum(every) / len(every) if every else 5.0), "#EXT-X-ENDLIST" in text


def how_far_back(info):
    """Seconds already streamed that can still be had, and the tracks."""
    t = tracks(info)
    if not t:
        return 0, None
    have, each, _ = pieces(t["v"])
    return round(len(have) * each), t


def film_clock(data):
    """When the first picture of a piece is shown, on the stream's own clock."""
    for at in range(0, len(data) - 187, 188):
        p = data[at:at + 188]
        if p[0] != 0x47 or not p[1] & 0x40:                      # not the start of anything
            continue
        i = 4 + (1 + p[4] if p[3] & 0x20 else 0)
        if p[i:i + 3] == b"\x00\x00\x01" and 0xE0 <= p[i + 3] <= 0xEF and p[i + 7] & 0x80:
            b = p[i + 9:i + 14]
            return (b[0] >> 1 & 7) << 30 | b[1] << 22 | b[2] >> 1 << 15 | b[3] << 7 | b[4] >> 1
    return None


def sound_clock(data):
    """(when the sound of a piece starts, the bare sound, its length in seconds). Each piece carries a small label in front with the time on it."""
    at, clock = 0, None
    while data[at:at + 3] == b"ID3":
        size = data[at + 6] << 21 | data[at + 7] << 14 | data[at + 8] << 7 | data[at + 9]
        label = data[at + 10:at + 10 + size]
        k = label.find(b"transportStreamTimestamp\x00")
        if k >= 0:
            clock = int.from_bytes(label[k + 25:k + 33], "big") % WRAP
        at += 10 + size
    bare, i, n, rate = data[at:], 0, 0, 44100
    while i + 7 <= len(bare) and bare[i] == 0xFF and bare[i + 1] & 0xF0 == 0xF0:
        rate = (96000, 88200, 64000, 48000, 44100, 32000, 24000, 22050, 16000, 12000, 11025, 8000, 7350)[min(12, bare[i + 2] >> 2 & 15)]
        size = (bare[i + 3] & 3) << 11 | bare[i + 4] << 3 | bare[i + 5] >> 5
        if size < 7:
            break
        i, n = i + size, n + 1
    return clock, bare, n * 1024 / rate


def apart(a, b):
    """Seconds from b to a on the stream's clock, which starts again every day."""
    return ((a - b + WRAP // 2) % WRAP - WRAP // 2) / TICK
