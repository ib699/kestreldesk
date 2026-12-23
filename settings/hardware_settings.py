"""Display and USB pages backed by ChadWM's session scripts."""

import json
from pathlib import Path

from gi.repository import Gio, GLib, Gtk

from theme_settings import ThemePicker

PROJECT = Path(__file__).resolve().parents[1]
SCRIPTS = PROJECT / "scripts"


def title(text, style="page-title"):
    label = Gtk.Label(label=text, xalign=0)
    label.get_style_context().add_class(style)
    return label


def button(text, callback, primary=False):
    widget = Gtk.Button(label=text)
    widget.get_style_context().add_class("settings-button")
    if primary:
        widget.get_style_context().add_class("suggested-action")
    widget.connect("clicked", callback)
    return widget


def card(content):
    frame = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, border_width=0)
    frame.get_style_context().add_class("connection-card")
    frame.add(content)
    return frame


def caption(text=""):
    label = title(text, "settings-muted")
    label.set_line_wrap(True)
    return label


def field(grid, row, name, widget):
    label = Gtk.Label(label=name, xalign=0, mnemonic_widget=widget)
    widget.set_hexpand(True)
    grid.attach(label, 0, row, 1, 1)
    grid.attach(widget, 1, row, 1, 1)


class HardwarePage(Gtk.Box):
    def __init__(self, heading):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, border_width=22, spacing=14)
        self.pack_start(title(heading), False, False, 0)
        self.status = caption()
        self.process = None

    def request(self, arguments, done):
        if self.process is not None:
            return
        flags = Gio.SubprocessFlags.STDOUT_PIPE | Gio.SubprocessFlags.STDERR_PIPE
        try:
            self.process = Gio.Subprocess.new([str(argument) for argument in arguments], flags)
        except GLib.Error as error:
            self.status.set_text(str(error))
            return

        def complete(process, result):
            self.process = None
            try:
                _, output, error = process.communicate_utf8_finish(result)
                if process.get_successful():
                    done(output)
                else:
                    self.status.set_text((error or "").strip() or "The settings command could not finish.")
            except (GLib.Error, ValueError, KeyError) as error:
                self.status.set_text(str(error))

        self.process.communicate_utf8_async(None, None, complete)


class ConnectionPage(HardwarePage):
    def __init__(self, launch_manager):
        super().__init__("Connections")
        self.panel = SCRIPTS / "session/panel-menu.sh"
        self.radios = {}
        self.radio_toggle = {
            "Wi-Fi": [self.panel, "wifi-toggle"],
            "Bluetooth": [PROJECT / "config/eww/scripts/bluetooth", "toggle-power"],
        }
        entries = (
            ("Wi-Fi", "network-wireless-symbolic", "Network Settings", "nm-connection-editor", "nm-connection-editor"),
            ("Bluetooth", "bluetooth-symbolic", "Bluetooth Settings", "blueman-manager", "blueman"),
        )
        for name, icon, label, manager, package in entries:
            row = Gtk.Box(spacing=14, border_width=16)
            image = Gtk.Image.new_from_icon_name(icon, Gtk.IconSize.DND)
            image.get_style_context().add_class("connection-icon")
            row.pack_start(image, False, False, 0)
            details = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4, valign=Gtk.Align.CENTER)
            details.add(title(name, "card-title"))
            state = caption("Reading status…")
            details.add(state)
            row.pack_start(details, True, True, 0)
            settings = button(label, lambda widget, program=manager, dependency=package:
                              launch_manager(widget, program, dependency))
            settings.set_valign(Gtk.Align.CENTER)
            row.pack_end(settings, False, False, 0)
            toggle = button("Turn On", lambda _, radio=name: self.toggle_radio(radio))
            toggle.set_valign(Gtk.Align.CENTER)
            toggle.set_sensitive(False)
            self.radios[name] = (state, toggle)
            row.pack_end(toggle, False, False, 0)
            self.pack_start(card(row), False, False, 0)
        self.pack_start(self.status, False, False, 0)
        self.connect("map", self.refresh)

    def refresh(self, *_):
        self.request([self.panel, "connection-status"], self.display_status)

    def display_status(self, output):
        state, ssid, bluetooth = output.splitlines()
        bluez = json.loads(bluetooth)
        for name, power, connection in (("Wi-Fi", state, ssid),
                                        ("Bluetooth", bluez.get("state", "Unavailable"), bluez.get("name", ""))):
            label, toggle = self.radios[name]
            label.set_text(connection or power)
            toggle.set_label("Turn Off" if power == "On" else "Turn On")
            toggle.set_sensitive(power in ("On", "Off"))
        self.status.set_text("")

    def toggle_radio(self, name):
        if self.process is not None:
            return
        self.status.set_text(f"Changing {name}…")
        self.request(self.radio_toggle[name], lambda _: self.refresh())


