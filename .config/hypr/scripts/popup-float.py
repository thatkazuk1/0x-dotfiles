#!/usr/bin/env python3
"""Float and centre browser pop-up windows.

Why a script: Hyprland applies `float`, `size` and `center` once, when a window
opens. Firefox sets the title of a pop-up (for example an extension window)
only after that, so a windowrule that matches the title never fires. This
script listens to Hyprland's event socket and acts when the title arrives.

The patterns are in conf/popups.toml (override the path with POPUP_FLOAT_CONFIG).
Hyprland 0.57 can do this in its Lua config with an event handler. Then this
script is not needed.
"""

import json
import os
import re
import socket
import subprocess
import sys
import time
import tomllib
from pathlib import Path

CONFIG = Path(os.environ.get("POPUP_FLOAT_CONFIG")
              or Path(__file__).resolve().parent.parent / "conf" / "popups.toml")


def load(path):
    with open(path, "rb") as f:
        cfg = tomllib.load(f)
    return {
        "width": int(cfg.get("width", 600)),
        "height": int(cfg.get("height", 750)),
        "settle": float(cfg.get("settle_seconds", 10)),
        "browsers": re.compile(cfg["browsers"]),
        "popups": [{
            "name": p.get("name", p["title"]),
            "title": re.compile(p["title"]),
            "width": int(p.get("width", cfg.get("width", 600))),
            "height": int(p.get("height", cfg.get("height", 750))),
        } for p in cfg.get("popup", [])],
    }


def hyprctl_json(*args):
    out = subprocess.run(["hyprctl", *args, "-j"], capture_output=True, text=True).stdout
    return json.loads(out) if out.strip() else []


def dispatch(*args):
    subprocess.run(["hyprctl", "dispatch", *args], capture_output=True, text=True)


def socket_path():
    runtime = os.environ["XDG_RUNTIME_DIR"]
    sig = os.environ.get("HYPRLAND_INSTANCE_SIGNATURE")
    if sig:
        return os.path.join(runtime, "hypr", sig, ".socket2.sock")
    found = sorted(Path(runtime, "hypr").glob("*/.socket2.sock"))
    if not found:
        sys.exit("popup-float: no Hyprland socket")
    return str(found[-1])


def float_and_centre(address, rule):
    """Float one window at the rule's size, centred on its monitor's usable area."""
    client = next((c for c in hyprctl_json("clients") if c["address"] == address), None)
    if client is None or client.get("floating"):
        return
    mon = next((m for m in hyprctl_json("monitors") if m["id"] == client["monitor"]), None)
    if mon is None:
        return
    left, top, right, bottom = mon.get("reserved", [0, 0, 0, 0])
    area_w = mon["width"] / mon["scale"] - left - right
    area_h = mon["height"] / mon["scale"] - top - bottom
    w = min(rule["width"], int(area_w))
    h = min(rule["height"], int(area_h))
    x = int(mon["x"] + left + (area_w - w) / 2)
    y = int(mon["y"] + top + (area_h - h) / 2)
    target = f"address:{address}"
    dispatch("setfloating", target)
    dispatch("resizewindowpixel", f"exact {w} {h},{target}")
    dispatch("movewindowpixel", f"exact {x} {y},{target}")


def main():
    cfg = load(CONFIG)
    opened = {}   # address -> (time, class)
    done = set()  # addresses that were handled

    def check(address, title):
        if address in done or address not in opened:
            return
        when, cls = opened[address]
        if time.time() - when > cfg["settle"] or not cfg["browsers"].search(cls):
            return
        for rule in cfg["popups"]:
            if rule["title"].search(title):
                done.add(address)
                float_and_centre(address, rule)
                return

    sock = socket.socket(socket.AF_UNIX)
    sock.connect(socket_path())
    buf = ""
    while True:
        data = sock.recv(65536)
        if not data:
            return  # Hyprland ended
        buf += data.decode(errors="replace")
        while "\n" in buf:
            line, buf = buf.split("\n", 1)
            name, _, payload = line.partition(">>")
            if name == "openwindow":
                addr, _ws, cls, title = (payload.split(",", 3) + ["", "", "", ""])[:4]
                opened[f"0x{addr}"] = (time.time(), cls)
                check(f"0x{addr}", title)
            elif name == "windowtitlev2":
                addr, _, title = payload.partition(",")
                check(f"0x{addr}", title)
            elif name == "closewindow":
                opened.pop(f"0x{payload}", None)
                done.discard(f"0x{payload}")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
