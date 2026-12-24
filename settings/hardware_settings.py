"""Display and USB pages backed by ChadWM's session scripts."""

import json
import math
from pathlib import Path
import shutil
import sys
import time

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


class DisplayPage(HardwarePage):
    def __init__(self):
        super().__init__("Displays")
        self.script = SCRIPTS / "hardware/displays.sh"
        self.monitors = {}
        self.primary_output = None
        self.mirror_modes = []
        self.mirror = {}
        self.refreshing = False

        self.summary = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.SINGLE, activate_on_single_click=True,
                                   column_spacing=10, row_spacing=10, max_children_per_line=3,
                                   homogeneous=True)
        self.summary.get_style_context().add_class("display-cards")
        self.summary.connect("selected-children-changed", self.display_selected)
        self.pack_start(self.summary, False, False, 0)

        layout = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, border_width=14)
        grid = Gtk.Grid(column_spacing=16, row_spacing=10)
        self.layout = ThemePicker()
        for key, label in (
            ("extend", "Extend displays"), ("mirror", "Mirror displays"),
            ("primary-only", "Primary display only"), ("external-only", "External display only"),
            ("single", "Selected display only"),
        ):
            self.layout.append(key, label)
        self.monitor = None
        self.resolution = ThemePicker()
        self.side = ThemePicker()
        self.side.append("right", "To the right of the primary display")
        self.side.append("left", "To the left of the primary display")
        self.zoom = ThemePicker()
        self.zoom.append("0", "Automatic")
        for value in (50, 67, 75, 80, 90, 100, 110, 125, 133, 150, 175, 200):
            self.zoom.append(str(value), f"{value}%")
        field(grid, 0, "Display layout", self.layout)
        field(grid, 1, "External display position", self.side)
        field(grid, 2, "Resolution", self.resolution)
        field(grid, 3, "Desktop zoom", self.zoom)
        self.use_all = Gtk.CheckButton(label="Use this zoom on all displays")
        grid.attach(self.use_all, 1, 4, 1, 1)
        layout.add(grid)
        self.layout_hint = caption()
        layout.add(self.layout_hint)
        self.pack_start(card(layout), False, False, 0)

        self.pack_start(self.status, False, False, 0)
        footer = Gtk.Box(spacing=8)
        footer.pack_start(button("Refresh Displays", self.refresh), False, False, 0)
        self.apply = button("Apply Display Settings", self.apply_changes, primary=True)
        self.apply.set_sensitive(False)
        footer.pack_end(self.apply, False, False, 0)
        self.pack_start(footer, False, False, 0)
        self.connect("map", self.refresh)
        self.layout.connect("changed", self.update_controls)

    def refresh(self, *_):
        self.request([self.script, "--status"], self.display_status)

    def display_status(self, output):
        data = json.loads(output)
        self.refreshing = True
        selected = self.monitor
        self.monitors = {monitor["name"]: monitor for monitor in data["monitors"]}
        self.primary_output = data["primary_output"]
        self.mirror_modes = data["mirror_modes"]
        self.mirror = data["mirror"]
        if data["layout"] in ("single", "external-only") and data["single_output"] in self.monitors:
            selected = data["single_output"]
        self.side.set_active_id(data["external_side"])
        self.monitor = None
        for row in self.summary.get_children():
            row.destroy()
        selected_card = None
        for name, monitor in self.monitors.items():
            kind = ("Primary" if monitor["primary"] else "Mirrored" if monitor["mirrored"] else
                    "Extended" if monitor["active"] else "Off")
            mode = monitor["mode"].replace("x", " × ", 1)
            details = f'{mode}  ·  {monitor["zoom"]}% zoom' if monitor["active"] else "Connected"
            item = Gtk.FlowBoxChild()
            item.output = name
            row = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4, border_width=12)
            heading = Gtk.Box(spacing=8)
            heading.pack_start(Gtk.Image.new_from_icon_name("video-display-symbolic", Gtk.IconSize.MENU),
                               False, False, 0)
            heading.pack_start(title(monitor["title"], "card-title"), True, True, 0)
            row.add(heading)
            row.add(caption(f"{name}  ·  {kind}"))
            row.add(caption(details))
            item.add(row)
            self.summary.add(item)
            if name == selected or selected not in self.monitors and name == self.primary_output:
                selected_card = item
        self.summary.show_all()
        if selected_card:
            self.summary.select_child(selected_card)
        self.layout.set_active_id(data["layout"])
        self.refreshing = False
        self.update_controls()
        self.status.set_text("" if self.monitors else "No connected displays were found.")

    def display_selected(self, *_):
        chosen = self.summary.get_selected_children()
        if not chosen:
            return
        self.monitor = chosen[0].output
        self.update_controls()

    def update_controls(self, *_):
        if self.refreshing:
            return
        layout = self.layout.get_active_id()
        chosen = self.monitor if self.monitor in self.monitors else self.primary_output
        if layout == "primary-only":
            chosen = self.primary_output
        elif layout == "external-only":
            external = [name for name, monitor in self.monitors.items() if not monitor["built_in"]]
            if chosen not in external:
                chosen = next((name for name in external if self.monitors[name]["primary"]),
                              next(iter(external), None))
        if chosen and chosen != self.monitor:
            item = next((child for child in self.summary.get_children() if child.output == chosen), None)
            if item and item not in self.summary.get_selected_children():
                self.summary.select_child(item)
                return

        mirrored = layout == "mirror"
        monitor = self.monitors.get(chosen, {})
        modes = self.mirror_modes if mirrored else monitor.get("modes", [])
        self.side.set_sensitive(layout == "extend")
        self.use_all.set_sensitive(not mirrored and bool(modes))
        self.resolution.set_sensitive(bool(modes))
        self.zoom.set_sensitive(bool(modes))
        self.apply.set_sensitive(bool(modes))
        self.layout_hint.set_text({
            "mirror": ("Displays share a resolution and zoom."
                       if modes else "Connect two displays with a shared resolution to mirror."),
            "primary-only": "Use the built-in display when available.",
            "external-only": ("Only the selected external display stays on."
                              if chosen else "Connect an external display to use this layout."),
            "single": "Only the display selected above stays on.",
        }.get(layout, ""))
        self.resolution.clear()
        self.resolution.append("auto", "Automatic")
        for mode in modes:
            self.resolution.append(mode, mode.replace("x", " × ", 1))
        self.initial_resolution = (self.mirror.get("resolution", "auto") if mirrored else
                                   monitor.get("resolution_choice", "auto"))
        if self.initial_resolution not in self.resolution.options:
            self.initial_resolution = "auto"
        self.resolution.set_active_id(self.initial_resolution)
        self.initial_zoom = str(self.mirror.get("zoom", 0) if mirrored else monitor.get("zoom_choice", 0))
        if self.initial_zoom not in self.zoom.options:
            self.initial_zoom = "0"
        self.zoom.set_active_id(self.initial_zoom)
        self.use_all.set_active(False)

    def apply_changes(self, _button):
        if self.process is not None or not self.monitor:
            return
        args = [str(self.script), "--preview", "--layout", self.layout.get_active_id(),
                "--external-side", self.side.get_active_id(), "--output", self.monitor]
        resolution, zoom = self.resolution.get_active_id(), self.zoom.get_active_id()
        if resolution != self.initial_resolution:
            args.extend(("--resolution", resolution))
        if zoom != self.initial_zoom or self.use_all.get_active():
            args.extend(("--zoom", zoom))
        if self.use_all.get_active():
            args.append("--all-displays")
        self.status.set_text("Applying display settings…")
        pipes = (Gio.SubprocessFlags.STDIN_PIPE | Gio.SubprocessFlags.STDOUT_PIPE |
                 Gio.SubprocessFlags.STDERR_PIPE)
        try:
            self.process = Gio.Subprocess.new(args, pipes)
        except GLib.Error as error:
            self.status.set_text(str(error))
            return
        self.apply.set_sensitive(False)
        stream = Gio.DataInputStream.new(self.process.get_stdout_pipe())
        stream.read_line_async(GLib.PRIORITY_DEFAULT, None, self.preview_ready)

    def preview_ready(self, stream, result):
        try:
            line, _ = stream.read_line_finish_utf8(result)
            if line:
                self.confirm_display(json.loads(line)["deadline"])
                return
        except (GLib.Error, ValueError, KeyError) as error:
            self.status.set_text(str(error))
        self.finish_preview(False)

    def confirm_display(self, deadline):
        dialog = Gtk.MessageDialog(
            transient_for=self.get_toplevel(), destroy_with_parent=True, modal=True,
            text="Keep these display settings?", message_type=Gtk.MessageType.QUESTION,
        )
        dialog.get_style_context().add_class("chadwm-settings")
        dialog.add_button("Revert", Gtk.ResponseType.CANCEL)
        keep = dialog.add_button("Keep Changes", Gtk.ResponseType.ACCEPT)
        keep.get_style_context().add_class("suggested-action")
        dialog.set_default_response(Gtk.ResponseType.CANCEL)
        timer = None

        def finish(_dialog, response):
            dialog.destroy()
            self.finish_preview(response == Gtk.ResponseType.ACCEPT and time.monotonic() < deadline)

        def tick():
            remaining = math.ceil(deadline - time.monotonic())
            if remaining <= 0:
                dialog.response(Gtk.ResponseType.CANCEL)
                return GLib.SOURCE_REMOVE
            dialog.format_secondary_text(f"Reverting in {remaining} second{'s' if remaining != 1 else ''}.")
            return GLib.SOURCE_CONTINUE

        def stop_timer(*_):
            if timer and GLib.MainContext.default().find_source_by_id(timer):
                GLib.source_remove(timer)

        dialog.connect("response", finish)
        dialog.connect("destroy", stop_timer)
        dialog.show_all()
        timer = GLib.timeout_add(200, tick)
        tick()

    def finish_preview(self, keep):
        process = self.process
        pipe = process.get_stdin_pipe()
        try:
            pipe.write_all(b"keep\n" if keep else b"revert\n", None)
            pipe.close(None)
        except GLib.Error:
            pass

        def completed(child, result):
            self.process = None
            child.wait_finish(result)
            if child.get_successful():
                self.refresh()
            else:
                error = Gio.DataInputStream.new(child.get_stderr_pipe())
                message, _ = error.read_line_utf8(None)
                self.status.set_text(message or "The display changes could not be applied.")
                self.apply.set_sensitive(True)

        process.wait_async(None, completed)


