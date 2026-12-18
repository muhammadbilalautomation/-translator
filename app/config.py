"""Settings, stored in config.json next to the project root."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = ROOT / "config.json"

DEFAULTS = {
    # Audio devices: substring of the device name, or null for system default.
    "mic_device": None,                    # your real microphone
    "output_device": "CABLE Input",        # VB-Cable input (recorder uses "CABLE Output" as its mic)
    "whisper_model": "small",              # tiny/base/small/medium (CPU: small is a good balance)
    "whisper_compute": "int8",
    "piper_voice": "models/en_US-lessac-medium.onnx",
    "min_silence_ms": 600,                 # pause that ends a phrase
    "max_phrase_s": 12,                    # force-cut very long phrases
    "energy_threshold": 0.012,             # raise if background noise triggers phrases
    "save_raw_urdu": True,                 # keep Urdu mic track in recordings/ for the offline clone pass
    # Processes that mean "I'm recording / on a call"
    "watch_processes": ["obs64.exe", "Zoom.exe", "Teams.exe", "ms-teams.exe", "Camtasia.exe", "ScreenRec.exe"],
    "watch_interval_s": 3,
}


def load() -> dict:
    cfg = dict(DEFAULTS)
    if CONFIG_PATH.exists():
        cfg.update(json.loads(CONFIG_PATH.read_text(encoding="utf-8")))
    else:
        CONFIG_PATH.write_text(json.dumps(DEFAULTS, indent=2), encoding="utf-8")
    return cfg
