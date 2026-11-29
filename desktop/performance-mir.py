"""Read one JSON PCM window per line and return its spectral centroid in Hz."""
import base64
import json
import sys

import librosa
import numpy as np


def centroid(pcm: str, sample_rate: float) -> float:
    samples = np.frombuffer(base64.b64decode(pcm, validate=True), dtype="<f4")
    if not 2 <= samples.size <= 65536 or not np.isfinite(samples).all():
        raise ValueError("Invalid audio analysis window")
    if not np.isfinite(sample_rate) or sample_rate <= 0:
        raise ValueError("Invalid audio sample rate")
    value = librosa.feature.spectral_centroid(
        y=samples, sr=sample_rate, n_fft=samples.size, center=False
    )
    return float(value[0, 0])


for line in sys.stdin:
    frame = json.loads(line)
    result = centroid(frame["pcm"], frame["sampleRate"])
    print(json.dumps({"centroidHz": result, "centroidPosition": frame["position"]},
                     allow_nan=False), flush=True)