class UsbPage(HardwarePage):
    def __init__(self):
        super().__init__("USB Drives")
        self.script = SCRIPTS / "hardware/usb-media.py"

        content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, border_width=16)
        self.mount_status = title("Removable storage", "card-title")
        content.add(self.mount_status)
        self.destination = caption()
        content.add(self.destination)
        row = Gtk.Box(spacing=8)
        self.devices = ThemePicker()
        self.devices.set_hexpand(True)
        self.drives = {}
        self.location_busy = False
        row.pack_start(self.devices, True, True, 0)
        self.mount = button("Mount", self.mount_drive, primary=True)
        self.unmount = button("Unmount", self.unmount_drive)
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
        self.devices.connect("changed", self.drive_selected)
        self.connect("map", self.refresh)
        self.volumes = Gio.VolumeMonitor.get()
        for event in ("mount-added", "mount-removed", "volume-added", "volume-removed"):
            self.volumes.connect(event, self.volumes_changed)

    def volumes_changed(self, *_):
        if self.get_mapped():
            self.refresh()

    def refresh(self, *_):
        self.request([self.script, "list"], self.device_status)

    def device_status(self, output):
        data = json.loads(output)
        selected = self.devices.get_active_id()
        self.target = data["target"]
        self.location_busy = data["occupied"]
        self.drives = {device["path"]: device for device in data["mounted_drives"] + data["available"]}
        self.devices.clear()
        for device in self.drives.values():
            name = device.get("label") or device["path"]
            state = "Mounted" if device.get("location") else device["fstype"]
            self.devices.append(device["path"], f'{name}  ·  {device["size"]}  ·  {state}')
        if self.devices.options:
            key = selected if selected in self.devices.options else next(iter(self.devices.options))
            self.devices.set_active_id(key)
        else:
            self.devices.caption.set_text("No USB drive connected")
        self.drive_selected()
        self.status.set_text("")

    def drive_selected(self, *_):
        drive = self.drives.get(self.devices.get_active_id())
        location = drive.get("location") if drive else None
        self.mount.set_sensitive(bool(drive) and not location and not self.location_busy)
        self.unmount.set_sensitive(bool(location))
        if not drive:
            self.mount_status.set_text("Removable storage")
            self.destination.set_text("Connect a USB drive to get started.")
        elif location:
            self.mount_status.set_text("Mounted")
            self.destination.set_text(location)
        elif self.location_busy:
            self.mount_status.set_text("Mount location already in use")
            self.destination.set_text(self.target)
        else:
            self.mount_status.set_text("Ready to mount")
            self.destination.set_text(self.target)

    def mount_drive(self, _button):
        if self.devices.get_active_id():
            self.run_usb("mount", "--device", self.devices.get_active_id())

    def unmount_drive(self, _button):
        if self.devices.get_active_id():
            self.run_usb("unmount", "--device", self.devices.get_active_id())

    def run_usb(self, action, *options):
        if self.process is not None:
            return
        self.status.set_text("Mounting drive…" if action == "mount" else "Unmounting drive…")
        self.request([self.script, action, *options], lambda _: self.refresh())


