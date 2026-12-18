# Urdu → English voice translator (100% local)

Speak Urdu → English voice comes out → your recorder saves English audio. No uploads.

## How it works
- **Live** (CPU-friendly): mic → phrase detection → Whisper (Urdu→English) → Piper voice → virtual cable.
  Expect ~2–6 s delay after each phrase, and a generic English voice.
- **Offline clone** (after recording): `app.offline` replaces a video's audio with English in **your own voice** (XTTS).
  Also saves the raw Urdu track in `recordings/` as a backup.
- **Watcher**: starts live mode automatically when OBS / Zoom / Teams etc. is running; stops when it closes.

## Using the app (no terminal)
Double-click the **Urdu to English** desktop shortcut (or `urdu2en.pyw`). An **EN** icon appears in the system tray
(grey = off, orange = waiting for OBS/Zoom, green = translating). Double-click it for Settings:
microphone, VB-Cable output, accuracy model, sensitivity, apps to watch, auto-start, start with Windows.
Right-click for Start/Stop, auto mode, "Convert a video (my voice)", and Quit. Errors go to `app.log`.

## Setup (once)
1. Install **VB-Cable** (free virtual audio cable): vb-audio.com/Cable
2. `powershell -ExecutionPolicy Bypass -File setup.ps1 -Autostart` (add `-Clone` for voice-clone mode, needs Python 3.11)
3. `.\.venv\Scripts\python -m app.devices` and put the right names in `config.json`
   (`mic_device` = your real mic, `output_device` = `CABLE Input`).
4. In **OBS / Zoom**: set the microphone to **CABLE Output**. Done — recordings and calls carry English audio.
   (To hear yourself, enable "Listen to this device" for CABLE Output in Windows Sound settings.)

## Run manually
```
.\.venv\Scripts\python -m app.live        # live, Ctrl+C to stop
.\.venv\Scripts\python -m app.watcher     # auto start/stop with recorder apps
.\.venv-clone\Scripts\python -m app.offline video.mp4 --voice voice_samples\me.wav
```

## Tips
- Speak in short sentences, pause between them. Quality improves with `whisper_model: "medium"` (slower).
- Noisy room: raise `energy_threshold` in `config.json`.
- Whisper's Urdu→English is good, not perfect; the offline pass (beam 5) is more accurate than live.
