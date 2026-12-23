#!/usr/bin/env python3
"""Configure ChadWM's XRandR outputs and remember user-selected modes and zoom."""

import argparse
from dataclasses import dataclass, field
import fcntl
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

LAYOUTS = ("extend", "primary-only")
STATE = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state") / "chadwm/displays.json"
OUTPUT = re.compile(r"^(\S+) (connected|disconnected|unknown connection)(?: |$)")
GEOMETRY = re.compile(r"\b(\d+)x(\d+)([+-]\d+)([+-]\d+)")
MODE = re.compile(r"^\s+(\d+x\d+\S*)\s+(.+)$")


@dataclass
class Monitor:
    name: str
    connection: str
    primary: bool
    geometry: tuple = ()
    modes: list = field(default_factory=list)
    preferred: str = ""
    mode: str = ""
    at_60hz: bool = False
    supports_60hz: bool = False


def size(mode):
    match = re.match(r"(\d+)x(\d+)", mode)
    return tuple(map(int, match.groups()))


def randr(*args):
    return subprocess.run(["xrandr", *args], env=dict(os.environ, LC_ALL="C"),
                          check=True, text=True, capture_output=True).stdout


def snapshot(text):
    monitors = []
    screen = re.search(r"current (\d+) x (\d+), maximum (\d+) x (\d+)", text)
    if not screen:
        raise ValueError("Could not read the XRandR screen configuration.")
    for line in text.splitlines():
        output = OUTPUT.match(line)
        if output:
            name, link = output.groups()
            geometry = GEOMETRY.search(line)
            monitor = Monitor(name, link, " primary " in line,
                              tuple(map(int, geometry.groups())) if geometry else ())
            monitors.append(monitor)
            continue
        row = MODE.match(line)
        if not row or not monitors:
            continue
        mode, rates = row.groups()
        monitor = monitors[-1]
        monitor.modes.append(mode)
        if "+" in rates and not monitor.preferred:
            monitor.preferred = mode
        if "*" in rates:
            monitor.mode = mode
        if mode == "1920x1080":
            monitor.supports_60hz = bool(re.search(r"(?:^|\s)60(?:\.0+)?[*+]*(?:\s|$)", rates))
            monitor.at_60hz = bool(re.search(r"(?:^|\s)60(?:\.0+)?\*\+?(?:\s|$)", rates))
    return monitors, tuple(map(int, screen.groups()))


def available(monitors):
    return [monitor for monitor in monitors
            if monitor.modes and (monitor.connection == "connected" or
                                  monitor.connection == "unknown connection" and monitor.geometry)]


def primary_monitor(monitors, settings):
    if settings.get("layout") == "primary-only":
        chosen = next((monitor for monitor in monitors if monitor.name == settings.get("single_output")), None)
        if chosen:
            return chosen
    return next((monitor for monitor in monitors if monitor.name.startswith(("eDP", "LVDS", "DSI"))),
                next((monitor for monitor in monitors if monitor.primary), monitors[0] if monitors else None))


def display_target(monitor, settings):
    preferences = settings.get("monitors", {}).get(monitor.name, {})
    resolution = preferences.get("resolution")
    default_dock = monitor.name == "DP-2" and "1920x1080" in monitor.modes
    if resolution in monitor.modes:
        mode = resolution
    elif default_dock:
        mode = "1920x1080"
    else:
        mode = (monitor.mode if resolution is None else "") or monitor.preferred or monitor.modes[0]

    zoom = preferences.get("zoom", settings.get("zoom"))
    native_size = size(mode)
    preset = default_dock and mode == "1920x1080"
    if zoom:
        width, height = (round(value * 100 / zoom) for value in native_size)
    elif preset:
        width, height = 2400, 1350
    elif zoom is None and monitor.geometry and monitor.mode == mode:
        width, height = monitor.geometry[:2]
    else:
        width, height = native_size
    return mode, width, height, preset


