"""English text -> speech with Piper (fast, runs fine on CPU)."""
import numpy as np
from piper import PiperVoice


class Speaker:
    def __init__(self, model_path: str):
        self.voice = PiperVoice.load(model_path)

    def synth(self, text: str):
        """Returns (float32 mono samples, sample_rate)."""
        parts, rate = [], None
        for chunk in self.voice.synthesize(text):   # piper-tts >= 1.3
            rate = chunk.sample_rate
            parts.append(chunk.audio_float_array)
        if not parts:
            return np.zeros(0, dtype=np.float32), 22050
        return np.concatenate(parts).astype(np.float32), rate
