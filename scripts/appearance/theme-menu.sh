#!/bin/bash

project_dir=$(CDPATH= cd -- "$(dirname -- "$(readlink -f -- "$0")")/../.." && pwd) || exit 1
wallpaper_dir="$project_dir/assets/wallpapers/ml4w"
# Keep using the cache in older checkouts until it is moved.
if [[ -d "$project_dir/wallpapers" && ! -L "$project_dir/wallpapers" ]]; then
    wallpaper_dir="$project_dir/wallpapers"
fi
catalog="$project_dir/themes/wallpapers.tsv"
collection="https://raw.githubusercontent.com/mylinuxforwork/wallpaper/9e9d463d80e6090e1a60cfdfbd17dcd82eddd779"
state_dir="${XDG_STATE_HOME:-$HOME/.local/state}/chadwm"
state_file="$state_dir/theme"
default_wallpaper="$project_dir/assets/wallpapers/chad.png"

download_wallpaper() {
    local filename=$1 size=$2 target temporary
    target="$wallpaper_dir/$filename"
    temporary="$wallpaper_dir/.downloads/$filename"
    [[ -f "$target" && $(stat -c %s -- "$target") == "$size" ]] && return 0
    if [[ ! -f "$temporary" || $(stat -c %s -- "$temporary") != "$size" ]]; then
        curl -fsSL --continue-at - --retry 2 --connect-timeout 15 --max-time 240 \
            "$collection/$filename" -o "$temporary" || :
    fi
    if [[ -f "$temporary" && $(stat -c %s -- "$temporary") == "$size" ]] &&
        mv -fT -- "$temporary" "$target"; then
        printf 'Downloaded %s\n' "$filename"
    else
        printf 'Could not download %s\n' "$filename" >&2
        return 1
    fi
}

download_wallpapers() {
    local group filename size
    mkdir -p -- "$wallpaper_dir/.downloads" || return 1
    exec 9>"$wallpaper_dir/.downloads/lock" || return 1
    flock -n 9 || { printf 'A wallpaper download is already running.\n' >&2; return 1; }
    export wallpaper_dir collection
    export -f download_wallpaper
    while IFS=$'\t' read -r group filename size; do
        printf '%s\0%s\0' "$filename" "$size"
    done < "$catalog" | xargs -0 -r -n 2 -P 8 bash -c 'download_wallpaper "$1" "$2"' _
}

set_wallpaper() {
    feh --no-fehbg --bg-fill -- "$1"
}

save_selection() {
    local temporary
    mkdir -p -- "$state_dir" || return 1
    temporary=$(mktemp "$state_dir/.theme.XXXXXX") || return 1
    if printf '%s\n%s\n' "$palette" "$wallpaper" > "$temporary" &&
        { [[ "$wallpaper" -ef "$previous_wallpaper" ]] ||
            timeout 5s python3 "$project_dir/scripts/appearance/wallpaper-fade.py" "$wallpaper" ||
            set_wallpaper "$wallpaper"; } &&
        mv -fT -- "$temporary" "$state_file"; then
        eww update qs_palette="$palette" >/dev/null 2>&1 || :
        return
    fi
    rm -f -- "$temporary"
    return 1
}

palette=tundra
wallpaper="$default_wallpaper"
if [[ -r "$state_file" ]]; then
    {
        IFS= read -r palette || palette=tundra
        IFS= read -r wallpaper || wallpaper="$default_wallpaper"
    } < "$state_file"
fi
[[ -r "$wallpaper" ]] || wallpaper="$default_wallpaper"

case ${1:-} in
    --restore) set_wallpaper "$wallpaper"; exit $? ;;
    --palette)
        [[ "$palette" =~ ^[a-z0-9_-]+$ && -f "$project_dir/themes/bar/$palette" ]] || palette=tundra
        printf '%s\n' "$palette"
        exit 0
        ;;
    --download) download_wallpapers; exit $? ;;
    --apply)
        if [[ $# != 3 || ! "$2" =~ ^[a-z0-9_-]+$ || ! -f "$project_dir/themes/bar/$2" ||
              "$3" != /* || "$3" == *$'\n'* || ! -f "$3" || ! -r "$3" ]]; then
            printf 'Choose an existing desktop palette and wallpaper.\n' >&2
            exit 2
        fi
        previous_wallpaper=$wallpaper
        palette=$2
        wallpaper=$3
        save_selection || {
            printf 'ChadWM could not apply the desktop theme.\n' >&2
            exit 1
        }
        ;;
    "") exec "$project_dir/settings/chadwm-settings.py" --appearance ;;
    *) printf 'Usage: %s [--restore|--palette|--download|--apply PALETTE WALLPAPER]\n' "$0" >&2; exit 2 ;;
esac