class DisplayPage(HardwarePage):
    def __init__(self):
        super().__init__("Displays")
        self.script = SCRIPTS / "hardware/displays.sh"
        self.monitors = {}

        self.summary = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10, border_width=14)
        self.pack_start(card(self.summary), False, False, 0)

        layout = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, border_width=14)
        grid = Gtk.Grid(column_spacing=16, row_spacing=10)
        self.layout = ThemePicker()
        self.layout.append("extend", "Extend displays")
        self.layout.append("primary-only", "Single display")
        self.monitor = ThemePicker()
        self.monitor.connect("changed", self.monitor_changed)
        self.resolution = ThemePicker()
        self.zoom = ThemePicker()
        self.zoom.append("0", "Automatic")
        for value in (50, 67, 75, 80, 90, 100, 110, 125, 133, 150, 175, 200):
            self.zoom.append(str(value), f"{value}%")
        field(grid, 0, "Display layout", self.layout)
        field(grid, 1, "Display to configure", self.monitor)
        field(grid, 2, "Resolution", self.resolution)
        field(grid, 3, "Desktop zoom", self.zoom)
        self.use_all = Gtk.CheckButton(label="Use this zoom on all displays")
        grid.attach(self.use_all, 1, 4, 1, 1)
        layout.add(grid)
        self.pack_start(card(layout), False, False, 0)

        self.pack_start(self.status, False, False, 0)
        footer = Gtk.Box(spacing=8)
        footer.pack_start(button("Refresh Displays", self.refresh), False, False, 0)
        self.apply = button("Apply Display Settings", self.apply_changes, primary=True)
        self.apply.set_sensitive(False)
        footer.pack_end(self.apply, False, False, 0)
        self.pack_start(footer, False, False, 0)
        self.connect("map", self.refresh)

    def refresh(self, *_):
        self.request([self.script, "--status"], self.display_status)

    def display_status(self, output):
        data = json.loads(output)
        selected = self.monitor.get_active_id()
        self.monitors = {monitor["name"]: monitor for monitor in data["monitors"]}
        self.layout.set_active_id(data["layout"])
        self.monitor.clear()
        for row in self.summary.get_children():
            row.destroy()
        for name, monitor in self.monitors.items():
            kind = "Primary" if monitor["primary"] else "Extended" if monitor["active"] else "Inactive"
            info = f'{kind}  ·  {monitor["mode"]}  ·  {monitor["zoom"]}% zoom' if monitor["active"] else kind
            row = Gtk.Box(spacing=12)
            image = Gtk.Image.new_from_icon_name("video-display-symbolic", Gtk.IconSize.MENU)
            row.pack_start(image, False, False, 0)
            row.pack_start(title(name, "card-title"), True, True, 0)
            row.pack_end(caption(info), False, False, 0)
            self.summary.pack_start(row, False, False, 0)
            self.monitor.append(name, name)
        self.summary.show_all()
        preferred = next((name for name, monitor in self.monitors.items() if monitor["primary"]), None)
        self.monitor.set_active_id(selected if selected in self.monitors else preferred)
        self.apply.set_sensitive(bool(self.monitors))
        self.status.set_text("" if self.monitors else "No connected displays were found.")

    def monitor_changed(self, *_):
        monitor = self.monitors[self.monitor.get_active_id()]
        self.resolution.clear()
        self.resolution.append("auto", "Automatic")
        for mode in monitor["modes"]:
            self.resolution.append(mode, mode)
        self.initial_resolution = monitor["resolution_choice"]
        self.resolution.set_active_id(self.initial_resolution)
        if self.resolution.get_active_id() is None:
            self.resolution.set_active_id("auto")
        self.initial_zoom = str(monitor["zoom_choice"])
        self.zoom.set_active_id(self.initial_zoom)
        if self.zoom.get_active_id() is None:
            self.zoom.set_active_id("0")
        self.use_all.set_active(False)

    def apply_changes(self, _button):
        if self.process is not None or not self.monitor.get_active_id():
            return
        args = [self.script, "--configure", "--layout", self.layout.get_active_id(),
                "--output", self.monitor.get_active_id()]
        resolution, zoom = self.resolution.get_active_id(), self.zoom.get_active_id()
        if resolution != self.initial_resolution:
            args.extend(("--resolution", resolution))
        if zoom != self.initial_zoom or self.use_all.get_active():
            args.extend(("--zoom", zoom))
        if self.use_all.get_active():
            args.append("--all-displays")
        self.status.set_text("Applying display settings…")
        self.request(args, lambda _: self.refresh())


