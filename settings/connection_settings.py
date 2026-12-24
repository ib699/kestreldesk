"""NetworkManager and BlueZ controls for the Connections page."""

import json
import re

from gi.repository import Gio, GLib, Gtk, Pango

from hardware_settings import PROJECT, button, caption, card, title
from popups import ACCEPT, CANCEL


class ConnectionPage(Gtk.Box):
    def __init__(self, launch_manager, popups):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, border_width=22, spacing=14)
        self.pack_start(title("Connections"), False, False, 0)
        self.sections = Gtk.Stack()
        tabs = Gtk.StackSwitcher(stack=self.sections)
        tabs.get_style_context().add_class("appearance-tabs")
        for key, name, icon, manager, package in (
            ("wifi", "Wi-Fi & Ethernet", "network-wireless-symbolic", "nm-connection-editor", "nm-connection-editor"),
            ("bluetooth", "Bluetooth", "bluetooth-symbolic", "blueman-manager", "blueman"),
        ):
            advanced = "Network Settings" if key == "wifi" else "Bluetooth Settings"
            page = RadioSection(key, name, icon, advanced, popups,
                                lambda widget, program=manager, dependency=package:
                                launch_manager(widget, program, dependency))
            self.sections.add_titled(page, key, name)
        self.pack_start(tabs, False, False, 0)
        self.pack_start(self.sections, True, True, 0)


