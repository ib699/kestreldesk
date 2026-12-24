"""Shared Eww controls for inline Quick Settings sections."""

import subprocess
import time


def update_panel(**values):
    try:
        subprocess.run(
            ["eww", "update", *(f"{name}={value}" for name, value in values.items())],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False,
        )
    except FileNotFoundError:
        return


def panel_var(name):
    try:
        return subprocess.run(
            ["eww", "get", name], capture_output=True, text=True, check=False,
        ).stdout.strip()
    except FileNotFoundError:
        return ""


def panel_geometry(resize_window=0, resize_height=0):
    """GTK grows an override-redirect window for a revealer but keeps its larger size."""
    import ctypes as c

    x11 = c.CDLL("libX11.so.6")
    x11.XOpenDisplay.restype = c.c_void_p
    display = c.c_void_p(x11.XOpenDisplay(None))
    if not display:
        return None

    # The panel may be closed between querying the root and reading its name.
    error_handler = c.CFUNCTYPE(c.c_int, c.c_void_p, c.c_void_p)(lambda *_: 0)
    x11.XSetErrorHandler(error_handler)
    x11.XDefaultRootWindow.restype = c.c_ulong
    root = c.c_ulong(x11.XDefaultRootWindow(display))
    returned_root, parent = c.c_ulong(), c.c_ulong()
    children, count = c.POINTER(c.c_ulong)(), c.c_uint()
    try:
        if not x11.XQueryTree(display, root, c.byref(returned_root), c.byref(parent),
                              c.byref(children), c.byref(count)):
            return None
        for wid in reversed(children[:count.value]):
            window, title = c.c_ulong(wid), c.c_char_p()
            if not x11.XFetchName(display, window, c.byref(title)):
                continue
            matches = title.value == b"Eww - quick-settings"
            x11.XFree(title)
            if not matches:
                continue
            left, top = c.c_int(), c.c_int()
            width, height, border, depth = (c.c_uint() for _ in range(4))
            if not x11.XGetGeometry(display, window, c.byref(returned_root),
                                    c.byref(left), c.byref(top), c.byref(width),
                                    c.byref(height), c.byref(border), c.byref(depth)):
                continue
            if wid == resize_window and 0 < resize_height < height.value:
                x11.XResizeWindow(display, window, width, c.c_uint(resize_height))
                x11.XSync(display, 0)
            return wid, height.value
    finally:
        if children:
            x11.XFree(children)
        x11.XCloseDisplay(display)
        x11.XSetErrorHandler(None)
    return None


def toggle_section(section):
    original = panel_geometry()
    expanded = panel_var("qs_section_expanded") == "true"
    if expanded:
        closing = panel_var("qs_section") == section
        update_panel(qs_section_expanded="false", qs_disconnect_target="")
        # Let the slide finish before requesting the collapsed height.
        time.sleep(0.18)
        if panel_var("qs_section_expanded") != "false":
            return False
        window, height = panel_var("qs_section_window"), panel_var("qs_section_height")
        if window.isdecimal() and height.isdecimal():
            panel_geometry(int(window), int(height))
        current = panel_geometry()
        if closing or not current or not original or current[0] != original[0]:
            return False
        original = current

    values = {"qs_section": section, "qs_section_expanded": "true", "qs_disconnect_target": ""}
    if section == "power":
        values["qs_confirm"] = ""
    else:
        values[f"qs_{section}_notice"] = ""
    if original and str(original[0]) != panel_var("qs_section_window"):
        values.update(qs_section_window=original[0], qs_section_height=original[1])
    update_panel(**values)
    return True


if __name__ == "__main__":
    toggle_section("power")
