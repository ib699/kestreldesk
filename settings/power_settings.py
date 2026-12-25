"""Battery information, power profiles, and screen power saving."""

import json
import sys

from gi.repository import GLib, Gtk

from hardware_settings import HardwarePage, SCRIPTS, button, caption, card, title
from theme_settings import ThemePicker

PROFILE_NAMES = {
    "low-power": "Power Saver", "power-saver": "Power Saver", "quiet": "Quiet",
    "cool": "Cool", "balanced": "Balanced", "balanced-performance": "Balanced Performance",
    "performance": "Performance",
}
IDLE_OPTIONS = (60, 120, 300, 600, 900, 1800, 0)


def duration(seconds):
    hours, seconds = divmod(seconds, 3600)
    minutes, seconds = divmod(seconds, 60)
    if hours:
        return f"{hours} h {minutes} min" if minutes else f"{hours} h"
    if seconds:
        return f"{minutes} min {seconds} s" if minutes else f"{seconds} s"
    return f"{minutes} min"


class PowerPage(HardwarePage):
    def __init__(self):
        super().__init__("Power")
        self.command = [sys.executable, SCRIPTS / "hardware/power_settings.py"]
        self.active_profile = self.active_idle = None
        self.timer = 0

        battery = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, border_width=14)
        heading = Gtk.Box(spacing=8)
        heading.add(Gtk.Image.new_from_icon_name("battery-symbolic", Gtk.IconSize.MENU))
        heading.add(title("Battery", "card-title"))
        battery.add(heading)
        self.battery = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        battery.add(self.battery)
        self.pack_start(card(battery), False, False, 0)

        self.profile, self.profile_button, self.profile_hint = self.control(
            "Power Profile", "Choose a power profile", "Apply Profile", self.apply_profile
        )
        self.idle, self.idle_button, self.idle_hint = self.control(
            "Display Power Saving", "Turn off displays after", "Save Timeout", self.apply_idle
        )
        self.profile.connect("changed", self.update_buttons)
        self.idle.connect("changed", self.update_buttons)
        self.pack_start(self.status, False, False, 0)
        self.connect("map", self.refresh)
        self.connect("unmap", self.stop_refresh)

    def control(self, heading, prompt, action, callback):
        content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=9, border_width=14)
        content.add(title(heading, "card-title"))
        row = Gtk.Box(spacing=8)
        picker = ThemePicker(prompt)
        picker.set_sensitive(False)
        save = button(action, callback, primary=True)
        save.set_sensitive(False)
        row.pack_start(picker, True, True, 0)
        row.pack_end(save, False, False, 0)
        content.add(row)
        hint = caption()
        content.add(hint)
        self.pack_start(card(content), False, False, 0)
        return picker, save, hint

    def refresh(self, *_):
        self.request([*self.command, "--status"], self.load_status)
        if not self.timer:
            self.timer = GLib.timeout_add_seconds(20, self.refresh_battery)

    def stop_refresh(self, *_):
        if self.timer:
            GLib.source_remove(self.timer)
            self.timer = 0

    def refresh_battery(self):
        self.request([*self.command, "--battery"], lambda output: self.show_battery(json.loads(output)))
        return GLib.SOURCE_CONTINUE

    def show_battery(self, info):
        for row in self.battery.get_children():
            row.destroy()
        if info["adapter"] is not None:
            self.battery.add(caption("Plugged in" if info["adapter"] else "On battery power"))
        if not info["batteries"]:
            self.battery.add(caption("No internal battery detected."))
        for battery in info["batteries"]:
            charge = f'{battery["percent"]}%  ·  ' if battery["percent"] is not None else ""
            name = battery["name"] + "  ·  " if len(info["batteries"]) > 1 else ""
            self.battery.add(title(f'{name}{charge}{battery["status"]}', "card-title"))
            details = []
            if battery["minutes"]:
                suffix = "remaining" if battery["status"] == "Discharging" else "until full"
                details.append(f'{duration(battery["minutes"] * 60)} {suffix}')
            if battery["health"] is not None:
                details.append(f'{battery["health"]}% of design capacity')
            if details:
                self.battery.add(caption("  ·  ".join(details)))
        self.battery.show_all()

    def load_status(self, output):
        data = json.loads(output)
        self.show_battery(data)
        profiles = data["profiles"]
        self.active_profile = profiles["active"]
        self.profile.clear()
        for profile in profiles["choices"]:
            self.profile.append(profile, PROFILE_NAMES.get(profile, profile.replace("-", " ").title()))
        if self.active_profile in self.profile.options:
            self.profile.set_active_id(self.active_profile)
        else:
            self.profile.caption.set_text(
                PROFILE_NAMES.get(self.active_profile, self.active_profile.title()) or "Unavailable"
            )
        self.profile.set_sensitive(bool(self.profile.options))
        source = profiles["source"]
        if source == "firmware":
            detail = "Firmware profile applies to the running system."
            if profiles["authorization"]:
                detail += " Applying a change opens an administrator prompt."
        elif source == "daemon":
            detail = "Managed by the system power profiles service."
            if profiles.get("degraded"):
                detail += " Performance is currently limited by the system."
        elif source == "managed":
            detail = f'{profiles["manager"]} manages power profiles on this system.'
        else:
            detail = "No power profile controls are available on this system."
        self.profile_hint.set_text(detail)

        self.active_idle = str(data["idle"]) if data["idle"] is not None else None
        self.idle.clear()
        if self.active_idle is not None:
            for seconds in sorted(set(IDLE_OPTIONS) | {data["idle"]}, key=lambda value: value or 65536):
                self.idle.append(str(seconds), duration(seconds) if seconds else "Never")
            self.idle.set_active_id(self.active_idle)
            self.idle_hint.set_text("Turns off displays when idle. Saved for future logins.")
        else:
            self.idle.caption.set_text("Unavailable")
            self.idle_hint.set_text("The current X11 session does not expose display power saving.")
        self.idle.set_sensitive(self.active_idle is not None)
        self.update_buttons()

    def update_buttons(self, *_):
        profile, idle = self.profile.get_active_id(), self.idle.get_active_id()
        self.profile_button.set_sensitive(profile is not None and profile != self.active_profile)
        self.idle_button.set_sensitive(idle is not None and idle != self.active_idle)

    def apply_profile(self, _):
        self.apply("--profile", self.profile.get_active_id(), "Power profile applied.")

    def apply_idle(self, _):
        self.apply("--display-idle", self.idle.get_active_id(), "Display timeout saved.")

    def apply(self, option, choice, message):
        if choice is None or self.process is not None:
            return

        def applied(_output):
            self.status.set_text(message)
            self.refresh()

        self.status.set_text("Applying…")
        self.request([*self.command, option, choice], applied)
