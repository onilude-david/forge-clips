"""Tighter word times. prep.py runs this inside the WhisperX environment: align.py <speech.wav> <words.json>

Only start and end times change. A word it cannot place, or would move by more than two seconds, keeps its old time.
"""
import difflib
import json
import sys

import whisperx


def plain(t):
    return "".join(c for c in t.lower() if c.isalnum())


wav, path = sys.argv[1:3]
words = json.load(open(path, encoding="utf-8"))
segs, cur = [], []
for i, w in enumerate(words):
    cur.append(w)
    if len(cur) >= 30 or i + 1 == len(words) or words[i + 1]["s"] - w["e"] > 0.8:
        segs.append({"start": max(0, cur[0]["s"] - 0.2), "end": cur[-1]["e"] + 0.2, "text": " ".join(x["w"] for x in cur)})
        cur = []
model, meta = whisperx.load_align_model(language_code="en", device="cpu")
res = whisperx.align(segs, model, meta, whisperx.load_audio(wav), "cpu", return_char_alignments=False)
new = [w for s in res["segments"] for w in s.get("words", []) if "start" in w and "end" in w]
match = difflib.SequenceMatcher(a=[plain(w["w"]) for w in words], b=[plain(w["word"]) for w in new], autojunk=False)
moved = 0
for a, b, k in match.get_matching_blocks():
    for w, n in zip(words[a:a + k], new[b:b + k]):
        if abs(n["start"] - w["s"]) < 2 and abs(n["end"] - w["e"]) < 2 and n["end"] > n["start"]:
            w["s"], w["e"] = round(float(n["start"]), 3), round(float(n["end"]), 3)
            moved += 1
for a, b in zip(words, words[1:]):                               # keep the words in order
    b["s"] = max(b["s"], a["s"] + 0.01)
    a["e"] = min(max(a["e"], a["s"] + 0.02), max(b["s"], a["s"] + 0.02))
json.dump(words, open(path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print(f"  {moved} of {len(words)} word times tightened")