class PointerPage(HardwarePage):
    def __init__(self):
        super().__init__("Mouse & Touchpad")
        self.command = [sys.executable, SCRIPTS / "hardware/pointer_settings.py"]
        self.initial = {}
        self.updating = False
        grid = Gtk.Grid(column_spacing=16, row_spacing=16, border_width=16)
        self.speed = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, -100, 100, 5)
        self.speed.set_digits(0)
        self.speed.add_mark(0, Gtk.PositionType.BOTTOM, None)
        self.speed.connect("format-value", lambda _, value: f"{value:+.0f}%" if value else "0%")
        field(grid, 0, "Pointer speed", self.speed)
        self.toggles = {}
        for row, key, label in ((1, "scroll", "Natural scrolling"), (2, "tap", "Tap to click")):
            toggle = self.toggles[key] = Gtk.Switch()
            field(grid, row, label, toggle)
            toggle.set_halign(Gtk.Align.START)
            toggle.connect("notify::active", self.settings_changed)
        self.speed.set_sensitive(False)
        self.speed.connect("value-changed", self.settings_changed)
        for toggle in self.toggles.values():
            toggle.set_sensitive(False)
        self.pack_start(card(grid), False, False, 0)
        self.pack_start(caption("Pointer speed applies to the mouse and touchpad. Scrolling and tapping apply to the touchpad."), False, False, 0)
        self.pack_start(self.status, False, False, 0)
        self.apply = button("Apply Pointer Settings", self.apply_changes, primary=True)
        self.apply.set_halign(Gtk.Align.END)
        self.apply.set_sensitive(False)
        self.pack_start(self.apply, False, False, 0)
        self.connect("map", self.refresh)

    def refresh(self, *_):
        if not shutil.which("xinput"):
            self.status.set_text("Install xorg-xinput to adjust pointer settings.")
            return
        self.request([*self.command, "--status"], self.load_preferences)

    def load_preferences(self, output):
        self.initial = json.loads(output)
        self.updating = True
        self.speed.set_value(self.initial["speed"] or 0)
        self.speed.set_sensitive(self.initial["speed"] is not None)
        for key, toggle in self.toggles.items():
            toggle.set_active(bool(self.initial[key]))
            toggle.set_sensitive(self.initial[key] is not None)
        self.updating = False
        self.settings_changed()
        if not any(value is not None for value in self.initial.values()):
            self.status.set_text("No supported pointer devices were found.")

    def changes(self):
        values = {"speed": round(self.speed.get_value())}
        values.update({key: int(toggle.get_active()) for key, toggle in self.toggles.items()})
        return {key: value for key, value in values.items()
                if self.initial.get(key) is not None and value != self.initial[key]}

    def settings_changed(self, *_):
        if not self.updating:
            self.apply.set_sensitive(bool(self.changes()))

    def apply_changes(self, _button):
        if self.process is not None:
            return
        options = [token for key, value in self.changes().items() for token in (f"--{key}", str(value))]
        if options:
            self.request([*self.command, *options], self.applied)

    def applied(self, _output):
        self.status.set_text("Pointer settings saved.")
        self.refresh()
