"""Desktop app: tray icon + settings window. No terminal needed.

Start it with urdu2en.pyw (double-click / desktop shortcut / Windows startup).
"""
import json
import os
import socket
import subprocess
import sys
import threading
import time
import tkinter as tk
import winreg
from tkinter import filedialog, messagebox, ttk

import psutil
import pystray
import sounddevice as sd
from PIL import Image, ImageDraw, ImageFont

from . import config
from .live import LiveTranslator

APP = "Urdu to English"
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN_NAME = "Urdu2En"
LOCK_PORT = 47653
MODELS = ["tiny", "base", "small", "medium"]
COLORS = {"idle": (120, 120, 120), "live": (30, 170, 70), "wait": (230, 160, 20)}


def make_icon(state):
    img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.ellipse((2, 2, 62, 62), fill=COLORS[state] + (255,))
    try:
        font = ImageFont.truetype("arialbd.ttf", 30)
    except OSError:
        font = ImageFont.load_default()
    d.text((32, 33), "EN", fill=(255, 255, 255, 255), font=font, anchor="mm")
    return img


def list_devices(kind):
    key = f"max_{kind}_channels"
    return [d["name"] for d in sd.query_devices()
            if d["hostapi"] == 0 and d[key] > 0
            and "Sound Mapper" not in d["name"] and "Primary" not in d["name"]]


def autostart_enabled():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
            winreg.QueryValueEx(k, RUN_NAME)
            return True
    except OSError:
        return False


def set_autostart(on):
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
        if on:
            py = str(config.ROOT / ".venv" / "Scripts" / "pythonw.exe")
            winreg.SetValueEx(k, RUN_NAME, 0, winreg.REG_SZ, f'"{py}" "{config.ROOT / "urdu2en.pyw"}"')
        else:
            try:
                winreg.DeleteValue(k, RUN_NAME)
            except OSError:
                pass


