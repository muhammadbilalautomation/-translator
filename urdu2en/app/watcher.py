"""Background service: starts live translation when a recorder / call app is running."""
import time

import psutil

from . import config
from .live import LiveTranslator


def running_names():
    names = set()
    for p in psutil.process_iter(["name"]):
        try:
            names.add((p.info["name"] or "").lower())
        except psutil.Error:
            pass
    return names


def main():
    cfg = config.load()
    watch = {n.lower() for n in cfg["watch_processes"]}
    live = LiveTranslator(cfg)
    print("[watcher] waiting for:", ", ".join(sorted(watch)))
    while True:
        active = bool(watch & running_names())
        if active and not live.running.is_set():
            print("[watcher] recorder detected -> starting")
            try:
                live.start()
            except Exception as e:
                print("[watcher] could not start:", e)
                time.sleep(15)
        elif not active and live.running.is_set():
            print("[watcher] recorder closed -> stopping")
            live.stop()
        time.sleep(cfg["watch_interval_s"])


if __name__ == "__main__":
    main()
