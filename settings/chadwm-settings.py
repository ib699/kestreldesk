#!/usr/bin/env python3
"""Edit KestrelDesk shortcuts and open the desktop's connection managers."""

from contextlib import ExitStack
import fcntl
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
import tempfile
from threading import Thread

import gi

gi.require_version("Gdk", "3.0")
gi.require_version("Gtk", "3.0")
from gi.repository import Gdk, Gio, GLib, Gtk, Pango

sys.dont_write_bytecode = True
from keybindings import KeyConfig, Shortcut
from theme_settings import Appearance, palette_colors, saved_desktop
from connection_settings import ConnectionPage
from hardware_settings import DisplayPage, PointerPage, UsbPage


SETTINGS = Path(__file__).resolve().parent
SOURCE = SETTINGS.parent / "chadwm"
MASKS = {
    "ControlMask": (Gdk.ModifierType.CONTROL_MASK, "Ctrl"),
    "Mod1Mask": (Gdk.ModifierType.MOD1_MASK, "Alt"),
    "ShiftMask": (Gdk.ModifierType.SHIFT_MASK, "Shift"),
    "Mod4Mask": (Gdk.ModifierType.MOD4_MASK, "Super"),
    "Mod2Mask": (Gdk.ModifierType.MOD2_MASK, "Mod2"),
    "Mod3Mask": (Gdk.ModifierType.MOD3_MASK, "Mod3"),
    "Mod5Mask": (Gdk.ModifierType.MOD5_MASK, "Mod5"),
}
KEY_NAMES = {
    "Return": "Enter", "space": "Space", "Print": "Print Screen",
    "comma": ",", "period": ".", "minus": "-",
    "AudioLowerVolume": "Volume Down", "AudioMute": "Mute",
    "AudioRaiseVolume": "Volume Up", "MonBrightnessUp": "Brightness Up",
    "MonBrightnessDown": "Brightness Down",
}
ACTIONS = {
    "togglequicksettings": "Toggle Quick Settings", "togglebar": "Toggle the top bar",
    "togglegaps": "Toggle window gaps", "togglefloating": "Toggle floating for the window",
    "togglefullscr": "Toggle fullscreen", "tabmode": "Toggle the bottom tab bar",
    "focusstack": ("Focus the next window", "Focus the previous window"),
    "incnmaster": ("Increase master window count", "Decrease master window count"),
    "shiftview": ("View the next workspace", "View the previous workspace"),
    "setmfact": ("Widen the master area", "Narrow the master area"),
    "setcfact": ("Grow the window in its stack", "Shrink the window in its stack"),
    "movestack": ("Move the window forward in the stack", "Move the window back in the stack"),
    "zoom": "Promote the window to master", "incrgaps": ("Increase all gaps", "Decrease all gaps"),
    "incrigaps": ("Increase inner gaps", "Decrease inner gaps"),
    "incrogaps": ("Increase outer gaps", "Decrease outer gaps"),
    "incrihgaps": ("Increase inner horizontal gaps", "Decrease inner horizontal gaps"),
    "incrivgaps": ("Increase inner vertical gaps", "Decrease inner vertical gaps"),
    "incrohgaps": ("Increase outer horizontal gaps", "Decrease outer horizontal gaps"),
    "incrovgaps": ("Increase outer vertical gaps", "Decrease outer vertical gaps"),
    "defaultgaps": "Reset window gaps", "setlayout": "Toggle this workspace’s layout",
    "cyclelayout": ("Select the next layout", "Select the previous layout"),
    "focusmon": ("Focus the next monitor", "Focus the previous monitor"),
    "tagmon": ("Move the window to the next monitor", "Move the window to the previous monitor"),
    "setborderpx": ("Thicken window borders", "Thin window borders"),
    "killclient": "Close the focused window", "restart": "Restart KestrelDesk",
    "restorewin": "Restore a hidden window",
}
LAUNCHERS = {
    "downvol": "Lower the volume", "upvol": "Raise the volume", "mutevol": "Toggle mute",
    "light_down": "Lower the brightness", "light_up": "Raise the brightness",
    "screenshotcmd": "Take a screenshot", "rofi -show drun": "Open the app launcher",
    "usb-media.py": "Mount a USB drive", "alacritty": "Open the terminal",
    "theme-menu.sh": "Open the theme switcher", "chadwm-settings.py": "Open KestrelDesk Settings",
    "displays.sh": "Refresh the display layout", "langcmd": "Switch the keyboard language",
    "chromium": "Open Chromium", "lockcmd": "Lock and hibernate",
    "killall bar.sh chadwm": "End the KestrelDesk session", "thunar": "Open the file manager",
}
SHORTCUT_CATEGORIES = {
    "Apps & tools": "",
    "Workspaces": "view toggleview tag toggletag shiftview",
    "Windows": "focusstack movestack zoom killclient restorewin togglefloating togglefullscr setborderpx",
    "Layouts & gaps": (
        "setlayout cyclelayout tabmode incnmaster setmfact setcfact togglegaps defaultgaps "
        "incrgaps incrigaps incrogaps incrihgaps incrivgaps incrohgaps incrovgaps"
    ),
    "Displays": "focusmon tagmon",
    "Audio & brightness": "",
    "Session & desktop": "togglequicksettings togglebar restart",
    "Other": "",
}


