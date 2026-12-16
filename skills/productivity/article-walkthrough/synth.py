"""Narrate segments.json with Kokoro. Writes one WAV, prints cues [{id,start,end}] as JSON.

Usage: synth.py <segments.json> <out.wav> <voice>
Models: the ones `npx hyperframes tts` downloads to ~/.cache/hyperframes/tts (override with KOKORO_DIR).
Blocks are spread over a few worker processes (about 1.5x faster than one process using every core).
"""
import json
import os
import re
import sys
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import soundfile as sf

TTS_DIR = os.environ.get("KOKORO_DIR", os.path.expanduser("~/.cache/hyperframes/tts"))
THREADS = 3
SR = 24000
GAP = {"text": 0.35, "heading": 0.6}
model = None


def load(voice):
    global model, VOICE, LANG
    import onnxruntime as ort
    from kokoro_onnx import Kokoro

    opts = ort.SessionOptions()
    opts.intra_op_num_threads = THREADS
    session = ort.InferenceSession(f"{TTS_DIR}/models/kokoro-v1.0.onnx", opts, providers=["CPUExecutionProvider"])
    model = Kokoro.from_session(session, f"{TTS_DIR}/voices/voices-v1.0.bin")
    VOICE, LANG = voice, "en-gb" if voice.startswith("b") else "en-us"


def speak(text):
    """Kokoro caps one call at 510 phoneme tokens; halve at a space until each piece fits."""
    try:
        return model.create(text, voice=VOICE, speed=1.0, lang=LANG)[0]
    except IndexError:
        cut = text.rfind(" ", 0, len(text) // 2 + 1)
        cut = cut if cut > 0 else len(text) // 2
        return np.concatenate([speak(text[:cut]), speak(text[cut:])])


def narrate(text):
    sentences = filter(None, re.split(r"(?<=[.!?…])\s+(?=[\"“'(A-Z0-9])", text))
    return np.concatenate([speak(s) for s in sentences]).astype(np.float32)


if __name__ == "__main__":
    segments_path, wav_path, voice = sys.argv[1:4]
    segments = json.load(open(segments_path))
    workers = max(1, (os.cpu_count() or THREADS) // THREADS)
    audio, cues, total = [], [], 0
    with ProcessPoolExecutor(workers, initializer=load, initargs=(voice,)) as pool:
        for seg, samples in zip(segments, pool.map(narrate, [s["text"] for s in segments])):
            cues.append({"id": seg["id"], "start": round(total / SR, 3), "end": round((total + len(samples)) / SR, 3)})
            gap = np.zeros(int(GAP[seg["kind"]] * SR), dtype=np.float32)
            audio += [samples, gap]
            total += len(samples) + len(gap)
            print(f"\r[walkthrough] {len(cues)}/{len(segments)} blocks, {total / SR / 60:.1f} min", end="", file=sys.stderr)
    print(file=sys.stderr)
    sf.write(wav_path, np.concatenate(audio), SR)
    print(json.dumps(cues))
