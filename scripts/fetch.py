"""Step 0, only for links: bring a YouTube or Google Drive video into the message folder.

    python scripts/fetch.py <link> <message name>

Writes messages/<name>/source.mp4 (or .mkv, .mov) and records it in message.json. When message.json says "part": [from, to] in seconds, only
that part of a YouTube video is fetched, so a stream of five hours costs no more than the sermon in it. A camera file is always sharper than a
YouTube copy; use this only when the camera file is not at hand.
"""
import glob
import os
import sys

import stream
from common import MESSAGES, Live, die, load, run, save


def first_picture(path):
    """Sound can begin some seconds before the picture in a part. Reading starts where both are there."""
    out = run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "packet=pts_time", "-read_intervals", "%+#1", "-of", "csv=p=0", path], text=True).stdout
    try:
        return max(0.0, float(out.split()[0].strip(",")))
    except (IndexError, ValueError):
        return 0.0


def main():
    if len(sys.argv) < 3:
        die("usage: fetch.py <link> <message name>")
    link, folder = sys.argv[1], os.path.join(MESSAGES, sys.argv[2])
    try:
        import yt_dlp
    except ImportError:
        die("the link reader is not installed. Run: pip install -U yt-dlp")
    note = os.path.join(folder, "message.json")
    part = (load(note) if os.path.exists(note) else {}).get("part")
    live = Live(os.path.join(folder, "work"), job="fetch", stage="Getting that part of the video" if part else "Getting the video", done=0, total=0)

    def tell(d):
        size = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
        if d["status"] == "downloading" and live.due():
            live.last = live.state["at"]
            live.say(done=d.get("downloaded_bytes", 0), total=size, left=round(d.get("eta") or 0))
    opts = {"format": "bv*[height<=2160]+ba/b", "merge_output_format": "mp4/mkv", "outtmpl": os.path.join(folder, "source.%(ext)s"),
            "noplaylist": True, "progress_hooks": [tell], "quiet": True, "no_warnings": True, "noprogress": True}
    if part:
        opts["download_ranges"] = yt_dlp.utils.download_range_func(None, [tuple(part)])
    try:
        with yt_dlp.YoutubeDL(opts) as y:
            y.download([link])
    except yt_dlp.utils.DownloadError as e:
        why = str(e)
        if stream.refused(why):
            die(stream.BUSY)
        if "rivate" in why or "ermission" in why or "sign in" in why.lower():
            die("the link opens only for people with access. Share it with anyone who has the link, or choose the file instead.")
        die("the video could not be fetched. Check the link and the internet, or choose the file instead.\n" + why[-300:])
    got = [p for p in glob.glob(os.path.join(folder, "source.*")) if not p.endswith((".part", ".ytdl"))]
    if not got:
        die("the link gave no video")
    begins = first_picture(got[0]) if part else 0
    save(note, {**load(note), "source": got[0], **({"start": round(begins + 0.05, 2) if begins else None, "stop": None} if part else {})})
    live.say(stage="Video ready", finished=True)


if __name__ == "__main__":
    main()
