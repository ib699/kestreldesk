#!/usr/bin/env python3
"""Configure KestrelDesk's XRandR outputs and remember user-selected modes and zoom."""

import argparse
from dataclasses import dataclass, field
import fcntl
import json
import os
from pathlib import Path
import re
import selectors
import subprocess
import sys
import tempfile
import time

LAYOUTS = ("extend", "mirror", "primary-only", "external-only", "single")
STATE = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state") / "KestrelDesk/displays.json"
OUTPUT = re.compile(r"^(\S+) (connected|disconnected|unknown connection)(?: |$)")
GEOMETRY = re.compile(r"\b(\d+)x(\d+)([+-]\d+)([+-]\d+)")
MODE = re.compile(r"^\s+(\d+x\d+\S*)\s+(.+)$")
PREVIEW_SECONDS = 10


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


def built_in(monitor):
    return monitor.name.startswith(("eDP", "LVDS", "DSI"))


def primary_monitor(monitors):
    return next((monitor for monitor in monitors if built_in(monitor)),
                next((monitor for monitor in monitors if monitor.primary), monitors[0] if monitors else None))


def layout_primary(monitors, settings):
    layout = settings.get("layout")
    if layout in ("single", "external-only"):
        choices = [item for item in monitors if layout == "single" or not built_in(item)]
        selected = next((item for item in choices if item.name == settings.get("single_output")), None)
        if selected or choices:
            return selected or primary_monitor(choices)
    return primary_monitor(monitors)


def shared_modes(monitors):
    if len(monitors) < 2:
        return []
    modes = set(monitors[0].modes).intersection(*(monitor.modes for monitor in monitors[1:]))
    return sorted(modes, key=lambda mode: (*size(mode), mode), reverse=True)


def display_target(monitor, settings, preserve_live=True):
    preferences = settings.get("monitors", {}).get(monitor.name, {})
    resolution = preferences.get("resolution")
    default_dock = monitor.name == "DP-2" and "1920x1080" in monitor.modes
    if resolution in monitor.modes:
        mode = resolution
    elif default_dock:
        mode = "1920x1080"
    else:
        mode = (monitor.mode if preserve_live and resolution is None else "") or monitor.preferred or monitor.modes[0]

    zoom = preferences.get("zoom", settings.get("zoom"))
    native_size = size(mode)
    preset = default_dock and mode == "1920x1080"
    if zoom:
        width, height = (round(value * 100 / zoom) for value in native_size)
    elif preset:
        width, height = 2400, 1350
    elif preserve_live and zoom is None and monitor.geometry and monitor.mode == mode:
        width, height = monitor.geometry[:2]
    else:
        width, height = native_size
    return mode, width, height, preset


def plan(monitors, screen, settings, preserve_live=True):
    linked = available(monitors)
    primary = layout_primary(linked, settings)
    if not primary:
        return []
    layout = settings.get("layout", "extend")
    common = shared_modes(linked) if layout == "mirror" else []
    ordered = [primary]
    if layout in ("extend", "mirror"):
        ordered.extend(sorted((item for item in linked if item is not primary),
                              key=lambda item: (not item.geometry, item.geometry[2] if item.geometry else 0)))
        if not common and settings.get("external_side") == "left":
            ordered.append(ordered.pop(0))
    if common:
        mirror = settings.get("mirror", {})
        mode = mirror.get("resolution")
        if mode not in common:
            mode = max(common, key=lambda mode: size(mode)[0] * size(mode)[1])
        zoom = mirror.get("zoom") or 100
        width, height = (round(value * 100 / zoom) for value in size(mode))
        shared_target = mode, width, height, False
    options = []
    right = tallest = 0
    changed = not primary.primary
    for monitor in monitors:
        if monitor not in ordered and monitor.geometry:
            options.extend(("--output", monitor.name, "--off"))
            changed = True
    for monitor in ordered:
        mode, width, height, preset = (shared_target if common else
                                      display_target(monitor, settings, preserve_live and layout != "mirror"))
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
        right += width if not common else 0
        tallest = max(tallest, height)

    if common:
        right = width
    if right > screen[2] or tallest > screen[3]:
        raise ValueError(f"The combined desktop ({right} × {tallest}) exceeds the graphics limit.")
    return options if changed or (right, tallest) != screen[:2] else []