class UsbPage(HardwarePage):
    def __init__(self):
        super().__init__("USB Drives")
        self.script = SCRIPTS / "hardware/usb-media.py"
        self.terminal = None

        content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, border_width=16)
        self.mount_status = title("USB drives", "card-title")
        content.add(self.mount_status)
        self.destination = caption()
        content.add(self.destination)
        row = Gtk.Box(spacing=8)
        self.devices = ThemePicker()
        self.devices.set_hexpand(True)
        row.pack_start(self.devices, True, True, 0)
        self.mount = button("Mount", self.mount_drive, primary=True)
        self.unmount = button("Unmount", lambda _: self.run_usb("unmount"))
        self.mount.set_sensitive(False)
        self.unmount.set_sensitive(False)
        row.pack_end(self.unmount, False, False, 0)
        row.pack_end(self.mount, False, False, 0)
        content.add(row)
        self.pack_start(card(content), False, False, 0)

        refresh = button("Refresh Drives", self.refresh)
        refresh.set_halign(Gtk.Align.START)
        self.pack_start(refresh, False, False, 0)
        self.pack_start(self.status, False, False, 0)
        self.connect("map", self.refresh)

    def refresh(self, *_):
        self.request([self.script, "list"], self.device_status)

    def device_status(self, output):
        data = json.loads(output)
        selected = self.devices.get_active_id()
        self.devices.clear()
        if data["mounted"]:
            device = data["mounted"]
            self.mount_status.set_text(f'Mounted  ·  {device.get("label") or device["path"]}')
        elif data["occupied"]:
            self.mount_status.set_text("Mount location already in use")
        else:
            self.mount_status.set_text("No USB drive mounted here")
        self.destination.set_text(data["target"])
        for device in data["available"]:
            name = device.get("label") or device["path"]
            self.devices.append(device["path"], f'{name}  ·  {device["size"]}  ·  {device["fstype"]}')
        if self.devices.options:
            key = selected if selected in self.devices.options else next(iter(self.devices.options))
            self.devices.set_active_id(key)
        else:
            self.devices.caption.set_text("No available USB drive")
        self.mount.set_sensitive(self.terminal is None and bool(data["available"]) and not data["occupied"])
        self.unmount.set_sensitive(self.terminal is None and data["mounted"] is not None)
        self.status.set_text("")

    def mount_drive(self, _button):
        if self.devices.get_active_id():
            self.run_usb("mount", "--device", self.devices.get_active_id())

    def run_usb(self, action, *options):
        if self.terminal is not None:
            return
        try:
            self.terminal = Gio.Subprocess.new(
                ["alacritty", "--hold", "-T", f"ChadWM USB · {action.capitalize()}",
                 "-e", str(self.script), action, *options], Gio.SubprocessFlags.NONE
            )
        except GLib.Error as error:
            self.status.set_text(str(error))
            return
        self.mount.set_sensitive(False)
        self.unmount.set_sensitive(False)
        self.status.set_text("Follow the prompt in the terminal, then close it to refresh this page.")

        def finished(process, result):
            process.wait_finish(result)
            self.terminal = None
            self.refresh()

        self.terminal.wait_async(None, finished)