def plan(monitors, screen, settings):
    linked = available(monitors)
    primary = primary_monitor(linked, settings)
    if not primary:
        return []
    ordered = [primary]
    if settings.get("layout") != "primary-only":
        ordered.extend(sorted((item for item in linked if item is not primary),
                              key=lambda item: (not item.geometry, item.geometry[2] if item.geometry else 0)))
    options = []
    right = tallest = 0
    changed = not primary.primary
    for monitor in monitors:
        if monitor not in ordered and monitor.geometry:
            options.extend(("--output", monitor.name, "--off"))
            changed = True
    for monitor in ordered:
        mode, width, height, preset = display_target(monitor, settings)
        options.extend(("--output", monitor.name, "--pos", f"{right}x0"))
        if monitor is primary:
            options.append("--primary")
        wrong_rate = preset and monitor.supports_60hz and not monitor.at_60hz
        if monitor.mode != mode or not monitor.geometry or monitor.geometry[:2] != (width, height) or wrong_rate:
            options.extend(("--mode", mode, "--rotate", "normal", "--scale-from", f"{width}x{height}"))
            if preset and monitor.supports_60hz:
                options.extend(("--rate", "60"))
            changed = True
        if monitor.geometry[2:] != (right, 0):
            changed = True
        right += width
        tallest = max(tallest, height)

    if right > screen[2] or tallest > screen[3]:
        raise ValueError(f"The combined desktop ({right} × {tallest}) exceeds the graphics limit.")
    return options if changed or (right, tallest) != screen[:2] else []


def describe(monitors, settings):
    devices = available(monitors)
    primary = primary_monitor(devices, settings)
    rows = []
    for monitor in devices:
        preference = settings.get("monitors", {}).get(monitor.name, {})
        target_mode, width, _, _ = display_target(monitor, settings)
        mode = monitor.mode or target_mode
        actual_width = monitor.geometry[0] if monitor.geometry else width
        rows.append({
            "name": monitor.name,
            "active": bool(monitor.geometry),
            "primary": monitor is primary,
            "modes": monitor.modes,
            "mode": mode,
            "zoom": round(size(mode)[0] * 100 / actual_width),
            "resolution_choice": preference.get("resolution", "auto"),
            "zoom_choice": preference.get("zoom", settings.get("zoom", 0)),
        })
    return {"layout": settings.get("layout", "extend"), "monitors": rows}


def load_settings():
    try:
        return json.loads(STATE.read_text())
    except FileNotFoundError:
        return {}


def save_settings(settings):
    STATE.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", dir=STATE.parent, delete=False) as pending:
        path = Path(pending.name)
        try:
            json.dump(settings, pending, indent=2)
            pending.write("\n")
            pending.flush()
            os.replace(path, STATE)
        finally:
            path.unlink(missing_ok=True)


def configure(settings, monitors, args):
    if args.layout is not None:
        settings["layout"] = args.layout
    displays = settings.setdefault("monitors", {})
    if args.output:
        monitor = next((monitor for monitor in available(monitors) if monitor.name == args.output), None)
        if monitor is None:
            raise ValueError("That display is no longer connected.")
        if settings.get("layout") == "primary-only":
            settings["single_output"] = monitor.name
        preferences = displays.setdefault(monitor.name, {})
        if args.resolution not in (None, "auto") and args.resolution not in monitor.modes:
            raise ValueError("That resolution is no longer available on this display.")
        if args.resolution is not None:
            preferences["resolution"] = args.resolution
        if args.zoom is not None and not args.all_displays:
            preferences["zoom"] = args.zoom
    if args.all_displays:
        settings["zoom"] = args.zoom
        for preferences in displays.values():
            preferences.pop("zoom", None)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_mutually_exclusive_group()
    actions.add_argument("--status", action="store_true")
    actions.add_argument("--hotplug", action="store_true")
    actions.add_argument("--configure", action="store_true")
    parser.add_argument("--layout", choices=LAYOUTS)
    parser.add_argument("--output")
    parser.add_argument("--resolution")
    parser.add_argument("--zoom", type=int)
    parser.add_argument("--all-displays", action="store_true")
    args = parser.parse_args()
    if args.zoom is not None and args.zoom != 0 and not 50 <= args.zoom <= 200:
        parser.error("Zoom must be between 50 and 200 percent, or 0 for automatic.")
    if args.all_displays and args.zoom is None:
        parser.error("Set a zoom to apply it to all displays.")
    runtime = Path(os.environ.get("XDG_RUNTIME_DIR") or STATE.parent)
    runtime.mkdir(parents=True, exist_ok=True)
    with (runtime / "chadwm-displays.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        monitors, screen = snapshot(randr("--query"))
        settings = load_settings()
        if args.status:
            print(json.dumps(describe(monitors, settings)))
            return
        if args.configure:
            configure(settings, monitors, args)
        options = plan(monitors, screen, settings)
        if options:
            if args.configure:
                randr("--dryrun", *options)
            randr(*options)
        if args.configure:
            save_settings(settings)


if __name__ == "__main__":
    try:
        main()
    except subprocess.CalledProcessError as error:
        sys.exit(error.stderr.strip() or "XRandR could not apply the display configuration.")
    except (OSError, ValueError) as error:
        sys.exit(str(error))