def display_names(verbose):
    names = {}
    for section in re.split(r"(?m)(?=^\S+ (?:connected|disconnected|unknown connection)\b)", verbose):
        output = OUTPUT.match(section)
        edid = re.search(r"(?m)^\s+EDID:\s*\n((?:[ \t]+[0-9a-fA-F]{32}[ \t]*\n)+)", section)
        if not output or not edid:
            continue
        data = bytes.fromhex(edid[1])
        for offset in range(54, 126, 18):
            descriptor = data[offset:offset + 18]
            if descriptor.startswith(b"\0\0\0\xfc\0"):
                name = descriptor[5:].split(b"\n", 1)[0].decode("ascii", "ignore").strip()
                if name:
                    names[output[1]] = name
                break
    return names


def describe(monitors, settings, names):
    devices = available(monitors)
    primary = primary_monitor(devices)
    common = shared_modes(devices)
    mirror = settings.get("mirror", {})
    rows = []
    for monitor in devices:
        preference = settings.get("monitors", {}).get(monitor.name, {})
        target_mode, width, _, _ = display_target(monitor, settings)
        mode = monitor.mode or target_mode
        actual_width = monitor.geometry[0] if monitor.geometry else width
        rows.append({
            "name": monitor.name,
            "title": ("Built-in display" if built_in(monitor)
                      else names.get(monitor.name, "External display")),
            "built_in": built_in(monitor),
            "active": bool(monitor.geometry),
            "primary": monitor.primary,
            "mirrored": bool(monitor.geometry and any(other is not monitor and
                             other.geometry == monitor.geometry for other in devices)),
            "modes": monitor.modes,
            "mode": mode,
            "zoom": round(size(mode)[0] * 100 / actual_width),
            "resolution_choice": preference.get("resolution", "auto"),
            "zoom_choice": preference.get("zoom", settings.get("zoom", 0)),
        })
    return {"layout": settings.get("layout", "extend"), "external_side": settings.get("external_side", "right"),
            "primary_output": primary.name if primary else None, "single_output": settings.get("single_output"),
            "mirror_modes": common, "mirror": mirror, "monitors": rows}


def restore_arguments(verbose, screen):
    """Keep the live modes, positions and transforms, including unsaved XRandR changes."""
    args = ["--fb", f"{screen[0]}x{screen[1]}"]
    has_primary = False
    for section in re.split(r"(?m)(?=^\S+ (?:connected|disconnected|unknown connection)\b)", verbose):
        output = OUTPUT.match(section)
        if not output:
            continue
        header = section.splitlines()[0]
        args.extend(("--output", output[1]))
        active = re.search(r"(\d+x\d+)([+-]\d+)([+-]\d+)\s+\((0x[\da-fA-F]+)\)\s+(normal|left|right|inverted)([^()]*)", header)
        if not active:
            if GEOMETRY.search(header):
                raise ValueError(f"Could not capture rollback settings for {output[1]}.")
            args.append("--off")
            continue
        _, x, y, mode, rotation, reflection = active.groups()
        transform = re.search(r"Transform:[ \t]*([^\n]+)\n([^\n]+)\n([^\n]+)", section)
        if not transform:
            raise ValueError(f"Could not read the display transform for {output[1]}.")
        reflect = ("x" if "X axis" in reflection else "") + ("y" if "Y axis" in reflection else "")
        args.extend(("--mode", mode, "--pos", f"{int(x)}x{int(y)}", "--rotate", rotation,
                     "--reflect", reflect or "normal",
                     "--transform", ",".join(" ".join(transform.groups()).split())))
        filtering = re.search(r"(?m)^\s+filter:[ \t]+(nearest|bilinear)\b", section)
        if filtering:
            args.extend(("--filter", filtering[1]))
        panning = re.search(r"(?mi)^\s+panning:[ \t]*(\S+)", section)
        if panning:
            args.extend(("--panning", panning[1]))
        if " primary " in header:
            args.append("--primary")
            has_primary = True
    if not has_primary:
        args.append("--noprimary")
    return args


