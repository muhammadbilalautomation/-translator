"""Offline pass: replace a video's Urdu audio with English in YOUR cloned voice.

    python -m app.offline input.mp4 --voice voice_samples/me.wav [-o out.mp4]

Run this in the Python 3.11 venv that has requirements-clone.txt installed.
Works on CPU (slow: expect roughly 1-3x the video length); fast with an NVIDIA GPU.
"""
import argparse
import subprocess
import tempfile
from pathlib import Path

import numpy as np
import soundfile as sf

from . import config

XTTS_RATE = 24000
MAX_SPEEDUP = 1.6


def run(cmd):
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def speed_up(wav, factor):
    """Time-compress with ffmpeg atempo (keeps pitch)."""
    with tempfile.TemporaryDirectory() as d:
        a, b = Path(d, "a.wav"), Path(d, "b.wav")
        sf.write(a, wav, XTTS_RATE)
        run(["ffmpeg", "-y", "-i", str(a), "-filter:a", f"atempo={factor:.3f}", str(b)])
        out, _ = sf.read(b, dtype="float32")
        return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("video")
    ap.add_argument("--voice", required=True, help="10-30 s clean WAV of your voice")
    ap.add_argument("-o", "--out")
    ap.add_argument("--keep-bg", type=float, default=0.0,
                    help="0-1: keep this much of the original audio underneath (default 0 = silent)")
    a = ap.parse_args()

    from TTS.api import TTS  # heavy import, only needed here
    from .asr import Translator

    video = Path(a.video)
    out = Path(a.out) if a.out else video.with_name(video.stem + "_en.mp4")
    cfg = config.load()

    with tempfile.TemporaryDirectory() as d:
        src = Path(d, "src.wav")
        run(["ffmpeg", "-y", "-i", str(video), "-ac", "1", "-ar", "16000", str(src)])
        total_s = sf.info(src).duration

        print("[1/3] Urdu -> English text ...")
        segs = Translator(cfg["whisper_model"] if cfg["whisper_model"] != "tiny" else "small",
                          cfg["whisper_compute"]).segments(str(src))
        if not segs:
            raise SystemExit("No speech found.")

        print(f"[2/3] Cloning voice for {len(segs)} segments ...")
        tts = TTS("tts_models/multilingual/multi-dataset/xtts_v2")
        timeline = np.zeros(int((total_s + 5) * XTTS_RATE), dtype=np.float32)
        for i, (start, end, text) in enumerate(segs):
            wav = np.asarray(tts.tts(text=text, speaker_wav=a.voice, language="en"), dtype=np.float32)
            next_start = segs[i + 1][0] if i + 1 < len(segs) else total_s + 5
            room = max(next_start - start - 0.1, 0.5)          # seconds available
            dur = len(wav) / XTTS_RATE
            if dur > room:
                wav = speed_up(wav, min(dur / room, MAX_SPEEDUP))
            s = int(start * XTTS_RATE)
            timeline[s:s + len(wav)] += wav[: len(timeline) - s]
            print(f"   {i+1}/{len(segs)}  {text[:60]}")

        mix = Path(d, "english.wav")
        peak = float(np.max(np.abs(timeline))) or 1.0
        sf.write(mix, timeline / max(peak, 1.0), XTTS_RATE)

        print("[3/3] Muxing ...")
        if a.keep_bg > 0:
            run(["ffmpeg", "-y", "-i", str(video), "-i", str(mix), "-filter_complex",
                 f"[0:a]volume={a.keep_bg}[bg];[bg][1:a]amix=inputs=2:duration=longest[a]",
                 "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", str(out)])
        else:
            run(["ffmpeg", "-y", "-i", str(video), "-i", str(mix),
                 "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac", "-shortest", str(out)])
    print("Done ->", out)


if __name__ == "__main__":
    main()
