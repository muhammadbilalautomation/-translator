"""Urdu speech -> English text using faster-whisper (local, CPU friendly)."""
import numpy as np
from faster_whisper import WhisperModel


class Translator:
    def __init__(self, model="small", compute="int8"):
        self.model = WhisperModel(model, device="auto", compute_type=compute)

    def urdu_to_english(self, audio_16k: np.ndarray) -> str:
        segments, _ = self.model.transcribe(
            audio_16k.astype(np.float32),
            language="ur",
            task="translate",          # Whisper's built-in speech -> English translation
            beam_size=1,               # fastest; raise to 5 for quality
            vad_filter=False,
            condition_on_previous_text=False,
        )
        return " ".join(s.text.strip() for s in segments).strip()

    def segments(self, path: str):
        """Offline use: timestamped English segments for a whole file."""
        segs, _ = self.model.transcribe(
            path, language="ur", task="translate", beam_size=5,
            vad_filter=True, condition_on_previous_text=False,
        )
        return [(s.start, s.end, s.text.strip()) for s in segs if s.text.strip()]
