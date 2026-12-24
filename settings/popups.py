"""Modal cards shared by KestrelDesk Settings pages."""

import math
import time

from gi.repository import Atk, Gdk, GdkPixbuf, GLib, Gtk, Pango

CANCEL = Gtk.ResponseType.CANCEL
ACCEPT = Gtk.ResponseType.ACCEPT


class SettingsPopups(Gtk.Overlay):
    def __init__(self, content):
        super().__init__()
        self.content = content
        self.add(content)
        self.active = False
        self.timer = 0

        self.layer = Gtk.Overlay(no_show_all=True)
        shade = Gtk.Box()
        shade.get_style_context().add_class("settings-popup-shade")
        self.layer.add(shade)
        self.preview = Gtk.Image(opacity=0.42)
        self.layer.add_overlay(self.preview)
        self.add_overlay(self.layer)
        shade.show()
        self.preview.show()
        self.connect("destroy", lambda _: self.respond(CANCEL))

    def blur_background(self):
        window = self.get_toplevel()
        offset = self.translate_coordinates(window, 0, 0)
        if offset is None or not window.is_active():
            return
        width, height = self.get_allocated_width(), self.get_allocated_height()
        snapshot = Gdk.pixbuf_get_from_window(window.get_window(), *offset, width, height)
        if snapshot is not None:
            interpolation = GdkPixbuf.InterpType.BILINEAR
            small = snapshot.scale_simple(max(1, width // 10), max(1, height // 10), interpolation)
            self.preview.set_from_pixbuf(small.scale_simple(width, height, interpolation))

    def present_card(self, heading, detail, actions, respond, *, content=None, focus=None,
                     deadline=None, on_key=None):
        if self.active or (deadline is not None and deadline <= time.monotonic()):
            respond(CANCEL)
            return {}

        self.blur_background()
        self.active = True
        self.response = respond
        self.deadline = deadline
        self.on_key = on_key
        self.previous_focus = self.get_toplevel().get_focus()

        self.panel = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14,
                             halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER)
        self.panel.get_style_context().add_class("settings-popup-card")
        accessible = self.panel.get_accessible()
        accessible.set_role(Atk.Role.DIALOG)
        accessible.set_name(heading)
        title = Gtk.Label(label=heading, xalign=0, wrap=True, max_width_chars=42)
        title.get_style_context().add_class("card-title")
        self.panel.add(title)

        self.detail = Gtk.Label(label=detail, xalign=0, wrap=True, max_width_chars=48,
                                wrap_mode=Pango.WrapMode.WORD_CHAR)
        self.detail.get_style_context().add_class("settings-muted")
        if detail or deadline is not None:
            self.panel.add(self.detail)
        if content is not None:
            self.panel.add(content)

        buttons = {}
        footer = Gtk.Box(spacing=8, halign=Gtk.Align.END)
        for response, text, style in actions:
            widget = buttons[response] = Gtk.Button(label=text)
            widget.get_style_context().add_class("settings-button")
            if style:
                widget.get_style_context().add_class(style)
            widget.connect("clicked", lambda _, choice=response: self.respond(choice))
            footer.add(widget)
        self.panel.add(footer)
        self.layer.add_overlay(self.panel)

        self.content.set_sensitive(False)
        self.panel.show_all()
        self.layer.show()
        focus = focus or buttons.get(CANCEL, next(iter(buttons.values())))
        focus.grab_focus()
        if deadline is not None and self.tick():
            self.timer = GLib.timeout_add(100, self.tick)
        return buttons

    def run_card(self, heading, detail, actions, *, ready=None, **options):
        loop = GLib.MainLoop()
        result = None

        def done(response):
            nonlocal result
            result = response
            loop.quit()

        buttons = self.present_card(heading, detail, actions, done, **options)
        if result is None and ready:
            ready(buttons)
        if result is None:
            loop.run()
        return result

    def message(self, heading, detail, action=None, cancel="Close", destructive=False):
        actions = [(CANCEL, cancel, None)]
        if action:
            style = "destructive-action" if destructive else "suggested-action"
            actions.append((ACCEPT, action, style))
        return self.run_card(heading, detail, actions)

    def confirm_display(self, deadline, response):
        self.present_card(
            "Keep these display settings?", "",
            [(CANCEL, "Revert", None), (ACCEPT, "Keep Changes", "suggested-action")],
            lambda result: response(result == ACCEPT), deadline=deadline,
        )

    def tick(self):
        remaining = math.ceil(self.deadline - time.monotonic())
        if remaining <= 0:
            self.timer = 0
            self.respond(CANCEL)
            return GLib.SOURCE_REMOVE
        self.detail.set_text(f"Reverting in {remaining} second{'s' if remaining != 1 else ''}.")
        return GLib.SOURCE_CONTINUE

    def handle_key(self, event):
        if self.on_key and self.on_key(event):
            return True
        if event.keyval == Gdk.KEY_Escape:
            self.respond(CANCEL)
            return True
        return False

    def respond(self, choice):
        if not self.active:
            return
        self.active = False
        if self.timer:
            GLib.source_remove(self.timer)
            self.timer = 0
        if self.deadline is not None and time.monotonic() >= self.deadline:
            choice = CANCEL
        self.layer.hide()
        self.panel.destroy()
        self.preview.clear()
        self.content.set_sensitive(True)
        if self.previous_focus and self.previous_focus.get_mapped() and self.previous_focus.is_sensitive():
            self.previous_focus.grab_focus()
        response, self.response = self.response, None
        self.previous_focus = self.on_key = None
        response(choice)