class RadioSection(Gtk.Box):
    def __init__(self, kind, name, icon, advanced, popups, open_advanced):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self.kind = kind
        self.popups = popups
        self.script = PROJECT / "config/eww/scripts" / kind
        self.icon = icon
        self.state = ""
        self.process = None
        self.entry = None

        overview = Gtk.Box(spacing=10, border_width=12)
        image = Gtk.Image.new_from_icon_name(icon, Gtk.IconSize.DND)
        image.get_style_context().add_class("connection-icon")
        overview.pack_start(image, False, False, 0)
        heading = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        heading.add(title(name, "card-title"))
        self.summary = caption("Reading status…")
        heading.add(self.summary)
        overview.pack_start(heading, True, True, 0)
        self.toggle = button("Turn On", lambda _: self.run("toggle-power", "Changing power…"))
        self.refresh = button("Scan Devices" if kind == "bluetooth" else "Refresh Wi-Fi", self.scan)
        for control in (self.toggle, self.refresh):
            control.set_sensitive(False)
            control.set_valign(Gtk.Align.CENTER)
            overview.pack_start(control, False, False, 0)
        self.pack_start(card(overview), False, False, 0)

        body = Gtk.Box(spacing=12)
        self.entries = Gtk.ListBox(selection_mode=Gtk.SelectionMode.SINGLE, width_request=270)
        self.entries.get_style_context().add_class("connection-list")
        self.entries.connect("row-selected", self.selected)
        listing = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER, min_content_width=270, vexpand=True)
        listing.add(self.entries)
        body.pack_start(card(listing), False, False, 0)

        detail = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, border_width=12, vexpand=True)
        self.detail_title = title("No selection", "card-title")
        self.detail_title.set_line_wrap(True)
        detail.add(self.detail_title)
        self.properties = Gtk.Grid(column_spacing=12, row_spacing=6)
        scroller = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER, min_content_width=290)
        scroller.add(self.properties)
        detail.pack_start(scroller, True, True, 0)
        actions = Gtk.Box(spacing=6)
        self.connect_button = button("Connect", self.connect_or_disconnect, primary=True)
        self.forget_button = button("Unpair" if kind == "bluetooth" else "Forget Network", self.confirm_forget)
        self.connect_button.set_no_show_all(True)
        self.forget_button.set_no_show_all(True)
        actions.add(self.connect_button)
        actions.add(self.forget_button)
        detail.add(actions)
        body.pack_start(card(detail), True, True, 0)
        self.pack_start(body, True, True, 0)

        footer = Gtk.Box(spacing=10)
        self.notice = caption()
        footer.pack_start(self.notice, True, True, 0)
        footer.pack_end(button(advanced, open_advanced), False, False, 0)
        self.pack_start(footer, False, False, 0)
        self.connect("map", lambda _: self.fetch())

    def fetch(self, message=""):
        self.run("status", message)

    def scan(self, _):
        if self.state == "On":
            self.run("scan", "Looking for devices…" if self.kind == "bluetooth" else "Refreshing Wi-Fi networks…")
        else:
            self.fetch()

    def run(self, action, message="", *arguments):
        if self.process is not None:
            return
        self.notice.set_text(message)
        flags = Gio.SubprocessFlags.STDOUT_PIPE | Gio.SubprocessFlags.STDERR_PIPE
        password_channel = self.kind == "wifi" and action == "connect"
        if password_channel:
            flags |= Gio.SubprocessFlags.STDIN_PIPE
        try:
            self.process = Gio.Subprocess.new([str(self.script), "--settings", action, *arguments], flags)
        except GLib.Error as error:
            self.notice.set_text(error.message)
            return
        self.update_actions()

        def complete(process, result):
            self.process = None
            try:
                _, output, error = process.communicate_utf8_finish(result)
                if not process.get_successful():
                    error = (error or "").strip()
                    if "Namespace NM not available" in error:
                        error = "Install NetworkManager to manage network connections."
                    message = error.splitlines()[-1] if error else "Could not finish the connection action."
                    if action == "status":
                        self.summary.set_text("Unavailable")
                        self.notice.set_text(message)
                    else:
                        self.fetch(message)
                        if password_channel and self.get_mapped() and not self.popups.active:
                            self.popups.message("Could not connect to Wi-Fi", message)
                elif action == "status":
                    self.populate(json.loads(output))
                else:
                    self.fetch()
            except (GLib.Error, ValueError, KeyError) as error:
                self.notice.set_text(str(error))
            self.update_actions()

        if password_channel:
            stream = Gio.DataInputStream.new(self.process.get_stdout_pipe())

            def request_password(stream, result):
                reply = None
                try:
                    line, _ = stream.read_line_finish_utf8(result)
                    if line and self.get_mapped():
                        request = json.loads(line)
                        reply = self.wifi_password(request["network"], request["security"])
                except (GLib.Error, ValueError, KeyError) as error:
                    self.notice.set_text(str(error))
                self.process.communicate_utf8_async(json.dumps(reply) + "\n", None, complete)

            stream.read_line_async(GLib.PRIORITY_DEFAULT, None, request_password)
        else:
            self.process.communicate_utf8_async(None, None, complete)

    def wifi_password(self, network, security):
        content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        entry = Gtk.Entry(placeholder_text="Wi-Fi password", visibility=False)
        entry.get_style_context().add_class("settings-search")
        content.add(entry)
        show = Gtk.CheckButton(label="Show password")
        show.connect("toggled", lambda widget: entry.set_visibility(widget.get_active()))
        content.add(show)

        def ready(buttons):
            connect = buttons[ACCEPT]

            def validate(widget):
                value = widget.get_text()
                valid = bool(value)
                if security == "wpa-psk":
                    valid = 8 <= len(value.encode("utf-8")) <= 63 or bool(re.fullmatch(r"[0-9a-fA-F]{64}", value))
                connect.set_sensitive(valid)

            entry.connect("changed", validate)
            entry.connect("activate", lambda _: self.popups.respond(ACCEPT) if connect.get_sensitive() else None)
            validate(entry)

        password = None

        def remember(widget):
            nonlocal password
            password = widget.get_text()

        entry.connect("changed", remember)
        choice = self.popups.run_card(
            "Connect to Wi-Fi", network,
            [(CANCEL, "Cancel", None), (ACCEPT, "Connect", "suggested-action")],
            content=content, focus=entry, ready=ready,
        )
        return password if choice == ACCEPT else None

    def row_key(self, entry):
        return (entry.get("wired", False), entry.get("profile") or entry["id"])

    def entry_state(self, entry):
        if entry.get("wired"):
            return "Ethernet · Connected"
        if entry["connected"]:
            return "Connected"
        if self.kind == "bluetooth":
            return "Paired" if entry["paired"] else "Nearby"
        if not entry["id"]:
            return "Saved profile"
        security = "Saved" if entry.get("profile") else "Secured" if entry["secured"] else "Open"
        return f'{security} · {entry["signal"]}% signal'

    def populate(self, data):
        self.state = data["state"]
        radios = [item["name"] for item in data["devices"] if item["connected"] and not item.get("wired")]
        self.summary.set_text(f'Connected to {", ".join(radios)}' if radios else {
            "On": "Wi-Fi on" if self.kind == "wifi" else "Bluetooth on",
            "Off": "Wi-Fi off" if self.kind == "wifi" else "Bluetooth off",
            "Blocked": "Wi-Fi blocked by hardware",
            "Unavailable": "Adapter unavailable",
        }[self.state])
        if data.get("notice"):
            self.notice.set_text(data["notice"])
        key = self.row_key(self.entry) if self.entry else None
        for row in self.entries.get_children():
            row.destroy()
        selected = None
        for entry in data["devices"]:
            row = Gtk.ListBoxRow()
            row.entry = entry
            item = Gtk.Box(spacing=8, border_width=8)
            icon = "network-wired-symbolic" if entry.get("wired") else self.icon
            item.add(Gtk.Image.new_from_icon_name(icon, Gtk.IconSize.MENU))
            labels = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            name = title(entry["name"], "card-title")
            name.set_ellipsize(Pango.EllipsizeMode.END)
            name.set_max_width_chars(23)
            labels.add(name)
            labels.add(caption(self.entry_state(entry)))
            item.pack_start(labels, True, True, 0)
            row.set_tooltip_text(entry["name"])
            row.add(item)
            self.entries.add(row)
            if self.row_key(entry) == key and selected is None:
                selected = row
        self.entries.show_all()
        self.entries.select_row(selected or self.entries.get_row_at_index(0))
        if not data["devices"]:
            self.selected(self.entries, None)

    def selected(self, _, row):
        self.entry = row.entry if row else None
        for child in self.properties.get_children():
            child.destroy()
        if self.entry:
            self.detail_title.set_text(self.entry["name"])
            values = {"Status": self.entry_state(self.entry), **self.entry["details"]}
            for index, (key, value) in enumerate((key, value) for key, value in values.items() if value):
                self.properties.attach(caption(key), 0, index, 1, 1)
                label = Gtk.Label(label=value, xalign=0, wrap=True, wrap_mode=Pango.WrapMode.WORD_CHAR, selectable=True)
                label.set_max_width_chars(23)
                self.properties.attach(label, 1, index, 1, 1)
            self.properties.show_all()
        else:
            names = "Bluetooth devices" if self.kind == "bluetooth" else "networks"
            self.detail_title.set_text(f"No {names} found")
        self.update_actions()

    def update_actions(self):
        ready = self.process is None
        power = "Off" if self.state == "On" else "On"
        self.toggle.set_label(f"Turn Wi-Fi {power}" if self.kind == "wifi" else f"Turn {power}")
        self.toggle.set_sensitive(ready and self.state in ("On", "Off"))
        self.refresh.set_label(("Scan Devices" if self.kind == "bluetooth" else "Refresh Wi-Fi")
                               if self.state == "On" else "Refresh List")
        self.refresh.set_sensitive(ready)
        entry = self.entry or {}
        visible = bool(entry.get("id")) and (self.state == "On" or entry.get("wired"))
        if self.kind == "bluetooth":
            visible = visible and entry.get("powered", False)
        self.connect_button.set_visible(bool(visible))
        self.connect_button.set_sensitive(ready)
        self.connect_button.set_label("Disconnect" if entry.get("connected") else
                                      "Pair & Connect" if self.kind == "bluetooth" and not entry.get("paired") else
                                      "Connect")
        self.forget_button.set_visible(bool(entry.get("paired") or entry.get("profile")))
        self.forget_button.set_sensitive(ready)

    def connect_or_disconnect(self, _):
        if self.entry["connected"]:
            action = "disconnect-wired" if self.entry.get("wired") else "disconnect"
            self.run(action, "Disconnecting…", self.entry["id"])
        else:
            self.run("connect", "Connecting…", self.entry["id"])

    def confirm_forget(self, _):
        entry = self.entry
        wireless = self.kind == "wifi"
        verb = "Forget Network" if wireless else "Unpair"
        if wireless:
            detail = ("This will disconnect the network and remove its saved profile." if entry["connected"] else
                      "The saved Wi-Fi profile will be removed.")
        else:
            detail = "You’ll need to pair the device again to reconnect."
        heading = f'{"Forget" if wireless else "Unpair"} {entry["name"]}?'
        if self.popups.message(heading, detail, verb, "Cancel", destructive=True) == ACCEPT:
            identifier = entry["profile"] if wireless else entry["id"]
            self.run("forget", "Forgetting network…" if wireless else "Unpairing…", identifier)
