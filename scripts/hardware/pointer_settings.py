#!/usr/bin/env python3
"""Apply libinput pointer preferences to the current X11 session."""

import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

STATE = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state") / "KestrelDesk/pointer.json"
SPEED = "libinput Accel Speed"
TOUCHPAD = {"scroll": "libinput Natural Scrolling Enabled", "tap": "libinput Tapping Enabled"}
DEFAULT_SPEED = 40


def xinput(*args):
    return subprocess.run(["xinput", *args], env=dict(os.environ, LC_ALL="C"), check=True,
                          capture_output=True, text=True).stdout


def pointers():
    for device in re.findall(r"id=(\d+)\s+\[slave\s+pointer", xinput("list", "--short")):
        properties = dict(re.findall(r"^\s*(libinput .+?) \(\d+\):\s*([-\d.]+)\s*$",
                                     xinput("list-props", device), re.MULTILINE))
        if properties:
            yield device, properties


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--status", action="store_true")
    parser.add_argument("--speed", type=int, choices=range(-100, 101), metavar="PERCENT")
    parser.add_argument("--scroll", type=int, choices=(0, 1))
    parser.add_argument("--tap", type=int, choices=(0, 1))
    args = parser.parse_args()
    try:
        preferences = json.loads(STATE.read_text())
    except FileNotFoundError:
        preferences = {}
    devices = list(pointers())
    if args.status:
        speed = next((round(float(props[SPEED]) * 100) for _, props in devices if SPEED in props), None)
        status = {"speed": preferences.get("speed", speed) if speed is not None else None}
        for key, name in TOUCHPAD.items():
            value = next((int(props[name]) for _, props in devices
                          if TOUCHPAD["tap"] in props and name in props), None)
            status[key] = preferences.get(key, value) if value is not None else None
        print(json.dumps(status))
        return

    changes = {key: value for key, value in vars(args).items() if key != "status" and value is not None}
    preferences.update(changes)
    speed = preferences.get("speed", DEFAULT_SPEED)
    for device, props in devices:
        if SPEED in props and (not changes or "speed" in changes):
            xinput("set-prop", device, SPEED, str(speed / 100))
        if TOUCHPAD["tap"] in props:
            for key, name in TOUCHPAD.items():
                if key in preferences and name in props:
                    xinput("set-prop", device, name, str(preferences[key]))

    if changes:
        STATE.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(mode="w", dir=STATE.parent, delete=False) as pending:
            path = Path(pending.name)
            try:
                json.dump(preferences, pending)
                pending.flush()
                path.replace(STATE)
            finally:
                path.unlink(missing_ok=True)


if __name__ == "__main__":
    try:
        main()
    except subprocess.CalledProcessError as error:
        sys.exit(error.stderr.strip() or "XInput could not apply the pointer settings.")
    except (OSError, ValueError) as error:
        sys.exit(str(error))
