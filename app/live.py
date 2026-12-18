"""Live pipeline: mic -> phrase detection -> Urdu->English -> Piper -> virtual cable."""
import queue
import threading
import time
import wave
from datetime import datetime

import numpy as np
import sounddevice as sd

from . import config
from .asr import Translator
from .tts_piper import Speaker

SR = 16000
BLOCK = 512  # 32 ms


def find_device(name, kind):
    """kind: 'input' or 'output'. name=None -> system default."""
    if not name:
        return None
    key = f"max_{kind}_channels"
    for i, d in enumerate(sd.query_devices()):
        if name.lower() in d["name"].lower() and d[key] > 0:
            return i
    raise RuntimeError(f"No {kind} audio device matching '{name}'. Run: python -m app.devices")


class LiveTranslator:
    def __init__(self, cfg=None, on_text=None):
        self.cfg = cfg or config.load()
        self.on_text = on_text          # optional callback(str) for the UI
        self.running = threading.Event()
        self.blocks = queue.Queue()
        self.phrases = queue.Queue()
        self.threads = []
        self.stream = None
        self.asr = None
        self.tts = None
        self.wav = None

    # ---- lifecycle -------------------------------------------------
    def start(self):
        if self.running.is_set():
            return
        c = self.cfg
        print("[live] loading models...")
        self.asr = self.asr or Translator(c["whisper_model"], c["whisper_compute"])
        self.tts = self.tts or Speaker(str(config.ROOT / c["piper_voice"]))
        self.out_dev = find_device(c["output_device"], "output")
        in_dev = find_device(c["mic_device"], "input")

        if c["save_raw_urdu"]:
            rec = config.ROOT / "recordings"
            rec.mkdir(exist_ok=True)
            self.wav = wave.open(str(rec / f"urdu_{datetime.now():%Y%m%d_%H%M%S}.wav"), "wb")
            self.wav.setnchannels(1); self.wav.setsampwidth(2); self.wav.setframerate(SR)

        self.running.set()
        self.stream = sd.InputStream(samplerate=SR, channels=1, dtype="float32",
                                     blocksize=BLOCK, device=in_dev, callback=self._on_audio)
        self.stream.start()
        for fn in (self._segment_loop, self._work_loop):
            t = threading.Thread(target=fn, daemon=True)
            t.start()
            self.threads.append(t)
        print("[live] running - speak Urdu, English goes to", c["output_device"])

    def stop(self):
        if not self.running.is_set():
            return
        self.running.clear()
        if self.stream:
            self.stream.stop(); self.stream.close(); self.stream = None
        if self.wav:
            self.wav.close(); self.wav = None
        self.threads.clear()
        print("[live] stopped")

    # ---- stages ----------------------------------------------------
    def _on_audio(self, indata, frames, t, status):
        self.blocks.put(indata[:, 0].copy())

    def _segment_loop(self):
        c = self.cfg
        silence_blocks = int(c["min_silence_ms"] / 1000 * SR / BLOCK)
        max_blocks = int(c["max_phrase_s"] * SR / BLOCK)
        cur, quiet = [], 0
        while self.running.is_set():
            try:
                b = self.blocks.get(timeout=0.2)
            except queue.Empty:
                continue
            if self.wav:
                self.wav.writeframes((np.clip(b, -1, 1) * 32767).astype(np.int16).tobytes())
            loud = float(np.sqrt(np.mean(b * b))) > c["energy_threshold"]
            if loud:
                cur.append(b); quiet = 0
            elif cur:
                cur.append(b); quiet += 1
                if quiet >= silence_blocks:
                    self._emit(cur); cur, quiet = [], 0
            if len(cur) >= max_blocks:
                self._emit(cur); cur, quiet = [], 0

    def _emit(self, blocks):
        audio = np.concatenate(blocks)
        if len(audio) > SR * 0.4:      # ignore clicks / very short noises
            self.phrases.put(audio)

    def _work_loop(self):
        while self.running.is_set():
            try:
                audio = self.phrases.get(timeout=0.2)
            except queue.Empty:
                continue
            t0 = time.time()
            try:
                text = self.asr.urdu_to_english(audio)
                if not text:
                    continue
                wav, rate = self.tts.synth(text)
                self._play(wav, rate)
                print(f"[{time.time()-t0:4.1f}s] {text}")
                if self.on_text:
                    self.on_text(f"[{time.time()-t0:4.1f}s] {text}")
            except Exception as e:  # keep the service alive on any single failure
                print("[live] error:", e)

    def _play(self, wav, rate):
        info = sd.query_devices(self.out_dev if self.out_dev is not None else sd.default.device[1])
        dev_rate = int(info["default_samplerate"])
        if rate != dev_rate:
            n = int(len(wav) * dev_rate / rate)
            wav = np.interp(np.linspace(0, len(wav) - 1, n), np.arange(len(wav)), wav).astype(np.float32)
        sd.play(wav, dev_rate, device=self.out_dev, blocking=True)


if __name__ == "__main__":
    lt = LiveTranslator()
    lt.start()
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        lt.stop()