class TrayApp:
    def __init__(self):
        self.cfg = config.load()
        self.live = None
        self.busy = False
        self.by_watcher = False
        self.retry_at = 0.0
        self.win = None
        self.logbox = None
        self.log_lines = []
        self.root = tk.Tk()
        self.root.withdraw()
        self.icon = pystray.Icon("urdu2en", make_icon("idle"), APP, menu=self._menu())

    # ---------- state ----------
    @property
    def running(self):
        return self.live is not None and self.live.running.is_set()

    def refresh(self):
        state = "live" if self.running else ("wait" if self.cfg.get("auto_mode") else "idle")
        self.icon.icon = make_icon(state)
        self.icon.title = APP + (" - ON" if self.running else " - off")
        self.icon.update_menu()
        self.root.after(0, self._sync_window)

    def _ui(self, fn):
        self.root.after(0, fn)

    def on_text(self, line):
        self.log_lines = (self.log_lines + [line])[-200:]
        self._ui(self._sync_log)

    # ---------- start / stop ----------
    def start_live(self, by_watcher=False):
        if self.busy or self.running:
            return
        self.busy = True
        self.by_watcher = by_watcher

        def job():
            try:
                if self.live is None:
                    self.live = LiveTranslator(self.cfg, on_text=self.on_text)
                self.live.cfg = self.cfg
                self.live.start()
                self.icon.notify("Translation is ON - speak Urdu.", APP)
            except Exception as e:
                self.live = None
                print("[app] start failed:", e)
                self.retry_at = time.time() + 30
                if not by_watcher:
                    self._ui(lambda: messagebox.showerror(APP, f"Could not start:\n{e}"))
            finally:
                self.busy = False
                self.refresh()
        threading.Thread(target=job, daemon=True).start()

    def stop_live(self):
        if self.running:
            self.live.stop()
        self.by_watcher = False
        self.refresh()

    def toggle(self, *_):
        (self.stop_live if self.running else self.start_live)()

    # ---------- auto mode (watch recorder apps) ----------
    def watch_loop(self):
        while True:
            time.sleep(self.cfg.get("watch_interval_s", 3))
            if not self.cfg.get("auto_mode") or self.busy:
                continue
            watch = {n.strip().lower() for n in self.cfg["watch_processes"] if n.strip()}
            names = set()
            for p in psutil.process_iter(["name"]):
                try:
                    names.add((p.info["name"] or "").lower())
                except psutil.Error:
                    pass
            active = bool(watch & names)
            if active and not self.running and time.time() >= self.retry_at:
                self.start_live(by_watcher=True)
            elif not active and self.running and self.by_watcher:
                self.stop_live()

    # ---------- tray menu ----------
    def _menu(self):
        M, I = pystray.Menu, pystray.MenuItem
        return M(
            I("Settings...", lambda *_: self._ui(self.open_settings), default=True),
            I(lambda item: "Stop translation" if self.running else "Start translation", self.toggle),
            I("Start automatically with OBS / Zoom", self._toggle_auto,
              checked=lambda item: bool(self.cfg.get("auto_mode"))),
            M.SEPARATOR,
            I("Convert a video (my voice)...", lambda *_: self._ui(self.convert_video)),
            I("Open recordings folder", lambda *_: os.startfile(config.ROOT / "recordings")),
            M.SEPARATOR,
            I("Quit", self.quit),
        )

    def _toggle_auto(self, *_):
        self.cfg["auto_mode"] = not self.cfg.get("auto_mode")
        self.save_cfg()
        self.refresh()

    def save_cfg(self):
        config.CONFIG_PATH.write_text(json.dumps(self.cfg, indent=2), encoding="utf-8")

    def quit(self, *_):
        self.stop_live()
        self.icon.stop()
        self._ui(self.root.quit)

    # ---------- settings window ----------
    def open_settings(self):
        if self.win and self.win.winfo_exists():
            self.win.deiconify(); self.win.lift(); self.win.focus_force()
            return
        w = self.win = tk.Toplevel(self.root)
        w.title(APP)
        w.geometry("560x560")
        pad = {"padx": 10, "pady": 4}
        f = ttk.Frame(w, padding=10)
        f.pack(fill="both", expand=True)
        f.columnconfigure(1, weight=1)

        mics = ["(system default)"] + list_devices("input")
        outs = list_devices("output")
        self.v_mic = tk.StringVar(value=self.cfg["mic_device"] or mics[0])
        self.v_out = tk.StringVar(value=self.cfg["output_device"] or "")
        self.v_model = tk.StringVar(value=self.cfg["whisper_model"])
        self.v_thr = tk.DoubleVar(value=self.cfg["energy_threshold"])
        self.v_apps = tk.StringVar(value=", ".join(self.cfg["watch_processes"]))
        self.v_auto = tk.BooleanVar(value=bool(self.cfg.get("auto_mode")))
        self.v_boot = tk.BooleanVar(value=autostart_enabled())
        self.v_raw = tk.BooleanVar(value=bool(self.cfg["save_raw_urdu"]))

        rows = [
            ("Microphone", ttk.Combobox(f, textvariable=self.v_mic, values=mics, state="readonly")),
            ("English output (VB-Cable)", ttk.Combobox(f, textvariable=self.v_out, values=outs)),
            ("Accuracy (model)", ttk.Combobox(f, textvariable=self.v_model, values=MODELS, state="readonly")),
            ("Mic sensitivity (lower = more sensitive)",
             ttk.Scale(f, from_=0.003, to=0.05, variable=self.v_thr)),
            ("Watch apps", ttk.Entry(f, textvariable=self.v_apps)),
        ]
        for i, (label, widget) in enumerate(rows):
            ttk.Label(f, text=label).grid(row=i, column=0, sticky="w", **pad)
            widget.grid(row=i, column=1, sticky="ew", **pad)
        r = len(rows)
        for text, var in [("Start automatically when OBS / Zoom / Teams opens", self.v_auto),
                          ("Start this app with Windows", self.v_boot),
                          ("Save my raw Urdu audio (for voice-clone pass)", self.v_raw)]:
            ttk.Checkbutton(f, text=text, variable=var).grid(row=r, column=0, columnspan=2, sticky="w", **pad)
            r += 1

        bar = ttk.Frame(f)
        bar.grid(row=r, column=0, columnspan=2, sticky="ew", pady=8)
        ttk.Button(bar, text="Save", command=self.apply_settings).pack(side="left", padx=4)
        self.btn = ttk.Button(bar, text="Start", command=self.toggle)
        self.btn.pack(side="left", padx=4)
        self.status = ttk.Label(bar, text="")
        self.status.pack(side="left", padx=10)
        r += 1
        ttk.Label(f, text="Live translation (English):").grid(row=r, column=0, columnspan=2, sticky="w", **pad)
        f.rowconfigure(r + 1, weight=1)
        self.logbox = tk.Text(f, height=10, state="disabled", wrap="word")
        self.logbox.grid(row=r + 1, column=0, columnspan=2, sticky="nsew", **pad)
        ttk.Label(f, text="Tip: in OBS / Zoom choose  CABLE Output  as the microphone.",
                  foreground="#555").grid(row=r + 2, column=0, columnspan=2, sticky="w", **pad)
        w.protocol("WM_DELETE_WINDOW", w.withdraw)   # closing hides it; app stays in the tray
        self._sync_window(); self._sync_log()

    def _sync_window(self):
        if self.win and self.win.winfo_exists():
            self.btn.config(text="Stop" if self.running else ("Starting..." if self.busy else "Start"))
            self.status.config(text="ON" if self.running else ("loading models..." if self.busy else "off"))

    def _sync_log(self):
        if self.logbox and self.logbox.winfo_exists():
            self.logbox.config(state="normal")
            self.logbox.delete("1.0", "end")
            self.logbox.insert("end", "\n".join(self.log_lines))
            self.logbox.see("end")
            self.logbox.config(state="disabled")

    def apply_settings(self):
        old = (self.cfg["whisper_model"], self.cfg["piper_voice"])
        mic = self.v_mic.get()
        self.cfg.update(
            mic_device=None if mic.startswith("(") else mic,
            output_device=self.v_out.get() or None,
            whisper_model=self.v_model.get(),
            energy_threshold=round(float(self.v_thr.get()), 4),
            watch_processes=[a.strip() for a in self.v_apps.get().split(",") if a.strip()],
            auto_mode=self.v_auto.get(),
            save_raw_urdu=self.v_raw.get(),
        )
        self.save_cfg()
        try:
            set_autostart(self.v_boot.get())
        except OSError as e:
            messagebox.showwarning(APP, f"Could not change Windows startup:\n{e}")
        was_running = self.running
        if was_running:
            self.stop_live()
        if old != (self.cfg["whisper_model"], self.cfg["piper_voice"]):
            self.live = None        # reload models with the new choice
        if was_running:
            self.start_live()
        self.refresh()
        self.status.config(text="saved")

    # ---------- offline voice-clone conversion ----------
    def convert_video(self):
        py = config.ROOT / ".venv-clone" / "Scripts" / "python.exe"
        if not py.exists():
            messagebox.showinfo(APP, "Voice-clone mode is not installed yet.\n\nRun once:\n"
                                "powershell -ExecutionPolicy Bypass -File setup.ps1 -Clone\n(needs Python 3.11)")
            return
        video = filedialog.askopenfilename(title="Video to convert", filetypes=[("Video", "*.mp4 *.mkv *.mov *.webm")])
        if not video:
            return
        voice = filedialog.askopenfilename(title="A clean 10-30 s recording of YOUR voice",
                                           initialdir=config.ROOT / "voice_samples", filetypes=[("Audio", "*.wav")])
        if not voice:
            return

        def job():
            r = subprocess.run([str(py), "-m", "app.offline", video, "--voice", voice],
                               cwd=config.ROOT, creationflags=0x08000000, capture_output=True, text=True)
            ok = r.returncode == 0
            msg = "Finished. The English video is next to the original (_en.mp4)." if ok else r.stderr[-600:]
            self._ui(lambda: (messagebox.showinfo if ok else messagebox.showerror)(APP, msg))
        threading.Thread(target=job, daemon=True).start()
        messagebox.showinfo(APP, "Conversion started in the background. You will get a message when it is done.")


def _single_instance():
    s = socket.socket()
    try:
        s.bind(("127.0.0.1", LOCK_PORT))
    except OSError:
        return None
    return s


def main(selftest=False):
    if sys.stdout is None or sys.stderr is None:      # pythonw: send output to a log file
        log = open(config.ROOT / "app.log", "a", buffering=1, encoding="utf-8")
        sys.stdout = sys.stderr = log
    lock = _single_instance()
    if lock is None and not selftest:
        return
    app = TrayApp()
    if selftest:
        app.root.after(300, app.open_settings)
        app.root.after(1500, lambda: (app.apply_settings(), print("selftest: settings saved")))
        app.root.after(2500, app.root.quit)
        app.root.mainloop()
        print("selftest: ok")
        return
    threading.Thread(target=app.watch_loop, daemon=True).start()
    app.icon.run_detached()
    app.refresh()
    app.root.mainloop()


if __name__ == "__main__":
    main(selftest="--selftest" in sys.argv)
