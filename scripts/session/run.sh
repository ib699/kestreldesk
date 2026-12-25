#!/bin/sh

project_dir=$(CDPATH= cd -- "$(dirname -- "$(readlink -f -- "$0")")/../.." && pwd) || exit 1
export KESTRELDESK_DIR="$project_dir"
export PATH="$HOME/.local/bin:$PATH"

if ! command -v kestreldesk >/dev/null; then
    printf 'KestrelDesk is missing from PATH. Build and install it from %s/KestrelDesk.\n' "$project_dir" >&2
    exit 1
fi

# Keep the root window dark while XRandR configures the displays.
xsetroot -solid '#25282d'
"$project_dir/scripts/hardware/displays.sh"
"$project_dir/scripts/appearance/theme-menu.sh" --restore

# D-Bus-activated GTK apps need the display from this X11 session.
if command -v dbus-update-activation-environment >/dev/null; then
    dbus-update-activation-environment --systemd DISPLAY XAUTHORITY KESTRELDESK_DIR
fi

[ ! -r "$HOME/.Xresources" ] || xrdb merge "$HOME/.Xresources"
if command -v xbacklight >/dev/null; then
    xbacklight -set 10 &
fi
xset r rate 200 50 &

if [ -r "${XDG_STATE_HOME:-$HOME/.local/state}/KestrelDesk/display-idle" ]; then
    python3 "$project_dir/scripts/hardware/power_settings.py" --restore
fi

if command -v xinput >/dev/null; then
    python3 "$project_dir/scripts/hardware/pointer_settings.py"
fi

if command -v xcompmgr >/dev/null; then
    xcompmgr -c -C -t -5 -l -5 -r 8 -o 0.50 &
fi

eww daemon </dev/null >/dev/null 2>&1 &

if [ -f "${XDG_STATE_HOME:-$HOME/.local/state}/KestrelDesk/usb-automount" ] &&
   command -v udiskie >/dev/null; then
    udiskie --automount --no-tray --no-notify &
    automounter=$!
    trap 'kill "$automounter" 2>/dev/null || :' 0
fi

"$project_dir/scripts/session/bar.sh" &
while kestreldesk; do
    :
done
