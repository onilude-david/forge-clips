"""Step 0, only for links: bring a YouTube or Google Drive video into the message folder.

    python scripts/fetch.py <link> <message name>

Writes messages/<name>/source.mp4 (or .mkv, .mov) and records it in message.json. A camera file is always sharper than a
YouTube copy; use this only when the camera file is not at hand.
"""
import glob
import os
import sys

from common import PROJECT, Live, die, load, save


def main():
    if len(sys.argv) < 3:
        die("usage: fetch.py <link> <message name>")
    link, folder = sys.argv[1], os.path.join(PROJECT, "messages", sys.argv[2])
    try:
        import yt_dlp
    except ImportError:
        die("the link reader is not installed. Run: pip install -U yt-dlp")
    live = Live(os.path.join(folder, "work"), job="fetch", stage="Getting the video", done=0, total=0)

    def tell(d):
        size = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
        if d["status"] == "downloading" and live.due():
            live.last = live.state["at"]
            live.say(done=d.get("downloaded_bytes", 0), total=size, left=round(d.get("eta") or 0))
    opts = {"format": "bv*[height<=2160]+ba/b", "merge_output_format": "mp4/mkv", "outtmpl": os.path.join(folder, "source.%(ext)s"),
            "noplaylist": True, "progress_hooks": [tell], "quiet": True, "no_warnings": True, "noprogress": True}
    try:
        with yt_dlp.YoutubeDL(opts) as y:
            y.download([link])
    except yt_dlp.utils.DownloadError as e:
        why = str(e)
        if "rivate" in why or "ermission" in why or "sign in" in why.lower():
            die("the link opens only for people with access. Share it with anyone who has the link, or choose the file instead.")
        die("the video could not be fetched. Check the link and the internet, or choose the file instead.\n" + why[-300:])
    got = [p for p in glob.glob(os.path.join(folder, "source.*")) if not p.endswith((".part", ".ytdl"))]
    if not got:
        die("the link gave no video")
    note = os.path.join(folder, "message.json")
    save(note, {**load(note), "source": got[0]})
    live.say(stage="Video ready", finished=True)


if __name__ == "__main__":
    main()
