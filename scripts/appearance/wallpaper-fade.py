"""Fade the next wallpaper in behind application windows, then set the X11 root."""

import subprocess
import sys
import time

try:
    import gi

    gi.require_version("Gdk", "3.0")
    gi.require_version("Gtk", "3.0")
    from gi.repository import Gdk, GdkPixbuf, GLib, Gtk
except (ImportError, ValueError):
    raise SystemExit(1)


def wallpaper_window(image, geometry):
    width, height = geometry.width, geometry.height
    scale = max(width / image.get_width(), height / image.get_height())
    scaled_width = max(width, round(image.get_width() * scale))
    scaled_height = max(height, round(image.get_height() * scale))
    scaled = image.scale_simple(scaled_width, scaled_height, GdkPixbuf.InterpType.BILINEAR)
    cropped = scaled.new_subpixbuf((scaled_width - width) // 2, (scaled_height - height) // 2, width, height)

    window = Gtk.Window(type=Gtk.WindowType.POPUP, title="KestrelDesk wallpaper transition")
    window.set_accept_focus(False)
    window.set_focus_on_map(False)
    window.set_type_hint(Gdk.WindowTypeHint.DESKTOP)
    window.add(Gtk.Image.new_from_pixbuf(cropped))
    window.move(geometry.x, geometry.y)
    Gtk.Widget.set_opacity(window, 0.0)
    window.realize()
    native = window.get_window()
    native.set_pass_through(True)
    window.show_all()
    native.lower()
    return window


def fade_wallpaper(path):
    initialized, _ = Gtk.init_check()
    if not initialized or not Gdk.Screen.get_default().is_composited():
        return 1

    display = Gdk.Display.get_default()
    image = GdkPixbuf.Pixbuf.new_from_file(path)
    windows = [
        wallpaper_window(image, display.get_monitor(index).get_geometry())
        for index in range(display.get_n_monitors())
    ]
    loop = GLib.MainLoop()
    started = time.monotonic()

    def frame():
        progress = min(1.0, (time.monotonic() - started) / 0.28)
        opacity = progress * progress * (3 - 2 * progress)
        for window in windows:
            Gtk.Widget.set_opacity(window, opacity)
        if progress < 1:
            return GLib.SOURCE_CONTINUE
        loop.quit()
        return GLib.SOURCE_REMOVE

    try:
        GLib.timeout_add(16, frame)
        loop.run()
        return subprocess.run(["feh", "--no-fehbg", "--bg-fill", "--", path], check=False).returncode
    finally:
        for window in windows:
            window.destroy()
        display.sync()


if __name__ == "__main__":
    try:
        raise SystemExit(fade_wallpaper(sys.argv[1]))
    except GLib.Error:
        raise SystemExit(1)
