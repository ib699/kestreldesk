"""Appearance controls for KestrelDesk Settings."""

import colorsys
from math import sqrt
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
from threading import Thread
import tomllib

from gi.repository import GdkPixbuf, GLib, GObject, Gtk, Pango

PROJECT = Path(__file__).resolve().parents[1]
PALETTES = PROJECT / "themes/bar"
DEFAULT_WALLPAPER = PROJECT / "assets/wallpapers/chad.png"
GTK_THEME_ASSETS = PROJECT / "themes/gtk"
WALLPAPERS = PROJECT / "assets/wallpapers/ml4w"
SHIKAI_WALLPAPERS = Path("/usr/share/web-greeter/themes/shikai/assets/media/wallpapers")
GREETER_CONFIG = Path("/etc/lightdm/web-greeter.toml")
THEME_STATE = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state") / "chadwm/theme"
THEME_DIRECTIVE = re.compile(
    r'/\*.*?\*/|//[^\n]*|(?P<directive>^[ \t]*@theme[ \t]+"(?P<theme>(?:\\.|[^"\\\n])*)"[ \t]*;?)',
    re.M | re.S,
)


def saved_desktop():
    try:
        lines = THEME_STATE.read_text().splitlines()
    except OSError:
        lines = []
    palette = lines[0] if lines and re.fullmatch(r"[a-z0-9_-]+", lines[0]) else "tundra"
    if not (PALETTES / palette).is_file():
        palette = "tundra"
    wallpaper = Path(lines[1]) if len(lines) > 1 else DEFAULT_WALLPAPER
    return palette, wallpaper.resolve() if wallpaper.is_file() else DEFAULT_WALLPAPER


def palette_colors(palette):
    return dict(re.findall(r"^(\w+)=(#[0-9a-fA-F]{6})$", (PALETTES / palette).read_text(), re.M))


def wallpaper_catalog():
    for line in (PROJECT / "themes/wallpapers.tsv").read_text().splitlines():
        palette, filename, _ = line.split("\t")
        title = Path(filename).stem.replace("-", " ").replace("_", " ").capitalize()
        yield palette, WALLPAPERS / filename, title


def shikai_wallpapers():
    directories = [SHIKAI_WALLPAPERS]
    try:
        with GREETER_CONFIG.open("rb") as config:
            greeter = tomllib.load(config)
        if greeter.get("greeter", {}).get("theme") == "shikai":
            directory = greeter.get("branding", {}).get("background-images-dir")
            if isinstance(directory, str) and Path(directory).is_absolute():
                directories.insert(0, Path(directory))
    except (OSError, ValueError):
        pass
    seen = set()
    for directory in dict.fromkeys(directories):
        try:
            paths = sorted(directory.iterdir())
        except OSError:
            continue
        for path in paths:
            if path.suffix.casefold() not in (".jpg", ".jpeg", ".png", ".webp", ".avif") or not path.is_file():
                continue
            canonical = path.resolve()
            if canonical in seen:
                continue
            seen.add(canonical)
            name = re.sub(r"^Wallpaper(?=\d)", "", path.stem, flags=re.IGNORECASE)
            yield "unmatched", canonical, f"Shikai {name}"


def color_profile(pixbuf):
    """Compare small samples by hue, saturation and brightness."""
    pixels = pixbuf.get_pixels()
    stride = pixbuf.get_rowstride()
    channels = pixbuf.get_n_channels()
    hues = [0.0] * 12
    brightness = saturation = samples = 0
    for y in range(0, pixbuf.get_height(), 6):
        for x in range(0, pixbuf.get_width(), 6):
            offset = y * stride + x * channels
            r, g, b = (component / 255 for component in pixels[offset:offset + 3])
            hue, strength, value = colorsys.rgb_to_hsv(r, g, b)
            weight = strength * sqrt(value)
            bucket = hue * len(hues)
            index = int(bucket)
            fraction = bucket - index
            hues[index] += weight * (1 - fraction)
            hues[(index + 1) % len(hues)] += weight * fraction
            brightness += value
            saturation += strength
            samples += 1
    return [*(sqrt(value / samples) for value in hues), brightness / samples, saturation / samples]