def shortcut_category(binding):
    if binding.function == "spawn":
        arg = binding.argument
        if re.search(r"\.v\s*=\s*(downvol|upvol|mutevol|light_up|light_down)\b", arg):
            return "Audio & brightness"
        if "displays.sh" in arg:
            return "Displays"
        if any(command in arg for command in ("theme-menu.sh", "langcmd", "lockcmd", "killall bar.sh chadwm")):
            return "Session & desktop"
        return "Apps & tools"
    return next((category for category, functions in SHORTCUT_CATEGORIES.items()
                 if binding.function in functions.split()), "Other")


def action_label(binding):
    function, arg = binding.function, binding.argument
    if function == "spawn":
        if "usb-media.py" in arg and "unmount" in arg:
            return "Unmount a USB drive"
        return next((label for name, label in LAUNCHERS.items() if name in arg), f"Run {arg}")
    if function in ("view", "toggleview", "tag", "toggletag"):
        workspace = re.search(r"1\s*<<\s*(\d+)", arg)
        target = f"workspace {int(workspace[1]) + 1}" if workspace else "all workspaces"
        if function == "view" and re.fullmatch(r"{\s*0\s*}", arg):
            return "Return to the previous workspace"
        return {
            "view": f"View {target}", "toggleview": f"Toggle visibility of {target}",
            "tag": f"Send the window to {target}", "toggletag": f"Toggle the window on {target}",
        }[function]
    if function == "setlayout":
        layout = re.search(r"layouts\s*\[\s*(\d+)\s*\]", arg)
        if layout:
            names = ("Tiled", "Monocle", "Spiral", "Dwindle", "Deck", "Bottom stack",
                     "Horizontal bottom stack", "Grid", "Row grid", "Horizontal grid",
                     "Gapless grid", "Centered master", "Centered floating master", "Floating")
            index = int(layout[1])
            return f"Use the {names[index]} layout" if index < len(names) else f"Select layout {index}"
    if function == "setcfact" and re.search(r"=\s*0(?:\.0+)?\s*}", arg):
        return "Reset the window’s stack size"
    if function == "setborderpx" and "default_border" in arg:
        return "Reset window borders"
    label = ACTIONS.get(function, f"{function} {arg}")
    return label[bool(re.search(r"=\s*-", arg))] if isinstance(label, tuple) else label


def key_name(key):
    return key.removeprefix("XF86XK_").removeprefix("XK_")


def keysym(key):
    if re.fullmatch(r"0[xX][\da-fA-F]+|\d+", key):
        return int(key, 0)
    return Gdk.keyval_from_name(key_name(key))


def combination(config, shortcut):
    masks = config.modifiers(shortcut.modifiers) - {"LockMask"}
    value = keysym(shortcut.key)
    return frozenset(masks), value if value != Gdk.KEY_VoidSymbol else shortcut.key


