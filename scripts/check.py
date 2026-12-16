"""Step 3: measure a finished clip against the standard. cut.py runs this by itself.

    python scripts/check.py <message name> <clip name>

Prints FIX (must be put right) and LOOK (a person decides), and saves out/<clip>-sheet.jpg, a contact sheet to judge by
eye. Passing is not the same as good: always look at the sheet and play the clip with sound.
"""
import os
import re
import subprocess
import sys

import cv2
import numpy as np

from common import MESSAGES, YUNET, H, W, die, here, load, probe, read_frames, save


def main():
    if len(sys.argv) < 3:
        die("usage: check.py <message name> <clip name>")
    out = os.path.join(MESSAGES, sys.argv[1], "out")
    rep = load(os.path.join(out, sys.argv[2] + ".report.json"))
    path, fix, look = here(rep["file"], out), [], []
    i = probe(path)
    if not rep["draft"] and (i["w"], i["h"]) != (W, H):
        fix.append(f"size is {i['w']}x{i['h']}, not {W}x{H}")
    if abs(i["dur"] - rep["seconds"] - rep["card_seconds"]) > 0.25:
        fix.append(f"the file is {i['dur']:.2f} s but the cut is {rep['seconds'] + rep['card_seconds']:.2f} s")
    log = subprocess.run(["ffmpeg", "-nostats", "-i", path, "-vf", "blackdetect=d=0.2:pix_th=0.06,freezedetect=n=-58dB:d=0.7", "-af",
                          "ebur128=peak=true", "-f", "null", "-"], capture_output=True, text=True, encoding="utf-8", errors="replace").stderr
    lufs, peak = float(re.findall(r"I:\s+(-?[\d.]+) LUFS", log)[-1]), float(re.findall(r"Peak:\s+(-?[\d.]+)", log)[-1])
    if abs(lufs + 14) > 1:
        fix.append(f"loudness is {lufs} LUFS, should be -14")
    if peak > -1:
        fix.append(f"sound peaks at {peak} dB, should stay under -1")
    for t in re.findall(r"black_start:([\d.]+)", log):
        if float(t) < rep["said"]:
            fix.append(f"black picture at {float(t):.1f} s")
    for t in re.findall(r"freeze_start: ([\d.]+)", log):
        if float(t) < rep["said"] - 0.4:
            fix.append(f"frozen picture at {float(t):.1f} s")
    if not 20 <= rep["said"] <= 180:
        look.append(f"{rep['said']:.0f} s long; the standard is 30 to 150")
    for s in rep["shots"]:
        if s["seconds"] > 7.5:
            look.append(f"one shot holds {s['seconds']:.1f} s from {s['at']:.1f} s")
    if rep["enlarge"] > 1.8:
        look.append(f"the tight shot is enlarged {rep['enlarge']} times: check it is not soft (a 4K recording fixes this)")
    if rep["face_found"] < 0.7:
        look.append(f"his face was found in only {rep['face_found']:.0%} of the recording: check the framing")
    if rep["parts"] > 1:
        look.append("joined from more than one place: confirm it still says what he said")
    g = rep["colour"]["skin_g_to_r"]
    if g is not None and not 0.52 <= g <= 0.78:
        look.append(f"skin colour before the grade reads {g} (normal is about 0.58 to 0.70): check for a colour cast")
    if rep["unclear"]:
        fix.append("listen to these words, then add them to \"corrections\" or \"checked\": "
                   + ", ".join(f"{u['i']} \"{u['word']}\" at {u['at']} s" for u in rep["unclear"]))
    for s in rep["scripture"]:
        look.append(f"confirm the reference {s}")
    if rep["sound"].get("voice_tool") is False:
        look.append("his voice was not separated from the instruments, because the voice tool is missing or stopped: see This laptop, in Forge look")
    if not rep["cover"]:
        look.append("no cover picture set")

    # His face against the caption, and the contact sheet
    sw, sh = 360, 640
    det = cv2.FaceDetectorYN.create(YUNET, "", (sw, sh), 0.7, 0.3, 20)
    times = sorted({0.0, *(s["at"] + 0.1 for s in rep["shots"]), *np.arange(1.5, rep["said"], 2.5), rep["said"] + 0.75, rep["said"] + 1.1, i["dur"] - 0.3})
    times = [t for n, t in enumerate(times) if n == 0 or t - times[n - 1] > 0.3]
    tiles, hits = [], []
    for t in times:
        fr = next(read_frames(path, min(t, i["dur"] - 0.1), 1, sw, sh, rep["fps"], f"scale={sw}:{sh}")).copy()
        _, faces = det.detect(fr)
        if t < rep["seconds"] and any(c["s"] <= t < c["e"] for c in rep["captions"]):
            for x, y, w, h in [r[:4] for r in (faces if faces is not None else [])]:
                if h > 25 and y < sh * 0.60 and y + h > sh * 0.562:
                    hits.append(t)
        cv2.putText(fr, f"{t:.1f}", (6, 20), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 255), 2)
        tiles.append(fr)
    if hits:
        fix.append("the caption touches a face at " + ", ".join(f"{t:.1f} s" for t in hits))
    while len(tiles) % 8:
        tiles.append(np.zeros((sh, sw, 3), np.uint8))
    sheet = os.path.join(out, sys.argv[2] + "-sheet.jpg")
    grid = np.vstack([np.hstack(tiles[n:n + 8]) for n in range(0, len(tiles), 8)])
    ok, buf = cv2.imencode(".jpg", cv2.resize(grid, None, fx=0.62, fy=0.62, interpolation=cv2.INTER_AREA), [cv2.IMWRITE_JPEG_QUALITY, 88])
    with open(sheet, "wb") as f:
        f.write(buf.tobytes())

    save(os.path.join(out, sys.argv[2] + ".report.json"), {**rep, "fix": fix, "look": look, "lufs": lufs, "peak": peak})
    sizes = [s["size"] for s in rep["shots"]]
    print(f"\n{rep['clip']}: {rep['seconds']:.1f} s, {len(sizes)} shots ({', '.join(f'{sizes.count(k)} {k}' for k in ('tight', 'medium', 'wide'))}), "
          f"{rep['pauses_shortened']} pauses shortened, {lufs} LUFS, peak {peak} dB")
    for m in fix:
        print("  FIX  " + m)
    for m in look:
        print("  LOOK " + m)
    print(f"  {'Not ready.' if fix else 'Measurements pass.'} Judge it by eye: {sheet}")
    sys.exit(1 if fix else 0)


if __name__ == "__main__":
    main()