def matching_palette(profile, references):
    return min(references, key=lambda match: sum((a - b) ** 2 for a, b in zip(profile, match[1])))[0]


def config_home():
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")


def data_home():
    return Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share")


def rofi_config():
    return config_home() / "rofi/config.rasi"


def rofi_themes():
    config_dir = rofi_config().parent
    data_dirs = (os.environ.get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share").split(":")
    locations = [config_dir / "themes", data_home() / "rofi/themes"]
    locations.extend(Path(path) / "rofi/themes" for path in data_dirs if path)
    locations.append(PROJECT / "themes/rofi")

    themes = {}
    for location in locations:
        for path in location.glob("*.rasi"):
            if path.is_file():
                themes.setdefault(path.stem, path)
    return dict(sorted(themes.items(), key=lambda entry: entry[0].casefold()))


def read_config(path):
    try:
        return path.read_text()
    except FileNotFoundError:
        return ""


def active_rofi_theme(contents):
    themes = [item["theme"] for item in THEME_DIRECTIVE.finditer(contents) if item["directive"]]
    return themes[-1] if themes else ""


def with_rofi_theme(contents, theme):
    contents = THEME_DIRECTIVE.sub(lambda item: "" if item["directive"] else item[0], contents).rstrip()
    if theme:
        escaped = str(theme).replace("\\", "\\\\").replace('"', '\\"')
        contents += f'\n\n@theme "{escaped}"'
    return contents.strip("\n") + "\n"


def gtk_settings_section(contents):
    return re.search(r"^\[Settings\][ \t]*\n(?P<settings>.*?)(?=^\[|\Z)", contents, re.M | re.S)


def gtk_theme_name(contents):
    section = gtk_settings_section(contents)
    if section:
        theme = re.search(r"^[ \t]*gtk-theme-name[ \t]*=[ \t]*(.+?)\s*$", section["settings"], re.M)
        if theme:
            return theme[1]
    return ""


def with_gtk_theme(contents, theme):
    line = f"gtk-theme-name={theme}\n"
    section = gtk_settings_section(contents)
    if section is None:
        return contents.rstrip() + ("\n\n" if contents.strip() else "") + "[Settings]\n" + line
    settings, replaced = re.subn(r"^[ \t]*gtk-theme-name[ \t]*=[^\n]*\n?", line,
                                section["settings"], flags=re.M)
    if not replaced:
        settings = line + settings
    return contents[:section.start("settings")] + settings + contents[section.end("settings"):]


def install_gtk_theme(theme):
    themes = data_home() / "themes"
    themes.mkdir(parents=True, exist_ok=True)
    destination = themes / theme.name
    if destination.exists():
        return
    with tempfile.TemporaryDirectory(dir=themes) as staging:
        candidate = Path(staging) / theme.name
        shutil.copytree(theme, candidate)
        candidate.rename(destination)


def option_row(key, title, colors):
    row = Gtk.ListBoxRow()
    row.key = key
    row.title = title
    row.colors = colors
    item = Gtk.Box(spacing=9)
    item.pack_start(Gtk.Label(label=title, xalign=0, hexpand=True), True, True, 0)
    if colors:
        swatches = Gtk.Label()
        swatches.set_markup("  ".join(f'<span foreground="{color}">●</span>' for color in colors))
        item.pack_end(swatches, False, False, 0)
    row.add(item)
    return row


class ThemePicker(Gtk.MenuButton):
    __gsignals__ = {"changed": (GObject.SignalFlags.RUN_LAST, None, ())}

    def __init__(self, search_placeholder=None):
        super().__init__(direction=Gtk.ArrowType.DOWN)
        self.get_style_context().add_class("settings-button")
        self.options = {}
        self.selected = None
        self.caption = Gtk.Label(xalign=0, hexpand=True, ellipsize=Pango.EllipsizeMode.END)
        face = Gtk.Box(spacing=10)
        face.pack_start(self.caption, True, True, 0)
        face.pack_end(Gtk.Image.new_from_icon_name("pan-down-symbolic", Gtk.IconSize.MENU), False, False, 0)
        if self.get_child() is not None:
            self.remove(self.get_child())
        self.add(face)

        self.menu = Gtk.Popover.new(self)
        self.menu.get_style_context().add_class("theme-picker-menu")
        self.set_popover(self.menu)
        content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=7, border_width=8, width_request=270)
        self.menu.add(content)
        self.list = Gtk.ListBox(activate_on_single_click=True, selection_mode=Gtk.SelectionMode.NONE)
        self.list.connect("row-activated", self.choose)
        if search_placeholder:
            search = Gtk.SearchEntry(placeholder_text=search_placeholder)
            search.get_style_context().add_class("theme-picker-search")
            search.connect("search-changed", lambda *_: self.list.invalidate_filter())
            self.list.set_filter_func(lambda row: search.get_text().casefold().strip() in row.title.casefold())
            self.menu.connect("show", lambda *_: search.grab_focus())
            content.pack_start(search, False, False, 0)
        scroll = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER, max_content_height=332,
                                    propagate_natural_height=True)
        scroll.add(self.list)
        content.pack_start(scroll, True, True, 0)
        content.show_all()

    def append(self, key, title, colors=()):
        row = option_row(key, title, colors)
        self.options[key] = row
        self.list.add(row)
        row.show_all()

    def choose(self, _list, row):
        self.set_active_id(row.key)
        self.menu.popdown()

    def set_active_id(self, key):
        row = self.options.get(key)
        if row is None or key == self.selected:
            return
        if self.selected in self.options:
            self.options[self.selected].get_style_context().remove_class("chosen")
        self.selected = key
        self.caption.set_text(row.title)
        row.get_style_context().add_class("chosen")
        self.emit("changed")

    def get_active_id(self):
        return self.selected

    def clear(self):
        for row in self.list.get_children():
            row.destroy()
        self.options.clear()
        self.selected = None
        self.caption.set_text("")