def shortcut_keys(config, shortcut):
    modifiers = config.modifiers(shortcut.modifiers)
    labels = [label for mask, (_, label) in MASKS.items() if mask in modifiers]
    if "LockMask" in modifiers:
        labels.append("Caps Lock")
    name = key_name(shortcut.key)
    labels.append(KEY_NAMES.get(name, name.upper() if len(name) == 1 else name))
    return labels


def set_keycaps(box, config, shortcut):
    for child in box.get_children():
        child.destroy()
    for key in shortcut_keys(config, shortcut):
        cap = Gtk.Label(label=key)
        cap.get_style_context().add_class("keycap")
        box.add(cap)
        cap.show()


def settings_palette():
    colors = palette_colors(saved_desktop()[0])
    return {
        "bg": colors.get("black", "#25282D"),
        "surface": colors.get("grey", "#353C4B"),
        "text": colors.get("white", "#E6EDF3"),
        "accent": colors.get("accent", colors.get("blue", "#A8CCFA")),
    }


def atomic_write(path, contents):
    mode = stat.S_IMODE(path.stat().st_mode) if path.exists() else 0o644
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as pending:
        temporary = Path(pending.name)
        try:
            pending.write(contents.encode())
            pending.flush()
            os.fchmod(pending.fileno(), mode)
            os.replace(temporary, path)
        finally:
            temporary.unlink(missing_ok=True)


def install_binary(binary, destination):
    install = ["install", "-m755", "--", str(binary), str(destination)]
    if not os.access(destination.parent, os.W_OK):
        install = ["alacritty", "-T", "Install KestrelDesk", "-e", "sudo", *install]
    result = subprocess.run(install, capture_output=True, text=True)
    if result.returncode or not destination.is_file() or binary.read_bytes() != destination.read_bytes():
        raise ValueError(result.stderr.strip() or "KestrelDesk could not be installed. Check the authorization in the terminal.")


def rebuild(source, original, updated, install=install_binary):
    header = source / "config.def.h"
    generated = source / "config.h"

    with ExitStack() as stack:
        lock = os.open(source, os.O_RDONLY)
        stack.callback(os.close, lock)
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        staging = Path(stack.enter_context(tempfile.TemporaryDirectory(prefix="chadwm-build-"))) / "chadwm"
        if header.read_text() != original:
            raise ValueError("config.def.h changed on disk. Reopen Settings to load it.")
        shutil.copytree(source, staging, ignore=shutil.ignore_patterns("config.h", "*.o", "dwm"))
        (staging / header.name).write_text(updated)
        result = subprocess.run(["make", "-C", str(staging), "all"], capture_output=True, text=True)
        if result.returncode:
            raise ValueError("KestrelDesk could not build.\n\n" + (result.stderr or result.stdout).strip())

        executable = shutil.which(str(Path.home() / ".local/bin/chadwm")) or shutil.which("chadwm")
        if not executable:
            raise ValueError("KestrelDesk is missing from PATH. Install it once from the project before rebinding.")
        if header.read_text() != original:
            raise ValueError("config.def.h changed during the build. Reopen Settings to load it.")
        old_generated = generated.read_text() if generated.is_file() else None
        refresh_generated = old_generated == original
        try:
            atomic_write(header, updated)
            if refresh_generated:
                atomic_write(generated, updated)
            install(staging / "dwm", Path(executable).resolve())
        except (OSError, ValueError):
            if header.read_text() == updated:
                atomic_write(header, original)
            if refresh_generated and generated.read_text() == updated:
                atomic_write(generated, old_generated)
            raise


