#!/bin/dash

project_dir=$(CDPATH= cd -- "$(dirname -- "$(readlink -f -- "$0")")/../.." && pwd) || exit 1
theme_state="${XDG_STATE_HOME:-$HOME/.local/state}/KestrelDesk/theme"
active_theme=
active_palette=

publish_palette() {
  printf 'kestreldesk.barPalette: %s\n' "$1" | xrdb -nocpp -merge
}

occupied_background() {
  # Tint the bar background with 24% of the current accent in each channel.
  base=$((0x${1#\#}))
  tint=$((0x${2#\#}))
  for shift in 16 8 0; do
    printf '%02x' "$(( (((base >> shift) & 255) * 76 + ((tint >> shift) & 255) * 24 + 50) / 100 ))"
  done
}

fade_palette() {
  if [ -z "$active_palette" ] || [ "$active_palette" = "$1" ]; then
    publish_palette "$1"
    return
  fi

  frames=$(awk -v from="$active_palette" -v to="$1" '
    function channel(color, position, digits, high, low) {
      digits = "0123456789abcdef"
      high = index(digits, substr(tolower(color), position, 1)) - 1
      low = index(digits, substr(tolower(color), position + 1, 1)) - 1
      return 16 * high + low
    }
    BEGIN {
      split(from, old, " ")
      split(to, new, " ")
      for (frame = 1; frame <= 6; frame++) {
        for (i = 1; i <= 7; i++) {
          printf "#"
          for (j = 2; j <= 6; j += 2)
            printf "%02x", int((channel(old[i], j) * (6 - frame) + channel(new[i], j) * frame) / 6 + 0.5)
          printf "%s", i == 7 ? "\n" : " "
        }
      }
    }
  ') || return 1
  while IFS= read -r frame; do
    publish_palette "$frame" || return 1
    sleep 0.035
  done <<EOF
$frames
EOF
}

load_theme() {
  theme=tundra
  if [ -r "$theme_state" ]; then
    IFS= read -r theme < "$theme_state" || theme=tundra
  fi
  case "$theme" in ''|*[!a-z0-9_-]*) theme=tundra ;; esac
  [ -r "$project_dir/themes/bar/$theme" ] || theme=tundra
  [ "$theme" != "$active_theme" ] || return 0

  unset accent
  . "$project_dir/themes/bar/$theme"
  theme_accent=${accent:-$blue}
  palette="$black $white $muted $theme_accent $grey $theme_accent #$(occupied_background "$black" "$theme_accent")"
  fade_palette "$palette" || return
  active_palette=$palette
  active_theme=$theme
}

# Match the bar's background and use a little space between the readings.
segment() {
  printf '^c%s^%s %s ^c%s^%s ^d^^f6^' "$1" "${4:-}" "$2" "$white" "$3"
}

pkg_updates() {
  command -v checkupdates >/dev/null || return
  packages=$(timeout 20 checkupdates 2>/dev/null)
  [ $? -eq 0 ] && [ -n "$packages" ] || return
  printf '%s\n' "$packages" | wc -l
}

battery() {
  for bat in /sys/class/power_supply/BAT*; do
    [ -r "$bat/capacity" ] && read -r level < "$bat/capacity" || continue
    case "$level" in ''|*[!0-9]*) continue ;; esac
    state=
    [ -r "$bat/status" ] && read -r state < "$bat/status"
    color=$green
    if [ "$state" = Charging ]; then
      icon=
      color=$blue
    elif [ "$level" -le 15 ]; then
      icon=
      color=$red
    elif [ "$level" -le 35 ]; then
      icon=
    elif [ "$level" -le 65 ]; then
      icon=
    elif [ "$level" -le 85 ]; then
      icon=
    else
      icon=
    fi
    if [ "$state" = Charging ]; then
      segment "$color" "$icon" "$level%"
    else
      segment "$color" "$icon" "$level%" "^j^"
    fi
  done
}

render() {
  # KestrelDesk draws the fields on opposite sides of the title area.
  printf '%s\t' "$(LC_TIME=C date '+%a %d %b - %H:%M')"
  [ -z "$updates" ] || segment "$blue" "" "$updates"
  [ "$usb_mounted" = yes ] && segment "$green" "" "" "^j^"
  memory=$(LC_ALL=C free -h | awk '/^Mem:/ { sub(/i$/, "", $3); print $3 }')
  [ -z "$memory" ] || segment "$blue" "" "$memory" "^i^"
  battery
  printf '\t%s' "$links"
}

interval=0
updates=
links=00
usb_mounted=no
private_media="/run/media/$(id -un)"
panel_commands="$project_dir/scripts/session/panel-menu.sh"
while true; do
  load_theme
  if [ $((interval % 3)) -eq 0 ]; then
    links=$("$panel_commands" status-links)
    usb_mounted=no
    if { [ -L "$HOME/media" ] || [ -d "$private_media" ] || mountpoint -q -- "$HOME/media"; } &&
       "$project_dir/scripts/hardware/usb-media.py" status 2>/dev/null; then
      usb_mounted=yes
    fi
  fi
  xsetroot -name "$(render)" || break
  if [ "$interval" -eq 0 ]; then
    updates=$(pkg_updates)
  fi
  interval=$(((interval + 1) % 3600))
  sleep 1
done