class ThemeList(Gtk.Box):
    __gsignals__ = {"changed": (GObject.SignalFlags.RUN_LAST, None, ())}

    def __init__(self, placeholder):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=8, width_request=270)
        self.options = {}
        self.selected = None
        search = Gtk.SearchEntry(placeholder_text=placeholder)
        search.get_style_context().add_class("settings-search")
        self.pack_start(search, False, False, 0)
        self.list = Gtk.ListBox(selection_mode=Gtk.SelectionMode.SINGLE)
        self.list.set_filter_func(lambda row: search.get_text().casefold().strip() in row.title.casefold())
        self.list.connect("row-selected", self.choose)
        search.connect("search-changed", lambda *_: self.list.invalidate_filter())
        scroll = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER, min_content_height=220)
        scroll.get_style_context().add_class("appearance-gallery")
        self.list.get_style_context().add_class("appearance-theme-list")
        scroll.add(self.list)
        self.pack_start(scroll, True, True, 0)
        self.adjustment = scroll.get_vadjustment()
        self.connect("map", lambda *_: GLib.idle_add(self.reveal_selection))

    def append(self, key, title, colors=()):
        row = self.options[key] = option_row(key, title, colors)
        self.list.add(row)
        row.show_all()

    def choose(self, _list, row):
        if row is not None and row.key != self.selected:
            self.selected = row.key
            self.emit("changed")

    def get_active_id(self):
        return self.selected

    def set_active_id(self, key):
        self.list.select_row(self.options[key])

    def reveal_selection(self):
        row = self.options.get(self.selected)
        if row and row.get_child_visible():
            y = row.get_allocation().y
            page = self.adjustment.get_page_size()
            if y < self.adjustment.get_value() or y + row.get_allocated_height() > self.adjustment.get_value() + page:
                self.adjustment.set_value(max(0, y - page / 3))
        return GLib.SOURCE_REMOVE


