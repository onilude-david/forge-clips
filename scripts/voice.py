"""His voice apart from the instruments. cut.py runs this inside the voice tool's own Python: voice.py <in.wav> <out.wav>

Demucs by Meta, on this computer. Writes only the voice, the same length as what went in. cut.py decides how much of the
rest to leave under it.
"""
import os
import sys
import wave
from unittest.mock import MagicMock

HOME = os.path.join(os.path.expanduser("~"), ".cache", "forge-voice")
sys.path.insert(0, os.path.join(HOME, "lib"))
sys.modules["submitit"] = MagicMock()   # only for training on a server cluster

import julius                                                    # noqa: E402
import numpy as np                                               # noqa: E402
import torch                                                     # noqa: E402
from demucs.apply import apply_model                             # noqa: E402
from demucs.states import load_model                             # noqa: E402

src, out = sys.argv[1:3]
model = load_model(torch.load(os.path.join(HOME, "htdemucs.th"), map_location="cpu", weights_only=False)).eval()   # Meta's own file, checked on download
with wave.open(src) as f:
    rate, n = f.getframerate(), f.getnframes()
    y = torch.from_numpy(np.frombuffer(f.readframes(n), np.int16).astype(np.float32) / 32768)
x = julius.resample_frac(y[None], rate, model.samplerate).repeat(2, 1)
mid, spread = x.mean(), x.std() + 1e-8
with torch.inference_mode():
    got = apply_model(model, ((x - mid) / spread)[None], shifts=1, split=True, overlap=0.25, progress=False)[0]
v = got[model.sources.index("vocals")].mean(0, keepdim=True) * spread
v = julius.resample_frac(v, model.samplerate, rate)[0][:n].numpy()
v = np.pad(v, (0, n - len(v)))
with wave.open(out, "wb") as f:
    f.setnchannels(1), f.setsampwidth(2), f.setframerate(rate)
    f.writeframes((np.clip(v, -1, 1) * 32767).astype(np.int16).tobytes())
