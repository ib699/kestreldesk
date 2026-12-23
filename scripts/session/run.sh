#!/bin/sh

project_dir=$(CDPATH= cd -- "$(dirname -- "$(readlink -f -- "$0")")/../.." && pwd) || exit 1

if ! command -v chadwm >/dev/null; then
    printf 'ChadWM is missing from PATH. Build and install it from %s/chadwm.\n' "$project_dir" >&2
    exit 1
fi

# Keep the root window dark while XRandR configures the displays.
xsetroot -solid '#25282d'
"$project_dir/scripts/hardware/displays.sh"
"$project_dir/scripts/appearance/theme-menu.sh" --restore

# D-Bus-activated GTK apps need the display from this X11 session.
if command -v dbus-update-activation-environment >/dev/null; then
    dbus-update-activation-environment --systemd DISPLAY XAUTHORITY
fi

[ ! -r "$HOME/.Xresources" ] || xrdb merge "$HOME/.Xresources"
if command -v xbacklight >/dev/null; then
    xbacklight -set 10 &
fi
xset r rate 200 50 &

# Increase movement speed on libinput mice and touchpads.
if command -v xinput >/dev/null; then
    pointer_ids=$(LC_ALL=C xinput list --short | sed -n 's/.*id=\([0-9][0-9]*\).*slave[[:space:]]*pointer.*/\1/p')
    for pointer_id in $pointer_ids; do
        case "$(xinput list-props "$pointer_id")" in
            *'libinput Accel Speed ('*) xinput set-prop "$pointer_id" 'libinput Accel Speed' 0.4 ;;
        esac
    done
fi

if command -v xcompmgr >/dev/null; then
    xcompmgr -c -C -t -5 -l -5 -r 8 -o 0.50 &
fi

eww daemon </dev/null >/dev/null 2>&1 &

"$project_dir/scripts/session/bar.sh" &
while chadwm; do
    :
done