class Settings(Gtk.Application):
    def __init__(self):
        super().__init__(application_id="io.github.ib699.ChadwmSettings",
                         flags=Gio.ApplicationFlags.HANDLES_COMMAND_LINE)
        self.add_main_option("appearance", 0, GLib.OptionFlags.NONE, GLib.OptionArg.NONE,
                             "Open the Appearance page", None)
        self.add_main_option("connections", 0, GLib.OptionFlags.NONE, GLib.OptionArg.NONE,
                             "Open the Connections page", None)
        self.window = None
        self.config = None
        self.changes = {}
        self.expanded_categories = set()
        self.shortcut_groups = {}
        self.shortcut_rows = []
        self.query = ()
        self.busy = False
        self.css = Gtk.CssProvider()
        self.palette = None

    def do_command_line(self, command):
        self.activate()
        for page in ("appearance", "connections"):
            if command.get_options_dict().contains(page):
                self.stack.set_visible_child_name(page)
                break
        return 0

    def refresh_style(self, *_):
        palette = settings_palette()
        if palette != self.palette:
            colors = "".join(f"@define-color settings_{name} {value};\n" for name, value in palette.items())
            self.css.load_from_data((colors + (SETTINGS / "chadwm-settings.css").read_text()).encode())
            self.palette = palette

    def do_activate(self):
        if self.window:
            self.window.present()
            return

        Gtk.Settings.get_default().set_property("gtk-application-prefer-dark-theme", True)
        self.window = Gtk.ApplicationWindow(application=self, title="KestrelDesk Settings")
        self.window.set_default_size(960, 620)
        self.window.set_type_hint(Gdk.WindowTypeHint.DIALOG)
        self.window.get_style_context().add_class("chadwm-settings")
        self.refresh_style()
        Gtk.StyleContext.add_provider_for_screen(self.window.get_screen(), self.css,
                                                 Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        self.window.connect("focus-in-event", self.refresh_style)
        self.window.connect("delete-event", self.on_close)
        self.window.connect("destroy", self.on_destroy)

        header = Gtk.HeaderBar(title="KestrelDesk Settings", show_close_button=True)
        header.get_style_context().add_class("settings-header")
        self.window.set_titlebar(header)
        stack = self.stack = Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE, transition_duration=100)
        stack.add_titled(self.connections_page(), "connections", "Connections")
        stack.add_titled(Appearance(self, atomic_write), "appearance", "Appearance")
        stack.add_titled(DisplayPage(), "displays", "Displays")
        stack.add_titled(UsbPage(), "usb", "USB drives")
        stack.add_titled(PointerPage(), "pointer", "Mouse & Touchpad")
        stack.add_titled(self.keyboard_page(), "keyboard", "Keyboard")
        body = Gtk.Box()
        body.pack_start(self.sidebar(stack), False, False, 0)
        body.pack_start(stack, True, True, 0)
        self.window.add(body)
        self.window.connect("key-press-event", self.focus_search, stack)

        try:
            self.load_config((SOURCE / "config.def.h").read_text())
        except (OSError, ValueError) as error:
            self.status.set_text("Shortcuts could not be loaded.")
            self.window.show_all()
            self.message("Could not read the shortcuts", str(error))
            return
        self.window.show_all()
        self.window.set_focus(None)

    def sidebar(self, stack):
        sidebar = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, width_request=164)
        sidebar.get_style_context().add_class("settings-sidebar")
        navigation = Gtk.ListBox(selection_mode=Gtk.SelectionMode.BROWSE)
        rows = {}
        for page, title, icon in (
            ("connections", "Connections", "network-wireless-symbolic"),
            ("appearance", "Appearance", "preferences-desktop-wallpaper-symbolic"),
            ("displays", "Displays", "video-display-symbolic"),
            ("usb", "USB drives", "drive-removable-media-symbolic"),
            ("pointer", "Mouse & Touchpad", "input-mouse-symbolic"),
            ("keyboard", "Keyboard", "input-keyboard-symbolic"),
        ):
            row = Gtk.ListBoxRow()
            row.page = page
            item = Gtk.Box(spacing=10)
            item.add(Gtk.Image.new_from_icon_name(icon, Gtk.IconSize.MENU))
            item.add(Gtk.Label(label=title, xalign=0))
            row.add(item)
            navigation.add(row)
            rows[page] = row

        def navigate(_list, row):
            if row is not None and row.page != stack.get_visible_child_name():
                stack.set_visible_child_name(row.page)

        def select_page(*_):
            row = rows.get(stack.get_visible_child_name())
            if row is not None and row is not navigation.get_selected_row():
                navigation.select_row(row)

        navigation.connect("row-selected", navigate)
        stack.connect("notify::visible-child-name", select_page)
        navigation.select_row(rows["connections"])
        sidebar.pack_start(navigation, False, False, 0)
        return sidebar

    def focus_search(self, _window, event, stack):
        state = event.state & Gtk.accelerator_get_default_mod_mask()
        if event.keyval != Gdk.KEY_f or state != Gdk.ModifierType.CONTROL_MASK:
            return False
        stack.set_visible_child_name("keyboard")
        self.search.grab_focus()
        return True

    def on_close(self, *_):
        if self.busy:
            return True
        if not self.changes:
            return False
        return self.message("Discard shortcut changes?", "The current shortcuts will stay in use.",
                            "Discard", "Keep Editing") != Gtk.ResponseType.ACCEPT

    def on_destroy(self, *_):
        self.window = None
        self.changes.clear()

    def keyboard_page(self):
        page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14, border_width=22)
        title = Gtk.Label(label="Keyboard shortcuts", xalign=0)
        title.get_style_context().add_class("page-title")
        page.pack_start(title, False, False, 0)
        self.search = Gtk.SearchEntry(placeholder_text="Search actions or shortcuts")
        self.search.get_style_context().add_class("settings-search")
        self.search.connect("search-changed", self.on_search)
        toolbar = Gtk.Box(spacing=8)
        self.clear_selection = Gtk.Button(label="Clear Selection", no_show_all=True)
        self.clear_selection.get_style_context().add_class("settings-button")
        self.clear_selection.connect("clicked", self.deselect_shortcuts)
        self.edit_selected = Gtk.Button(label="Edit Selected", no_show_all=True)
        self.edit_selected.get_style_context().add_class("settings-button")
        self.edit_selected.connect("clicked", self.edit_selection)
        toolbar.pack_start(self.search, True, True, 0)
        toolbar.pack_start(self.clear_selection, False, False, 0)
        toolbar.pack_start(self.edit_selected, False, False, 0)
        page.pack_start(toolbar, False, False, 0)

        self.shortcuts = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.group_list = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.shortcuts.pack_start(self.group_list, False, False, 0)
        self.empty = Gtk.Label(label="No shortcuts match your search.", margin=24, no_show_all=True)
        self.empty.get_style_context().add_class("settings-muted")
        self.shortcuts.pack_start(self.empty, False, False, 0)
        self.shortcut_scroll = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER)
        self.shortcut_scroll.get_style_context().add_class("settings-list")
        self.shortcut_scroll.add(self.shortcuts)
        page.pack_start(self.shortcut_scroll, True, True, 0)

        footer = Gtk.Box(spacing=10)
        self.status = Gtk.Label(xalign=0, hexpand=True, ellipsize=Pango.EllipsizeMode.END)
        self.status.get_style_context().add_class("settings-muted")
        self.spinner = Gtk.Spinner(no_show_all=True)
        self.discard = Gtk.Button(label="Discard Changes", no_show_all=True)
        self.discard.get_style_context().add_class("settings-button")
        self.discard.connect("clicked", self.discard_changes)
        self.apply = Gtk.Button(label="Apply & Rebuild", sensitive=False)
        for style in ("settings-button", "suggested-action"):
            self.apply.get_style_context().add_class(style)
        self.apply.connect("clicked", self.start_rebuild)
        for widget in (self.spinner, self.status, self.discard, self.apply):
            footer.pack_start(widget, widget is self.status, True, 0)
        page.pack_start(footer, False, False, 0)
        return page

    def connections_page(self):
        return ConnectionPage(self.launch_manager)

    def launch_manager(self, _button, command, package):
        if not shutil.which(command):
            self.message("Connection manager unavailable", f"Install the {package} package to open these settings.")
            return
        try:
            subprocess.Popen([command])
        except OSError as error:
            self.message("Could not open connection settings", str(error))

    def message(self, title, detail, action=None, cancel="Close"):
        dialog = Gtk.MessageDialog(
            transient_for=self.window, modal=True, text=title, secondary_text=detail,
            message_type=Gtk.MessageType.QUESTION if action else Gtk.MessageType.INFO,
        )
        dialog.get_style_context().add_class("chadwm-settings")
        dialog.add_button(cancel, Gtk.ResponseType.CANCEL).get_style_context().add_class("settings-button")
        if action:
            accept = dialog.add_button(action, Gtk.ResponseType.ACCEPT)
            accept.get_style_context().add_class("settings-button")
        dialog.set_default_response(Gtk.ResponseType.CANCEL)
        response = dialog.run()
        dialog.destroy()
        return response

    def on_search(self, entry):
        query = tuple(entry.get_text().casefold().split())
        if query == self.query:
            return
        self.query = query
        for name, group in self.shortcut_groups.items():
            group.set_expanded(bool(self.query) or name in self.expanded_categories)
        self.refresh_shortcut_filter()
        adjustment = self.shortcut_scroll.get_vadjustment()
        adjustment.set_value(adjustment.get_lower())

    def matches_search(self, row):
        return all(word in row.search_text for word in self.query)

    def refresh_shortcut_filter(self):
        matches = 0
        for group in self.shortcut_groups.values():
            group.rows.invalidate_filter()
            count = sum(self.matches_search(row) for row in group.rows.get_children())
            group.count.set_text(str(count))
            group.set_visible(count > 0)
            matches += count
        self.empty.set_visible(self.config is not None and matches == 0)
        self.update_status()

    def remember_expansion(self, group, _spec, name):
        if not self.query:
            if group.get_expanded():
                self.expanded_categories.add(name)
            else:
                self.expanded_categories.discard(name)

    def add_shortcut_group(self, name):
        group = Gtk.Expander(label_fill=True, expanded=bool(self.query) or name in self.expanded_categories)
        group.get_style_context().add_class("shortcut-category")
        group.connect("notify::expanded", self.remember_expansion, name)
        header = Gtk.Box(spacing=10)
        title = Gtk.Label(label=name, xalign=0, hexpand=True)
        group.count = Gtk.Label()
        group.count.get_style_context().add_class("settings-muted")
        header.pack_start(title, True, True, 0)
        header.pack_end(group.count, False, False, 0)
        group.set_label_widget(header)
        group.rows = Gtk.ListBox(activate_on_single_click=False)
        group.rows.set_filter_func(self.matches_search)
        group.rows.connect("row-activated", lambda _, row: self.edit_shortcut(row))
        group.add(group.rows)
        return group

    def update_shortcut_row(self, row):
        binding = self.config.bindings[row.index]
        shortcut = self.changes.get(row.index, binding.shortcut)
        keys = shortcut_keys(self.config, shortcut)
        row.search_text = (
            f"{row.category} {row.action} {'+'.join(keys)} {' '.join(keys)} {binding.function} {binding.argument}"
        ).casefold()
        set_keycaps(row.keycaps, self.config, shortcut)
        style = row.get_style_context()
        if row.index in self.changes:
            style.add_class("pending")
        else:
            style.remove_class("pending")

    def load_config(self, source):
        config = KeyConfig(source)
        self.config = config
        for group in self.shortcut_groups.values():
            group.destroy()
        self.shortcut_groups.clear()
        self.shortcut_rows.clear()
        for index, binding in enumerate(config.bindings):
            row = Gtk.ListBoxRow()
            row.index = index
            row.action = action_label(binding)
            row.category = shortcut_category(binding)
            row.set_tooltip_text(f"{binding.function} {binding.argument}")
            content = Gtk.Box(spacing=12, margin_start=14, margin_end=12, margin_top=6, margin_bottom=6)
            row.checkbox = Gtk.CheckButton(valign=Gtk.Align.CENTER)
            row.checkbox.get_accessible().set_name(f"Select shortcut for {row.action}")
            row.checkbox.connect("toggled", lambda *_: self.update_status())
            action = Gtk.Label(label=row.action, xalign=0, hexpand=True, ellipsize=Pango.EllipsizeMode.END)
            row.keycaps = Gtk.Box(spacing=4, halign=Gtk.Align.END, valign=Gtk.Align.CENTER)
            edit = Gtk.Button(label="Edit")
            edit.get_style_context().add_class("settings-button")
            edit.set_tooltip_text(f"Change shortcut for {row.action}")
            edit.connect("clicked", lambda _, target: self.edit_shortcut(target), row)
            content.pack_start(row.checkbox, False, False, 0)
            content.pack_start(action, True, True, 0)
            content.pack_start(row.keycaps, False, False, 0)
            content.pack_end(edit, False, False, 0)
            row.add(content)
            self.update_shortcut_row(row)
            if row.category not in self.shortcut_groups:
                self.shortcut_groups[row.category] = self.add_shortcut_group(row.category)
            self.shortcut_groups[row.category].rows.add(row)
            self.shortcut_rows.append(row)
        for name in SHORTCUT_CATEGORIES:
            if name in self.shortcut_groups:
                group = self.shortcut_groups[name]
                self.group_list.pack_start(group, False, False, 0)
                group.show_all()
                group.set_no_show_all(True)
        self.refresh_shortcut_filter()

    def deselect_shortcuts(self, _button):
        for row in self.shortcut_rows:
            row.checkbox.set_active(False)

    def edit_selection(self, _button):
        selected = [row for row in self.shortcut_rows if row.checkbox.get_active()]
        for step, row in enumerate(selected, 1):
            response = self.edit_shortcut(row, (step, len(selected)) if len(selected) > 1 else None)
            if response not in (Gtk.ResponseType.ACCEPT, Gtk.ResponseType.REJECT):
                break

    def discard_changes(self, _button):
        for row in self.shortcut_rows:
            if self.changes.pop(row.index, None):
                self.update_shortcut_row(row)
        self.refresh_shortcut_filter()

    def update_status(self):
        if self.config is None:
            return
        self.shortcuts.set_sensitive(not self.busy)
        selected = sum(row.checkbox.get_active() for row in self.shortcut_rows)
        self.clear_selection.set_visible(bool(selected) and not self.busy)
        self.edit_selected.set_visible(bool(selected) and not self.busy)
        self.apply.set_sensitive(bool(self.changes) and not self.busy)
        self.discard.set_visible(bool(self.changes) and not self.busy)
        self.spinner.set_visible(self.busy)
        self.spinner.set_property("active", self.busy)
        if self.busy:
            text = "Building and installing KestrelDesk…"
        elif selected or self.changes:
            count = len(self.changes)
            unsaved = "1 unsaved change" if count == 1 else f"{count} unsaved changes"
            parts = ([f"{selected} selected"] if selected else []) + ([unsaved] if count else [])
            text = " · ".join(parts)
        elif self.query:
            count = sum(self.matches_search(row) for row in self.shortcut_rows)
            text = "1 matching shortcut" if count == 1 else f"{count} matching shortcuts"
        else:
            text = f"{len(self.config.bindings)} shortcuts"
        self.status.set_text(text)

    def edit_shortcut(self, row, progress=None):
        if self.busy:
            return

        index = row.index
        current = self.changes.get(index, self.config.bindings[index].shortcut)
        row.get_parent().select_row(row)
        dialog = Gtk.Dialog(title="Change Shortcut", transient_for=self.window, modal=True)
        dialog.get_style_context().add_class("chadwm-settings")
        cancel = dialog.add_button("Stop" if progress else "Cancel", Gtk.ResponseType.CANCEL)
        cancel.get_style_context().add_class("settings-button")
        if progress:
            dialog.add_button("Skip", Gtk.ResponseType.REJECT).get_style_context().add_class("settings-button")
        accept = dialog.add_button("Use Shortcut", Gtk.ResponseType.ACCEPT)
        for style in ("settings-button", "suggested-action"):
            accept.get_style_context().add_class(style)
        dialog.set_response_sensitive(Gtk.ResponseType.ACCEPT, False)
        content = dialog.get_content_area()
        content.set_border_width(20)
        content.set_spacing(14)
        content.set_size_request(365, -1)
        if progress:
            step = Gtk.Label(label=f"Shortcut {progress[0]} of {progress[1]}")
            step.get_style_context().add_class("settings-muted")
            content.add(step)
        title = Gtk.Label(label=row.action, wrap=True)
        title.get_style_context().add_class("capture-action")
        content.add(title)
        capture_frame = Gtk.Box(halign=Gtk.Align.FILL)
        capture_frame.get_style_context().add_class("capture-keys")
        preview = Gtk.Box(spacing=6, halign=Gtk.Align.CENTER, hexpand=True)
        set_keycaps(preview, self.config, current)
        capture_frame.add(preview)
        content.add(capture_frame)
        hint = Gtk.Label(label="Waiting for the keyboard…", wrap=True)
        hint.get_style_context().add_class("settings-muted")
        content.add(hint)
        candidate = None
        grabbed = False

        def capture(_dialog, event):
            nonlocal candidate
            if event.is_modifier:
                return True
            keymap = Gdk.Keymap.get_for_display(dialog.get_display())
            found, value, *_ = keymap.translate_keyboard_state(event.hardware_keycode, Gdk.ModifierType(0), 0)
            if not found or value in (0, Gdk.KEY_VoidSymbol):
                return True

            masks = [name for name, (flag, _) in MASKS.items()
                     if event.state & flag and name != "Mod2Mask"]
            default = self.config.modifiers("MODKEY") if "MODKEY" in self.config.aliases else set()
            if default and default.issubset(masks):
                masks = ["MODKEY", *(name for name in masks if name not in default)]
            prefix = "XF86XK_" if value & 0xFFFF0000 == 0x10080000 else "XK_"
            name = Gdk.keyval_name(value)
            key = prefix + name if name and re.fullmatch(r"\w+", name) else hex(value)
            candidate = Shortcut("|".join(masks) or "0", key)
            set_keycaps(preview, self.config, candidate)

            signature = combination(self.config, candidate)
            conflict = next((
                action_label(binding) for other, binding in enumerate(self.config.bindings)
                if other != index
                and signature == combination(self.config, self.changes.get(other, binding.shortcut))
            ), None)
            hint.set_text(f"Already assigned to “{conflict}”." if conflict else "Ready to use.")
            dialog.set_response_sensitive(Gtk.ResponseType.ACCEPT, conflict is None)
            return True

        dialog.connect("key-press-event", capture)
        dialog.show_all()
        # DWM passively grabs its global shortcuts. Capture them here as well.
        seat = dialog.get_display().get_default_seat()

        def grab_keyboard():
            nonlocal grabbed, grab_timer
            result = seat.grab(dialog.get_window(), Gdk.SeatCapabilities.KEYBOARD,
                               False, None, None, None, None)
            grabbed = result == Gdk.GrabStatus.SUCCESS
            if not grabbed:
                hint.set_text("Release any held keys to start recording.")
                return GLib.SOURCE_CONTINUE
            hint.set_text("Press the new shortcut.")
            grab_timer = None
            return GLib.SOURCE_REMOVE

        # Wait for the window manager to map the dialog before asking X11 for a grab.
        grab_timer = GLib.timeout_add(60, grab_keyboard)
        try:
            response = dialog.run()
        finally:
            if grab_timer is not None:
                GLib.source_remove(grab_timer)
            if grabbed:
                seat.ungrab()
            dialog.destroy()
        if response == Gtk.ResponseType.ACCEPT and candidate:
            if combination(self.config, candidate) == combination(self.config, self.config.bindings[index].shortcut):
                self.changes.pop(index, None)
            else:
                self.changes[index] = candidate
            self.update_shortcut_row(row)
            self.refresh_shortcut_filter()
        return response

    def start_rebuild(self, _button):
        self.busy = True
        self.update_status()
        original = self.config.source
        updated = self.config.render(self.changes)

        def work():
            try:
                rebuild(SOURCE, original, updated)
            except (OSError, ValueError) as error:
                GLib.idle_add(self.finish_rebuild, updated, str(error))
            else:
                GLib.idle_add(self.finish_rebuild, updated, None)

        Thread(target=work, daemon=True).start()

    def finish_rebuild(self, updated, error):
        self.busy = False
        if error is not None:
            self.update_status()
            self.message("Could not apply the shortcuts", error)
            return
        self.changes.clear()
        self.load_config(updated)
        if self.message(
            "Restart your computer?",
            "KestrelDesk rebuilt and installed successfully. Save your work before restarting to load the new shortcuts.",
            "Reboot", "Later",
        ) == Gtk.ResponseType.ACCEPT:
            try:
                result = subprocess.run(["systemctl", "reboot"], capture_output=True, text=True)
                if result.returncode:
                    self.message("Could not reboot", result.stderr.strip())
            except OSError as reboot_error:
                self.message("Could not reboot", str(reboot_error))


if __name__ == "__main__":
    sys.exit(Settings().run(sys.argv))
