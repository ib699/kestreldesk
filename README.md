# ChadWM

An X11 desktop with six workspaces, a built-in status bar, and an Eww panel for Wi-Fi, Bluetooth, audio, brightness, and power. Based on [siduck/chadwm](https://github.com/siduck/chadwm).

[Screenshots](#screenshots) · [Install](#install-on-arch-linux) · [Shortcuts](#shortcuts) · [Themes](#wallpapers-and-bar-themes) · [Project layout](#project-layout)

## Screenshots

### Desktop bar and Quick Settings

![ChadWM desktop with the top bar and Quick Settings open](assets/screenshots/desktop-quick-settings.png)

### ChadWM Settings

![ChadWM Settings on the Connections page](assets/screenshots/settings-connections.png)

![Collapsible categories in the keyboard shortcut editor](assets/screenshots/settings-keyboard.png)

### Appearance and theme pickers

![Appearance page with the wallpaper gallery and desktop palette picker](assets/screenshots/settings-wallpaper-picker.png)

![Rofi launcher theme picker and preview controls](assets/screenshots/settings-rofi-picker.png)

<details>
<summary>More desktop screenshots</summary>

![ChadWM desktop preview](assets/screenshots/desktop-original.png)

![ChadWM desktop with an alternate wallpaper](assets/screenshots/desktop-alternate.png)

</details>

## Install on Arch Linux

### Install the base packages and Eww

```sh
sudo pacman -S --needed base-devel git libx11 libxinerama libxft libxrender \
  libxi libxrandr fontconfig freetype2 imlib2
sudo pacman -S --needed xorg-server xorg-xinit xorg-xrandr xorg-xrdb \
  xorg-xset xorg-xsetroot xorg-setxkbmap dash feh ttf-jetbrains-mono-nerd \
  rofi alacritty psmisc python
```

For Quick Settings, install [`eww` from the AUR](https://aur.archlinux.org/packages/eww) with your preferred AUR helper, or follow [Eww’s X11 build guide](https://elkowar.github.io/eww/eww.html). Check that `eww --version` runs.

### Build ChadWM and link Quick Settings

The keybindings and session scripts expect the checkout at `~/.config/chadwm`. If it already exists there, start at `make`.

```sh
mkdir -p "$HOME/.config"
git clone https://github.com/ib699/chadwm.git "$HOME/.config/chadwm"
make -C "$HOME/.config/chadwm/chadwm"
sudo make -C "$HOME/.config/chadwm/chadwm" install
```

Link Eww so edits in the repo take effect when you reload it. If you have an existing Eww config, move it to a backup path first. Skip the link command if it already points to this checkout.

```sh
config_home="${XDG_CONFIG_HOME:-$HOME/.config}"
mkdir -p "$config_home"
ln -sT "$HOME/.config/chadwm/config/eww" "$config_home/eww"
```

### Start ChadWM

From a text console, run:

```sh
startx "$HOME/.config/chadwm/scripts/session/run.sh"
```

<details>
<summary>Start from a graphical login screen</summary>

Create `/usr/share/xsessions/chadwm.desktop` with the following content. Replace `/home/YOUR_USER` with your absolute home directory, then select **ChadWM** at login.

```ini
[Desktop Entry]
Name=ChadWM
Exec=/home/YOUR_USER/.config/chadwm/scripts/session/run.sh
Type=Application
```

</details>

## Enable the features you use

| Feature | Arch packages | Setup |
| --- | --- | --- |
| Wi-Fi | `networkmanager`, `python-gobject`, `nm-connection-editor` | NetworkManager must manage the adapter. The editor package is for the **Network settings** button. |
| Bluetooth | `bluez`, `blueman`, `python-gobject` | Start `bluetooth.service`. Blueman handles pairing prompts. |
| ChadWM Settings | `python-gobject`, `gtk3`, `sudo` | Uses the existing ChadWM build tools and opens Alacritty for installation authorization. |
| Audio | `libpulse` | Provides `pactl`. Use a running PulseAudio server or PipeWire with `pipewire-pulse` and `wireplumber`. |
| Brightness | `brightnessctl` | Requires a backlight device. If installed, `xorg-xbacklight` also sets the initial brightness on supported displays. |
| Lock and sleep | `slock` | ChadWM uses systemd for suspend and hibernate. Configure hibernation on your system before using it. |
| Update count | `pacman-contrib` | Adds the `checkupdates` command used by the bar. |
| Shadows and transparency | `xcompmgr` | Starts automatically when installed. |
| Extra shortcuts | `flameshot`, `chromium`, `thunar` | Powers Print Screen, Alt+D, and Alt+E respectively. |

If you're setting up Bluetooth, run `sudo systemctl enable --now bluetooth.service`. If NetworkManager is your chosen network manager, run `sudo systemctl enable --now NetworkManager.service`. Migrate any existing connections before switching from another network service.

## Shortcuts

| Keys | Action |
| --- | --- |
| Alt+Ctrl+U | Toggle Quick Settings |
| Alt+U | Mount a USB drive at `~/media` |
| Alt+Shift+U | Unmount the USB drive from `~/media` |
| Alt+Shift+T | Open the desktop theme switcher |
| Alt+Shift+S | Open ChadWM Settings |
| Alt+Enter | Open Alacritty |
| Alt+C | Open Rofi |
| Alt+1 to Alt+6 | Switch workspace |
| Alt+, / Alt+. | Focus the previous or next monitor |
| Alt+P | Refresh the display layout |
| F6 / F7 | Lower or raise brightness |
| Alt+L | Lock and hibernate |
| Alt+Ctrl+Q | End the session |

Click the network, Bluetooth, audio, or power icon in the bar or press **Alt+Ctrl+U** to open Quick Settings. Wi-Fi refreshes in the background when the panel opens. Use the Wi-Fi and Bluetooth arrows to browse connections and right-click a connected row for **Disconnect**. Select **ChadWM Settings** to open the Connections page.

Click **us** or **ir** between the battery percentage and Bluetooth to switch keyboard layouts. **Shift+Space** switches layouts too.

### Edit shortcuts in ChadWM Settings

Press **Alt+Shift+S** or run `~/.config/chadwm/settings/chadwm-settings.py`. Select **Keyboard** in the sidebar to see the bindings from `chadwm/config.def.h`. Click a category to expand it or search to open matching categories automatically.

Click **Edit** beside a shortcut to change it individually. To edit several shortcuts, check their boxes and click **Edit Selected**. Record a shortcut for each action or use **Skip** to move on. **Stop** ends the sequence and keeps the edits you already made.

Select **Apply & Rebuild** to compile and install your changes. Enter your sudo password in Alacritty if prompted. After installation, choose **Reboot** to load the new shortcuts or **Later** to keep working and load them the next time ChadWM starts.

**Connections** is the home page. Use it to switch Wi-Fi and Bluetooth on or off, or open NetworkManager's connection editor and Blueman's device manager.

### Monocle and window tabs

Monocle stacks the tiled windows on the current workspace so the focused window fills the available space. With two or more windows open, a tab bar appears at the bottom. Click a tab to switch windows. The layout indicator shows the window count, such as `[3]`.

| Keys | Action |
| --- | --- |
| Alt+Shift+F | Switch to Monocle |
| Alt+T | Return to regular tiling |
| Alt+J / Alt+K | Focus the next or previous window |
| Alt+Shift+J / Alt+Shift+K | Move the focused window forward or backward in the tab order |
| Alt+Ctrl+W | Switch the bottom tab bar between automatic and hidden |
| Alt+Space | Toggle between the current and previous layout for this workspace |

### USB drives

In **ChadWM Settings → USB drives**, choose a USB drive and select **Mount** or **Unmount**. Follow the sudo prompt in Alacritty. Drives use `~/media`, so that directory must be empty before you mount a drive.

**Alt+U** opens a terminal for the sudo prompt. If several USB filesystems are available, pick one in Rofi. A USB icon appears to the left of the RAM icon while a drive is mounted. Press **Alt+Shift+U** and wait for confirmation before unplugging it. You can also run [`usb-media.py`](scripts/hardware/usb-media.py) with `mount` or `unmount` from your terminal.

### Displays

Open **ChadWM Settings → Displays** to extend the desktop or use only the selected monitor. Choose each display's resolution and desktop zoom. For example, 125% zoom makes the whole desktop on that monitor larger. Enable **Use this zoom on all displays** to share the zoom setting. Applied settings are restored at login and when displays reconnect. **Alt+P** reapplies the saved layout.

## Wallpapers and bar themes

Press **Alt+Shift+T** to open **Appearance** in ChadWM Settings. On **Desktop**, choose a wallpaper or a palette and use the apply button. Choosing a palette shows matching wallpapers. When both choices change, use **Apply Both** or open **Apply Only** to save one. Clear **Matching wallpapers only** to browse the full collection. The desktop palette applies to the bar, Quick Settings, and ChadWM Settings.

On **Rofi launcher**, choose an installed theme and use **Preview in Rofi** or **Apply Rofi Theme**. The bundled **LinUtil** option comes from the SideTab Nord configuration used by earlier LinUtil releases. [DWM Titus theme source](https://github.com/ChrisTitusTech/dwm-titus/blob/8a178bcf7aff2c79061ea1997d3d4dc9cdb5aad0/config/rofi/themes/sidetab-nord.rasi)

On **GTK apps**, choose one of the 15 bundled DWM Titus themes and select **Apply GTK Theme**. Reopen GTK applications to see the change. [DWM Titus GTK themes](https://github.com/ChrisTitusTech/dwm-titus/tree/8e98f59093028fa695fdea64a1b2bbad345088a9/assets/themes)

The gallery includes the **220 images** in the [ML4W wallpaper collection](https://github.com/mylinuxforwork/wallpaper) at the pinned revision. It uses curated pairings and recommends additional images by color similarity. Choose **Download ML4W Wallpapers** or run the command below. The full collection is about 790 MB. Downloads use `curl`, skip complete files, resume partial files, and store images in the ignored `assets/wallpapers/ml4w/` directory.

```sh
~/.config/chadwm/scripts/appearance/theme-menu.sh --download
```

The bar blends between palettes. Wallpapers fade in with an active X11 compositor such as `xcompmgr` and Python GTK bindings (`python-gobject` and `gtk3` on Arch). Without those, wallpaper changes apply immediately.

If upgrading an existing installation, [rebuild ChadWM](#customize) and start a fresh session once to load the shortcut and live bar colors. Subsequent switches apply in the running session.

## Project layout

| Folder | Contents |
| --- | --- |
| [`chadwm/`](chadwm/) | Native window manager, layout code, and [keybindings](chadwm/config.def.h). |
| [`settings/`](settings/) | GTK settings app, shortcut editor, Appearance, and hardware pages. |
| [`config/`](config/) | Eww Quick Settings, Rofi launcher configuration, and X11 configuration examples. |
| [`scripts/session/`](scripts/session/) | Session startup, status bar, Quick Settings actions, and the keyboard layout toggle. |
| [`scripts/hardware/`](scripts/hardware/) | XRandR display configuration and USB mount controls. |
| [`scripts/appearance/`](scripts/appearance/) | Wallpaper download, desktop palette switching, and wallpaper fades. |
| [`scripts/tools/`](scripts/tools/) | Standalone utilities. |
| [`themes/`](themes/) | Bar palettes, Rofi themes, GTK themes, and the wallpaper catalog. |
| [`assets/`](assets/) | The default wallpaper, downloaded wallpapers, and README screenshots. |

The session entry point is [`scripts/session/run.sh`](scripts/session/run.sh). If upgrading from the old layout, point your login entry at that script and link Eww to `config/eww/`. Move previously downloaded wallpapers into `assets/wallpapers/ml4w/`.

## Customize

- Edit [`chadwm/config.def.h`](chadwm/config.def.h) for native keybindings, layouts, and window colors. Edit [`themes/bar/`](themes/bar/) for switchable bar palettes.
- Edit [`config/eww/eww.yuck`](config/eww/eww.yuck) and [`config/eww/eww.scss`](config/eww/eww.scss) for Quick Settings. Run `eww reload` to apply changes.
- Try the bundled Rofi configuration with `rofi -config "$HOME/.config/chadwm/config/rofi/config.rasi" -show drun`.
- Automatic display settings keep the laptop primary in extended mode. The `DP-2` preset uses 1080p and 80% desktop zoom.

<details>
<summary>Rebuild after editing config.def.h</summary>

Save any local changes to the generated `config.h` before copying over it.

```sh
cd "$HOME/.config/chadwm/chadwm"
cp config.def.h config.h
make
sudo make install
```

Start a new ChadWM session to load the rebuilt binary.

</details>

## Troubleshooting

- **ChadWM doesn't start.** Run `command -v chadwm`. The default install location is `/usr/local/bin/chadwm`.
- **Quick Settings doesn't open.** Check that `eww list-windows` shows `quick-settings`. To test the launcher, run `~/.config/chadwm/scripts/session/panel-menu.sh quick-settings` from the X11 session. Check `eww logs` for errors.
- **Wi-Fi or Bluetooth is missing.** Check that the corresponding service is active and the adapter is available. The feature table above lists the packages for each control.