class Appearance(Gtk.Box):
    def __init__(self, app, write_config):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=14, border_width=22)
        self.app = app
        self.write_config = write_config
        self.loaded = False
        self.working = False
        self.filter_update = None

        heading = Gtk.Box(spacing=12)
        title = Gtk.Label(label="Appearance", xalign=0, hexpand=True)
        title.get_style_context().add_class("page-title")
        heading.pack_start(title, True, True, 0)
        pages = Gtk.Stack()
        switcher = Gtk.StackSwitcher(stack=pages)
        switcher.get_style_context().add_class("appearance-tabs")
        heading.pack_end(switcher, False, False, 0)
        self.pack_start(heading, False, False, 0)
        pages.add_titled(self.desktop_page(), "desktop", "Desktop")
        pages.add_titled(self.rofi_page(), "rofi", "Rofi launcher")
        pages.add_titled(self.gtk_page(), "gtk", "GTK Apps")
        self.pack_start(pages, True, True, 0)
        self.connect("map", self.load)

    def label(self, text=""):
        label = Gtk.Label(label=text, xalign=0, ellipsize=Pango.EllipsizeMode.END)
        label.get_style_context().add_class("settings-muted")
        return label

    def button(self, label, callback, primary=False):
        button = Gtk.Button(label=label)
        button.get_style_context().add_class("settings-button")
        if primary:
            button.get_style_context().add_class("suggested-action")
        button.connect("clicked", callback)
        return button

    def desktop_page(self):
        page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        controls = Gtk.Box(spacing=10)
        controls.pack_start(Gtk.Label(label="Desktop palette"), False, False, 0)
        self.palettes = ThemePicker()
        self.palettes.connect("changed", self.palette_selected)
        controls.pack_start(self.palettes, False, False, 0)
        self.match = Gtk.CheckButton(label="Matching wallpapers only")
        self.match.connect("toggled", self.filter_wallpapers)
        controls.pack_end(self.match, False, False, 0)
        page.pack_start(controls, False, False, 0)
        self.wallpaper_search = Gtk.SearchEntry(placeholder_text="Search wallpapers")
        self.wallpaper_search.get_style_context().add_class("settings-search")
        self.wallpaper_search.connect("search-changed", self.filter_wallpapers)
        search_row = Gtk.Box(spacing=10)
        search_row.pack_start(self.wallpaper_search, True, True, 0)
        self.wallpaper_count = self.label()
        search_row.pack_end(self.wallpaper_count, False, False, 0)
        self.download = self.button("Download ML4W Wallpapers", self.download_wallpapers)
        self.download.set_no_show_all(True)
        search_row.pack_end(self.download, False, False, 0)
        page.pack_start(search_row, False, False, 0)

        self.gallery = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.SINGLE, column_spacing=10, row_spacing=10,
                                   min_children_per_line=1, max_children_per_line=4, homogeneous=True,
                                   margin=10, valign=Gtk.Align.START)
        self.gallery.set_filter_func(self.wallpaper_matches)
        self.gallery.connect("selected-children-changed", self.wallpaper_selected)
        scroll = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER)
        scroll.get_style_context().add_class("appearance-gallery")
        scroll.add(self.gallery)
        gallery_frame = Gtk.Overlay()
        gallery_frame.add(scroll)
        self.empty_wallpapers = self.label("No matching wallpapers. Download the ML4W collection to add more.")
        self.empty_wallpapers.set_halign(Gtk.Align.CENTER)
        self.empty_wallpapers.set_valign(Gtk.Align.CENTER)
        self.empty_wallpapers.set_no_show_all(True)
        gallery_frame.add_overlay(self.empty_wallpapers)
        gallery_frame.set_overlay_pass_through(self.empty_wallpapers, True)
        page.pack_start(gallery_frame, True, True, 0)

        self.desktop_status = self.label()
        footer = Gtk.Box(spacing=10)
        self.apply_desktop = self.button("Apply Changes", self.apply_desktop_changes, primary=True)
        self.apply_only = Gtk.MenuButton(label="Apply Only", no_show_all=True)
        self.apply_only.get_style_context().add_class("settings-button")
        popover = Gtk.Popover.new(self.apply_only)
        popover.get_style_context().add_class("theme-picker-menu")
        actions = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, border_width=8, spacing=6)
        for label, selection in (("Wallpaper", {"wallpaper": True}), ("Palette", {"palette": True})):
            def choose(_button, selection=selection):
                popover.popdown()
                self.save_desktop(**selection)

            actions.add(self.button(label, choose))
        popover.add(actions)
        actions.show_all()
        self.apply_only.set_popover(popover)
        footer.pack_start(self.desktop_status, True, True, 0)
        footer.pack_end(self.apply_desktop, False, False, 0)
        footer.pack_end(self.apply_only, False, False, 0)
        page.pack_start(footer, False, False, 0)
        return page

    def rofi_page(self):
        self.rofi = ThemeList("Search launcher themes")
        self.rofi.connect("changed", self.rofi_changed)
        page, panel, footer = self.theme_page(self.rofi)
        self.rofi_title = self.theme_title("Launcher theme")
        panel.pack_start(self.rofi_title, False, False, 0)
        self.rofi_status = self.label()
        panel.pack_start(self.rofi_status, False, False, 0)
        explanation = self.label("Preview opens the launcher so you can see this theme in use.")
        explanation.set_ellipsize(Pango.EllipsizeMode.NONE)
        explanation.set_line_wrap(True)
        panel.pack_start(explanation, False, False, 6)
        self.preview = self.button("Preview in Rofi", self.preview_rofi)
        self.apply_rofi = self.button("Apply Rofi Theme", self.save_rofi, primary=True)
        footer.pack_end(self.apply_rofi, False, False, 0)
        footer.pack_end(self.preview, False, False, 0)
        return page

    def gtk_page(self):
        self.gtk_theme = ThemeList("Search GTK themes")
        self.gtk_theme.connect("changed", self.gtk_theme_changed)
        page, panel, footer = self.theme_page(self.gtk_theme)
        self.gtk_title = self.theme_title("GTK theme")
        panel.pack_start(self.gtk_title, False, False, 0)
        self.gtk_status = self.label()
        panel.pack_start(self.gtk_status, False, False, 0)
        self.gtk_sample = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.gtk_sample.get_style_context().add_class("gtk-theme-sample")
        controls = Gtk.Label(label="Window controls", xalign=0)
        controls.get_style_context().add_class("gtk-sample-controls")
        body = Gtk.Box(spacing=8)
        body.get_style_context().add_class("gtk-sample-background")
        window = Gtk.Label(label="Window background", xalign=0, hexpand=True)
        window.get_style_context().add_class("gtk-sample-background")
        accent = Gtk.Label(label="Selection")
        accent.get_style_context().add_class("gtk-sample-accent")
        body.pack_start(window, True, True, 0)
        body.pack_end(accent, False, False, 0)
        self.gtk_sample.add(controls)
        self.gtk_sample.add(body)
        self.gtk_sample_style = Gtk.CssProvider()
        for widget in (controls, body, window, accent):
            widget.get_style_context().add_provider(self.gtk_sample_style, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 1)
        panel.pack_start(self.gtk_sample, False, False, 6)
        self.apply_gtk = self.button("Apply GTK Theme", self.save_gtk_theme, primary=True)
        footer.pack_end(self.apply_gtk, False, False, 0)
        return page

    @staticmethod
    def theme_title(text):
        label = Gtk.Label(label=text, xalign=0)
        label.get_style_context().add_class("card-title")
        return label

    @staticmethod
    def theme_page(choices):
        page = Gtk.Box(spacing=14)
        page.pack_start(choices, True, True, 0)
        frame = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        frame.get_style_context().add_class("appearance-gallery")
        details = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=9, border_width=16, width_request=310)
        frame.add(details)
        footer = Gtk.Box(spacing=8)
        details.pack_end(footer, False, False, 0)
        page.pack_end(frame, False, False, 0)
        frame.set_valign(Gtk.Align.START)
        return page, details, footer

    def load(self, *_):
        if self.loaded:
            return
        self.desktop_saved = saved_desktop()
        self.wallpaper = self.desktop_saved[1]
        for path in sorted(PALETTES.iterdir()):
            if path.is_file():
                colors = palette_colors(path.name)
                shades = (colors.get("accent", colors.get("blue")), colors.get("green"), colors.get("red"))
                title = {"onedark": "One Dark", "tokyonight": "Tokyo Night"}.get(path.name, path.name.capitalize())
                self.palettes.append(path.name, title, tuple(color for color in shades if color))
        self.populate_wallpapers()
        self.themes = rofi_themes()
        self.rofi.append("", "Rofi default")
        for name in self.themes:
            self.rofi.append(name, "LinUtil" if name == "linutil" else name)
        configured_theme = active_rofi_theme(read_config(rofi_config()))
        if configured_theme:
            configured_path = Path(configured_theme).expanduser()
            if configured_path.is_file():
                current = next((name for name, path in self.themes.items()
                                if path.resolve() == configured_path.resolve()), "")
                if not current:
                    current = configured_theme
                    self.themes[current] = configured_path
                    self.rofi.append(current, configured_path.stem)
            else:
                current = configured_theme.removesuffix(".rasi")
                current = current if current in self.themes else ""
        else:
            current = ""
        self.rofi_saved = current
        self.load_gtk_themes()
        self.loaded = True
        self.palettes.set_active_id(self.desktop_saved[0])
        self.rofi.set_active_id(self.rofi_saved)

    def load_gtk_themes(self):
        self.gtk_paths = [config_home() / version / "settings.ini" for version in ("gtk-3.0", "gtk-4.0")]
        self.gtk_saved = gtk_theme_name(read_config(self.gtk_paths[0])) or "Adwaita"
        self.gtk_assets = {path.name: path for path in sorted(GTK_THEME_ASSETS.glob("Dwm-*"))
                           if (path / "gtk-3.0/gtk.css").is_file()}
        self.gtk_palettes = {}
        installed = {"Adwaita", self.gtk_saved}
        for root in (data_home() / "themes", Path.home() / ".themes", Path("/usr/share/themes")):
            installed.update(path.parent.parent.name for path in root.glob("*/gtk-3.0/gtk.css"))
        for name in sorted(installed - self.gtk_assets.keys()):
            self.gtk_theme.append(name, name)
        for name, theme in self.gtk_assets.items():
            contents = (theme / "gtk-3.0/gtk.css").read_text()
            palette = dict(re.findall(r"^@define-color dwm_(\w+) (#[0-9a-fA-F]{6});$", contents, re.M))
            self.gtk_palettes[name] = palette
            colors = tuple(palette[key] for key in ("bg", "surface", "accent") if key in palette)
            self.gtk_theme.append(name, name, colors)
        self.gtk_theme.set_active_id(self.gtk_saved)

    def populate_wallpapers(self):
        for item in self.gallery.get_children():
            item.destroy()
        thumbnails = []
        collection = list(wallpaper_catalog())
        self.download.set_visible(any(not path.is_file() for _, path, _ in collection))
        entries = [("", DEFAULT_WALLPAPER, "Original ChadWM"), *shikai_wallpapers(), *collection]
        known = {path for _, path, _ in entries}
        if self.wallpaper not in known:
            entries.append(("", self.wallpaper, self.wallpaper.stem))
        for group, path, title in entries:
            if not path.is_file() or not path.stat().st_size:
                continue
            card = Gtk.FlowBoxChild()
            card.path = path
            card.group = group
            card.title = title
            card.set_tooltip_text(title)
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
            picture = Gtk.Image.new_from_icon_name("image-x-generic-symbolic", Gtk.IconSize.DIALOG)
            picture.set_size_request(204, 104)
            box.add(picture)
            name = Gtk.Label(label=title, ellipsize=Pango.EllipsizeMode.END, max_width_chars=20)
            box.add(name)
            card.add(box)
            self.gallery.add(card)
            card.show_all()
            thumbnails.append((card, picture, path, group))
            if path == self.wallpaper:
                self.gallery.select_child(card)
        Thread(target=self.load_thumbnails, args=(thumbnails,), daemon=True).start()

    def load_thumbnails(self, thumbnails):
        references = []
        for card, picture, path, group in thumbnails:
            try:
                pixbuf = GdkPixbuf.Pixbuf.new_from_file_at_scale(str(path), 204, 104, True)
            except GLib.Error:
                continue
            if group and group != "unmatched":
                references.append((group, color_profile(pixbuf)))
            if group == "unmatched" and references:
                group = matching_palette(color_profile(pixbuf), references)
            GLib.idle_add(self.show_thumbnail, card, picture, pixbuf, group)

    def show_thumbnail(self, card, picture, pixbuf, group):
        if picture.get_parent() is not None:
            picture.set_from_pixbuf(pixbuf)
            if card.group != group:
                card.group = group
                if self.match.get_active() and self.filter_update is None:
                    self.filter_update = GLib.timeout_add(70, self.refresh_matches)
        return GLib.SOURCE_REMOVE

    def refresh_matches(self):
        self.filter_update = None
        self.filter_wallpapers()
        return GLib.SOURCE_REMOVE

    def wallpaper_matches(self, card):
        search = self.wallpaper_search.get_text().casefold().split()
        matches_text = all(word in card.title.casefold() for word in search)
        matches_palette = not self.match.get_active() or card.group == self.palettes.get_active_id()
        return matches_text and matches_palette

    def filter_wallpapers(self, *_):
        self.gallery.invalidate_filter()
        count = sum(self.wallpaper_matches(card) for card in self.gallery.get_children())
        self.wallpaper_count.set_text(f"{count} wallpaper" if count == 1 else f"{count} wallpapers")
        text = ("No wallpapers match your search." if self.wallpaper_search.get_text().strip() else
                "No matching wallpapers. Download the ML4W collection to add more.")
        self.empty_wallpapers.set_text(text)
        self.empty_wallpapers.set_visible(count == 0)

    def wallpaper_selected(self, *_):
        selected = self.gallery.get_selected_children()
        if selected and selected[0].get_child_visible():
            self.wallpaper = selected[0].path
            self.desktop_changed()

    def palette_selected(self, *_):
        if self.loaded and self.palettes.get_active_id() != self.desktop_saved[0]:
            self.match.set_active(True)
        self.desktop_changed()

    def desktop_changed(self, *_):
        if not self.loaded:
            return
        palette = self.palettes.get_active_id()
        if palette is None:
            return
        self.filter_wallpapers()
        palette_changed = palette != self.desktop_saved[0]
        wallpaper_changed = self.wallpaper != self.desktop_saved[1]
        if palette_changed and wallpaper_changed:
            label = "Apply Both"
        elif palette_changed:
            label = "Apply Palette"
        elif wallpaper_changed:
            label = "Apply Wallpaper"
        else:
            label = "Apply Changes"
        self.apply_desktop.set_label(label)
        self.apply_desktop.set_sensitive((palette_changed or wallpaper_changed) and not self.working)
        self.apply_only.set_visible(palette_changed and wallpaper_changed)
        self.apply_only.set_sensitive(not self.working)
        title = next((card.title for card in self.gallery.get_children()
                      if card.path == self.wallpaper), self.wallpaper.stem)
        self.desktop_status.set_text(f"Wallpaper  ·  {title}")

    def desktop_task(self, arguments, status, finish, refresh_on_error=False):
        self.working = True
        self.palettes.set_sensitive(False)
        self.gallery.set_sensitive(False)
        self.download.set_sensitive(False)
        self.apply_desktop.set_sensitive(False)
        self.apply_only.set_sensitive(False)
        self.desktop_status.set_text(status)

        def work():
            try:
                subprocess.run([str(PROJECT / "scripts/appearance/theme-menu.sh"), *arguments],
                               capture_output=True, text=True, check=True)
            except subprocess.CalledProcessError as error:
                message = error.stderr.strip() or error.stdout.strip() or "Theme update failed."
            except OSError as error:
                message = str(error)
            else:
                message = ""
            GLib.idle_add(complete, message)

        def complete(error):
            self.working = False
            self.palettes.set_sensitive(True)
            self.gallery.set_sensitive(True)
            self.download.set_sensitive(True)
            if not error or refresh_on_error:
                finish()
            self.desktop_changed()
            if error:
                self.desktop_status.set_text(error.splitlines()[0])
            return GLib.SOURCE_REMOVE

        Thread(target=work, daemon=True).start()

    def download_wallpapers(self, _button):
        self.desktop_task(["--download"], "Downloading ML4W wallpapers…", self.populate_wallpapers,
                          refresh_on_error=True)

    def apply_desktop_changes(self, _button):
        self.save_desktop(palette=self.palettes.get_active_id() != self.desktop_saved[0],
                          wallpaper=self.wallpaper != self.desktop_saved[1])

    def save_desktop(self, *, palette=False, wallpaper=False):
        selection = (
            self.palettes.get_active_id() if palette else self.desktop_saved[0],
            self.wallpaper if wallpaper else self.desktop_saved[1],
        )

        def applied():
            self.desktop_saved = selection
            self.app.refresh_style()

        self.desktop_task(["--apply", selection[0], str(selection[1])], "Applying desktop theme…", applied)

    def rofi_changed(self, *_):
        selected = self.rofi.get_active_id()
        self.apply_rofi.set_sensitive(selected is not None and selected != self.rofi_saved)
        self.rofi_title.set_text(self.rofi.options[selected].title)
        self.rofi_status.set_text("In use" if selected == self.rofi_saved else "Selected launcher theme")

    def preview_rofi(self, _button):
        theme = self.themes.get(self.rofi.get_active_id())
        options = ["-theme", str(theme)] if theme else ["-no-config"]
        try:
            subprocess.Popen(["rofi", *options, "-show", "drun"])
        except OSError as error:
            self.rofi_status.set_text(str(error))

    def save_rofi(self, _button):
        selected = self.rofi.get_active_id()
        path = rofi_config().resolve()
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            self.write_config(path, with_rofi_theme(read_config(path), self.themes.get(selected)))
        except OSError as error:
            self.rofi_status.set_text(str(error))
            return
        self.rofi_saved = selected
        self.rofi_changed()

    def gtk_theme_changed(self, *_):
        theme = self.gtk_theme.get_active_id()
        self.apply_gtk.set_sensitive(theme is not None and theme != self.gtk_saved)
        option = self.gtk_theme.options[theme]
        self.gtk_title.set_text(option.title)
        self.gtk_status.set_text("In use" if theme == self.gtk_saved else f"Current theme  ·  {self.gtk_saved}")
        palette = self.gtk_palettes.get(theme)
        self.gtk_sample.set_visible(bool(palette))
        if palette:
            rules = [f".gtk-sample-{selector} {{ background-color: {palette[background]}; color: {palette[text]}; }}"
                     for selector, background, text in (("background", "bg", "fg"),
                                                         ("controls", "surface", "surface_fg"),
                                                         ("accent", "accent", "selected"))]
            self.gtk_sample_style.load_from_data("\n".join(rules).encode())

    def save_gtk_theme(self, _button):
        selected = self.gtk_theme.get_active_id()
        updates = []
        try:
            if selected in self.gtk_assets:
                install_gtk_theme(self.gtk_assets[selected])
            for entry in self.gtk_paths:
                path = entry.resolve()
                path.parent.mkdir(parents=True, exist_ok=True)
                previous = read_config(path) if path.exists() else None
                self.write_config(path, with_gtk_theme(previous or "", selected))
                updates.append((path, previous))
        except OSError as error:
            for path, previous in reversed(updates):
                if previous is None:
                    path.unlink(missing_ok=True)
                else:
                    self.write_config(path, previous)
            self.gtk_status.set_text(str(error))
            return
        self.gtk_saved = selected
        self.gtk_theme_changed()
        self.gtk_status.set_text(f"{selected} applied. Reopen GTK apps to see the change.")