def preview(options, restore, settings, previous):
    if options:
        validate_plan(options)
    keep = False
    try:
        if options:
            randr(*options)
        deadline = time.monotonic() + PREVIEW_SECONDS
        print(json.dumps({"deadline": deadline}), flush=True)
        with selectors.DefaultSelector() as selector:
            selector.register(sys.stdin, selectors.EVENT_READ)
            if selector.select(max(0, deadline - time.monotonic())):
                keep = os.read(sys.stdin.fileno(), 16) == b"keep\n" and time.monotonic() < deadline
        if keep:
            try:
                save_settings(settings)
            except OSError:
                keep = False
                raise
    finally:
        if not keep and restore:
            try:
                randr(*restore)
            except subprocess.CalledProcessError:
                # The original connector may have been unplugged during confirmation.
                monitors, screen = snapshot(randr("--query"))
                fallback = plan(monitors, screen, previous, preserve_live=False)
                if fallback:
                    randr(*fallback)


def validate_plan(options):
    # XRandR can set the primary output even during a dry run.
    randr("--dryrun", *(argument for argument in options if argument != "--primary"))


def load_settings():
    try:
        settings = json.loads(STATE.read_text())
    except FileNotFoundError:
        return {}
    if settings.get("layout") == "primary-only" and settings.get("single_output"):
        settings["layout"] = "single"
    return settings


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
    if args.external_side is not None:
        settings["external_side"] = args.external_side
    linked = available(monitors)
    layout = settings.get("layout")
    if layout == "mirror":
        common = shared_modes(linked)
        if not common:
            raise ValueError("Mirroring requires two or more displays with a shared resolution.")
        if args.resolution not in (None, "auto") and args.resolution not in common:
            raise ValueError("That resolution is no longer available on every display.")
        mirror = settings.setdefault("mirror", {})
        if args.resolution is not None:
            mirror["resolution"] = args.resolution
        if args.zoom is not None:
            mirror["zoom"] = args.zoom
        return
    if layout == "primary-only":
        settings.pop("single_output", None)
    if layout == "external-only" and not any(not built_in(item) for item in linked):
        raise ValueError("Connect an external display first.")
    displays = settings.setdefault("monitors", {})
    if args.output:
        monitor = next((monitor for monitor in linked if monitor.name == args.output), None)
        if monitor is None:
            raise ValueError("That display is no longer connected.")
        if layout == "single" or layout == "external-only" and not built_in(monitor):
            settings["single_output"] = monitor.name
        if layout in ("primary-only", "external-only"):
            monitor = layout_primary(linked, settings)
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
    actions.add_argument("--preview", action="store_true")
    parser.add_argument("--layout", choices=LAYOUTS)
    parser.add_argument("--external-side", choices=("left", "right"))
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
    with (runtime / "kestreldesk-displays.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | (fcntl.LOCK_NB if args.hotplug else 0))
        except BlockingIOError:
            return
        monitors, screen = snapshot(randr("--query"))
        settings = load_settings()
        if args.status:
            print(json.dumps(describe(monitors, settings, display_names(randr("--verbose")))))
            return
        previous = json.loads(json.dumps(settings))
        if args.configure or args.preview:
            configure(settings, monitors, args)
        options = plan(monitors, screen, settings, preserve_live=previous.get("layout") != "mirror")
        if args.preview:
            restore = restore_arguments(randr("--verbose"), screen) if options else []
            preview(options, restore, settings, previous)
            return
        if options:
            if args.configure:
                validate_plan(options)
            randr(*options)
        if args.configure or args.preview:
            save_settings(settings)


if __name__ == "__main__":
    try:
        main()
    except subprocess.CalledProcessError as error:
        sys.exit(error.stderr.strip() or "XRandR could not apply the display configuration.")
    except (OSError, ValueError) as error:
        sys.exit(str(error))
