"""Narrate segments.json. Writes raw mono float32 PCM at 24 kHz and cues [{id,start,end}] as JSON.

Usage: synth.py <segments.json> <out.pcm> <cues.json> '<voice entry from voices.json, as JSON>'
Each engine below is a generator: (texts, entry) -> one float32 array per text. walkthrough.mjs runs
this with the interpreter that voices.json names for the entry's engine. A new model family is one
more function here and one more `engines` entry there.
"""
import json
import os
import re
import sys

import numpy as np

SR = 24000
GAP = {"text": 0.35, "heading": 0.6}
SENTENCE = re.compile(r"(?<=[.!?…])\s+(?=[\"“'(A-Z0-9])")

# --- Kokoro: blocks spread over a few worker processes (about 1.5x faster than one using every core).
KOKORO_DIR = os.environ.get("KOKORO_DIR", os.path.expanduser("~/.cache/hyperframes/tts"))
THREADS = 3
kokoro = None


def kokoro_load(name):
    global kokoro, VOICE, LANG
    import onnxruntime as ort
    from kokoro_onnx import Kokoro

    opts = ort.SessionOptions()
    opts.intra_op_num_threads = THREADS
    session = ort.InferenceSession(f"{KOKORO_DIR}/models/kokoro-v1.0.onnx", opts, providers=["CPUExecutionProvider"])
    kokoro = Kokoro.from_session(session, f"{KOKORO_DIR}/voices/voices-v1.0.bin")
    VOICE, LANG = name, "en-gb" if name.startswith("b") else "en-us"


def kokoro_speak(text):
    """Kokoro caps one call at 510 phoneme tokens; halve at a space until each piece fits."""
    try:
        return kokoro.create(text, voice=VOICE, speed=1.0, lang=LANG)[0]
    except IndexError:
        cut = text.rfind(" ", 0, len(text) // 2 + 1)
        cut = cut if cut > 0 else len(text) // 2
        return np.concatenate([kokoro_speak(text[:cut]), kokoro_speak(text[cut:])])


def kokoro_narrate(text):
    return np.concatenate([kokoro_speak(s) for s in filter(None, SENTENCE.split(text))]).astype(np.float32)


def kokoro_all(texts, entry):
    from concurrent.futures import ProcessPoolExecutor

    workers = max(1, (os.cpu_count() or THREADS) // THREADS)
    with ProcessPoolExecutor(workers, initializer=kokoro_load, initargs=(entry["voice"],)) as pool:
        yield from pool.map(kokoro_narrate, texts)


# --- Qwen3-TTS: one model on the GPU, a paragraph per call so prosody spans the whole paragraph.
QWEN_CHARS = 900  # about a minute of speech; one call stops at 2048 tokens (~170 s)


def qwen_all(texts, entry):
    from mlx_audio.tts.utils import load_model

    model = load_model(entry["model"])
    for text in texts:
        chunks, cur = [], ""
        for s in filter(None, SENTENCE.split(text)):
            if cur and len(cur) + len(s) > QWEN_CHARS:
                chunks.append(cur)
                cur = ""
            cur = f"{cur} {s}".strip()
        chunks.append(cur)
        parts = [np.array(r.audio, dtype=np.float32) for c in chunks for r in model.generate(c, voice=entry["voice"], lang_code="en")]
        yield np.concatenate(parts)


ENGINES = {"kokoro": kokoro_all, "qwen3": qwen_all}

if __name__ == "__main__":
    segments_path, pcm_path, cues_path, entry = sys.argv[1:5]
    entry = json.loads(entry)
    segments = json.load(open(segments_path))
    narrate = ENGINES[entry["engine"]]
    cues, total = [], 0
    with open(pcm_path, "wb") as out:
        for seg, samples in zip(segments, narrate([s["text"] for s in segments], entry)):
            cues.append({"id": seg["id"], "start": round(total / SR, 3), "end": round((total + len(samples)) / SR, 3)})
            gap = np.zeros(int(GAP[seg["kind"]] * SR), dtype=np.float32)
            out.write(samples.tobytes() + gap.tobytes())
            total += len(samples) + len(gap)
            if len(cues) % 10 == 0 or len(cues) == len(segments):
                print(f"[walkthrough] {entry['id']}: {len(cues)}/{len(segments)} blocks, {total / SR / 60:.1f} min", file=sys.stderr)
    json.dump(cues, open(cues_path, "w"))
