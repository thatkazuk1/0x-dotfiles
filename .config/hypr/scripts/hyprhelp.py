#!/usr/bin/env python3
"""Open the HyprHelp cheatsheet on the file that holds the keybinds.

HyprHelp (the submodule in scripts/hyprhelp) reads only one config file, and
it defaults to hyprland.conf. The keybinds are in conf/keybinding.conf, so
this launcher sets that path and then starts the unmodified program.
"""

import importlib.util
import sys
from pathlib import Path

sys.dont_write_bytecode = True  # Keep the submodule folder clean.

here = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("hyprhelp", here / "hyprhelp" / "hyprhelp.py")
hyprhelp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(hyprhelp)
hyprhelp.CONFIG_PATH = str(here.parent / "conf" / "keybinding.conf")

try:
    hyprhelp.HyprHelp().app.mainloop()
except Exception as error:
    hyprhelp.log_error(error)
    sys.exit(1)
