#!/usr/bin/env python3
"""Read battery information and apply profiles and display idle settings."""

import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

SUPPLIES = Path("/sys/class/power_supply")
ACPI = Path("/sys/firmware/acpi")
PLATFORM_PROFILES = Path("/sys/class/platform-profile")
IDLE_STATE = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state") / "KestrelDesk/display-idle"
PROFILE_SERVICES = ("org.freedesktop.UPower.PowerProfiles", "net.hadess.PowerProfiles")
PROPERTIES = "org.freedesktop.DBus.Properties"


def read(path):
    try:
        return path.read_text().strip()
    except OSError:
        return ""


def number(path):
    value = read(path)
    return int(value) if value.isdecimal() else None


def battery_info():
    batteries = []
    adapters = []
    for supply in sorted(SUPPLIES.glob("*")):
        if read(supply / "type") != "Battery":
            if (online := number(supply / "online")) is not None:
                adapters.append(bool(online))
            continue
        if number(supply / "present") == 0 or read(supply / "scope") == "Device":
            continue
        status = read(supply / "status") or "Unknown"
        unit, rate = ("energy", "power") if (supply / "energy_full").exists() else ("charge", "current")
        full = number(supply / f"{unit}_full")
        design = number(supply / f"{unit}_full_design")
        remaining = number(supply / f"{unit}_now")
        draw = number(supply / f"{rate}_now")
        minutes = None
        if draw and remaining is not None:
            if status == "Discharging":
                minutes = round(60 * remaining / draw)
            elif status == "Charging" and full is not None:
                minutes = max(0, round(60 * (full - remaining) / draw))
        batteries.append({
            "name": read(supply / "model_name") or supply.name,
            "percent": number(supply / "capacity"),
            "status": status,
            "health": round(100 * full / design) if full is not None and design else None,
            "minutes": minutes,
        })
    return {"adapter": any(adapters) if adapters else None, "batteries": batteries}


def profile_daemon():
    from gi.repository import Gio, GLib

    try:
        bus = Gio.bus_get_sync(Gio.BusType.SYSTEM, None)
    except GLib.Error:
        return None
    for service in PROFILE_SERVICES:
        path = "/" + service.replace(".", "/")
        try:
            properties, = bus.call_sync(service, path, PROPERTIES, "GetAll",
                                        GLib.Variant("(s)", (service,)), GLib.VariantType("(a{sv})"),
                                        Gio.DBusCallFlags.NONE, 1500, None).unpack()
        except GLib.Error:
            continue
        choices = [item["Profile"] for item in properties.get("Profiles", []) if "Profile" in item]
        if choices:
            return bus, service, path, {
                "source": "daemon", "choices": choices,
                "active": properties.get("ActiveProfile", ""),
                "degraded": properties.get("PerformanceDegraded", ""),
            }
    return None


def firmware_profile():
    path = ACPI / "platform_profile"
    choices = read(ACPI / "platform_profile_choices").split()
    if not choices:
        drivers = [entry for entry in PLATFORM_PROFILES.glob("*") if (entry / "profile").is_file()]
        if len(drivers) == 1:
            path = drivers[0] / "profile"
            choices = read(drivers[0] / "choices").split()
    return path, {
        "source": "firmware" if choices else "",
        "choices": choices,
        "active": read(path) if choices else "",
    }


def firmware_settings():
    path, firmware = firmware_profile()
    if firmware["choices"]:
        for unit, name in (("tlp.service", "TLP"), ("tuned.service", "TuneD"),
                           ("auto-cpufreq.service", "auto-cpufreq")):
            if subprocess.run(["systemctl", "is-active", "--quiet", unit], capture_output=True).returncode == 0:
                return path, {**firmware, "source": "managed", "choices": [], "manager": name}
        firmware["authorization"] = not os.access(path, os.W_OK)
    return path, firmware


def set_profile(profile):
    from gi.repository import Gio, GLib

    daemon = profile_daemon()
    if daemon:
        bus, service, path, settings = daemon
        if profile not in settings["choices"]:
            raise ValueError("This power profile is unavailable.")
        try:
            bus.call_sync(service, path, PROPERTIES, "Set",
                          GLib.Variant("(ssv)", (service, "ActiveProfile", GLib.Variant("s", profile))),
                          None, Gio.DBusCallFlags.NONE, 5000, None)
        except GLib.Error as error:
            raise ValueError(f"Could not change the power profile. {error.message}") from None
        return
    path, firmware = firmware_settings()
    if profile not in firmware["choices"]:
        raise ValueError("This firmware profile is unavailable.")
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]*", profile):
        raise ValueError("Invalid firmware profile.")
    if os.access(path, os.W_OK):
        path.write_text(profile + "\n")
    else:
        if not (shutil.which("alacritty") and shutil.which("sudo")):
            raise ValueError("Changing firmware profiles requires sudo and Alacritty on this system.")
        result = subprocess.run([
            "alacritty", "-T", "Authorize power profile", "-e", "/bin/sh", "-c",
            'printf "%s\\n" "$1" | sudo -- /usr/bin/tee "$2" >/dev/null',
            "kestreldesk", profile, str(path),
        ])
        if result.returncode:
            raise ValueError("Could not authorize the firmware profile change.")
    if read(path) != profile:
        raise ValueError("The firmware did not apply that profile.")


def xset(*args):
    return subprocess.run(["xset", *args], env=dict(os.environ, LC_ALL="C"), check=True,
                          text=True, capture_output=True).stdout


def current_idle_timeout():
    try:
        query = xset("q")
    except (OSError, subprocess.CalledProcessError):
        return None
    if "DPMS is Disabled" in query:
        return 0
    values = re.search(r"Standby:\s*(\d+)\s+Suspend:\s*(\d+)\s+Off:\s*(\d+)", query)
    return min((int(value) for value in values.groups() if int(value)), default=0) if values else None


def set_idle_timeout(seconds, save=False):
    if not 0 <= seconds <= 65535:
        raise ValueError("Invalid display idle timeout.")
    if not save:
        xset("dpms", "0", "0", str(seconds))
        return
    IDLE_STATE.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", dir=IDLE_STATE.parent, delete=False) as pending:
        temporary = Path(pending.name)
        try:
            pending.write(f"{seconds}\n")
            pending.flush()
            xset("dpms", "0", "0", str(seconds))
            temporary.replace(IDLE_STATE)
        finally:
            temporary.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--status", action="store_true")
    action.add_argument("--battery", action="store_true")
    action.add_argument("--profile")
    action.add_argument("--display-idle", type=int, metavar="SECONDS")
    action.add_argument("--restore", action="store_true")
    args = parser.parse_args()
    if args.restore:
        if (seconds := number(IDLE_STATE)) is not None:
            set_idle_timeout(seconds)
    elif args.profile is not None:
        set_profile(args.profile)
    elif args.display_idle is not None:
        set_idle_timeout(args.display_idle, save=True)
    else:
        info = battery_info()
        if args.status:
            daemon = profile_daemon()
            info.update(profiles=daemon[-1] if daemon else firmware_settings()[1], idle=current_idle_timeout())
        print(json.dumps(info))


if __name__ == "__main__":
    try:
        main()
    except subprocess.CalledProcessError as error:
        sys.exit((error.stderr or "").strip() or str(error))
    except (OSError, ValueError, RuntimeError) as error:
        sys.exit(str(error))
