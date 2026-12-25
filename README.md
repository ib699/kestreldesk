# KestrelDesk

KestrelDesk is a keyboard-first X11 tiling desktop based on [ChadWM](https://github.com/siduck/chadwm). It pairs six workspaces and a built-in status bar with Eww Quick Settings and one app for connections, displays, themes, and shortcuts.

[Screenshots](#screenshots) · [Install](#install-on-arch-linux) · [Shortcuts](#shortcuts) · [Connections](#connections) · [Themes](#wallpapers-and-bar-themes) · [Project layout](#project-layout)

## Screenshots

### Desktop and Quick Settings

![KestrelDesk desktop with Appearance and Eww Quick Settings open](assets/screenshots/desktop-quick-settings.png)

### Connections

![KestrelDesk Settings on the Connections page](assets/screenshots/settings-connections.png)

<details>
<summary>Bluetooth, displays, and other settings</summary>

![Bluetooth connections and device details](assets/screenshots/settings-bluetooth.png)

![Display layouts, resolution, and zoom controls](assets/screenshots/settings-displays.png)

![USB drive management](assets/screenshots/settings-usb.png)

![Mouse and touchpad preferences](assets/screenshots/settings-pointer.png)

![Collapsible categories in the keyboard shortcut editor](assets/screenshots/settings-keyboard.png)

</details>

### Appearance and theme pickers

![Appearance page with Shikai wallpapers and the desktop palette picker](assets/screenshots/settings-wallpaper-picker.png)

![Rofi launcher theme picker and preview controls](assets/screenshots/settings-rofi-picker.png)

<details>
<summary>More desktop screenshots</summary>

![KestrelDesk desktop and top bar](assets/screenshots/desktop-original.png)

![KestrelDesk desktop with an alternate wallpaper](assets/screenshots/desktop-alternate.png)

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

### Build KestrelDesk and link Quick Settings

The default checkout is `~/.config/KestrelDesk`. Install the window manager as `kestreldesk` in `~/.local/bin`. If your checkout is already there, start at `make`.

```sh
mkdir -p "$HOME/.config"
git clone https://github.com/ib699/KestrelDesk.git "$HOME/.config/KestrelDesk"
make -C "$HOME/.config/KestrelDesk/KestrelDesk"
make -C "$HOME/.config/KestrelDesk/KestrelDesk" PREFIX="$HOME/.local" install
```

Link Eww so edits in the repo take effect when you reload it. If you have an existing Eww config, move it to a backup path first. Skip the link command if it already points to this checkout.

```sh
config_home="${XDG_CONFIG_HOME:-$HOME/.config}"
mkdir -p "$config_home"
ln -sT "$HOME/.config/KestrelDesk/config/eww" "$config_home/eww"
```

### Start KestrelDesk

From a text console, run:

```sh
startx "$HOME/.config/KestrelDesk/scripts/session/run.sh"
```

<details>
<summary>Start from a graphical login screen</summary>

Create `/usr/share/xsessions/kestreldesk.desktop` with the following content. Replace `/home/YOUR_USER` with your absolute home directory, then select **KestrelDesk** at login.

```ini
[Desktop Entry]
Name=KestrelDesk
Exec=/home/YOUR_USER/.config/KestrelDesk/scripts/session/run.sh
Type=Application
```

</details>

## Enable the features you use

| Feature | Arch packages | Setup |
| --- | --- | --- |
| Wi-Fi and Ethernet | `networkmanager`, `python-gobject`, `nm-connection-editor` | NetworkManager must manage the adapters. The editor package opens advanced settings. |
| Bluetooth | `bluez`, `blueman`, `python-gobject` | Start `bluetooth.service`. Blueman handles pairing prompts. |
| KestrelDesk Settings | `python-gobject`, `gtk3` | Uses the existing build tools. A system-wide install also requires `sudo` for shortcut rebuilds. |
| USB drives | `udisks2`, `polkit` | Uses the permissions of your active local desktop session. |
| USB automount | `udiskie` | Optional. Enable it as described under [USB drives](#usb-drives). |
| Mouse & touchpad | `xorg-xinput` | Controls X11 devices using the libinput driver. |
| Audio | `libpulse` | Provides `pactl`. Use a running PulseAudio server or PipeWire with `pipewire-pulse` and `wireplumber`. |
| Brightness | `brightnessctl` | Requires a backlight device. If installed, `xorg-xbacklight` also sets the initial brightness on supported displays. |
| Lock and sleep | `slock` | KestrelDesk uses systemd for suspend and hibernate. Configure hibernation on your system before using it. |
| Update count | `pacman-contrib` | Adds the `checkupdates` command used by the bar. |
| Shadows and transparency | `xcompmgr` | Starts automatically when installed. |
| Extra shortcuts | `flameshot`, `chromium`, `thunar` | Powers Print Screen, Alt+D, and Alt+E respectively. |

If you're setting up Bluetooth, run `sudo systemctl enable --now bluetooth.service`. If NetworkManager is your chosen network manager, run `sudo systemctl enable --now NetworkManager.service`. Migrate any existing connections before switching from another network service.

## Shortcuts

| Keys | Action |
| --- | --- |
| Alt+Ctrl+U | Toggle Quick Settings |
| Alt+U | Mount a USB drive at `~/media` |
| Alt+Shift+U | Unmount the USB drive from `~/media` or select a privately mounted USB drive |
| Alt+Shift+T | Open the desktop theme switcher |
| Alt+Shift+S | Open KestrelDesk Settings |
| Alt+Enter | Open Alacritty |
| Alt+C | Open Rofi |
| Alt+1 to Alt+6 | Switch workspace |
| Alt+, / Alt+. | Focus the previous or next monitor |
| Alt+P | Refresh the display layout |
| F6 / F7 | Lower or raise brightness |
| Alt+L | Lock and hibernate |
| Alt+Ctrl+Q | End the session |

Click the network, Bluetooth, audio, or power icon in the bar or press **Alt+Ctrl+U** to open Quick Settings. Wi-Fi refreshes in the background when the panel opens. Use the Wi-Fi and Bluetooth arrows to browse connections and right-click a connected row for **Disconnect**. Select **KestrelDesk Settings** to open the Connections page.

Click **us** or **ir** between the battery percentage and Bluetooth to switch keyboard layouts. **Shift+Space** switches layouts too.

The bar shows workspaces as dots. Larger dots indicate open windows. The active workspace has a rounded accent marker that briefly splits into three dots as it moves. Click a dot or use **Alt+1** through **Alt+6**.

### Edit shortcuts in KestrelDesk Settings

Press **Alt+Shift+S** or run `~/.config/KestrelDesk/settings/kestreldesk-settings.py`. Select **Keyboard** in the sidebar to see the bindings from `KestrelDesk/config.def.h`. Click a category to expand it or search to open matching categories automatically.

Click **Edit** beside a shortcut to change it individually. To edit several shortcuts, check their boxes and click **Edit Selected**. Record a shortcut for each action or use **Skip** to move on. **Stop** ends the sequence and keeps the edits you already made.

Select **Apply & Rebuild** to compile and install your changes. Enter your sudo password in Alacritty if prompted. After installation, choose **Reboot** to load the new shortcuts or **Later** to keep working and load them the next time KestrelDesk starts.

### Connections

Open **KestrelDesk Settings → Connections**. Its two tabs keep network and Bluetooth controls separate.

- **Wi-Fi & Ethernet** shows nearby networks, saved profiles, and active wired connections. Use **Refresh Wi-Fi** to scan. Select a network for its signal, security, and frequency. Active connections also show IP addresses, gateways, and DNS servers. Use **Connect**, **Disconnect**, or **Forget Network** on a saved Wi-Fi profile. Open **Network Settings** for enterprise Wi-Fi, static IPs, VPNs, and other profiles.
- **Bluetooth** shows paired and nearby devices. Use **Scan Devices** to find a device, then select it to pair, connect, disconnect, or unpair. Device details include its address, pairing and trust status, and battery level when BlueZ reports it. Open **Bluetooth Settings** for Blueman’s advanced controls.

### Monocle and window tabs

Monocle stacks the tiled windows on the current workspace so the focused window fills the available space. With two or more windows open, a tab bar appears at the bottom. Click a tab to switch windows. Each layout has a bar icon from the bundled font requirement. Monocle uses a single-window icon with the window count beside it. [Nerd Fonts icon reference](https://www.nerdfonts.com/cheat-sheet)

| Keys | Action |
| --- | --- |
| Alt+Shift+F | Switch to Monocle |
| Alt+T | Return to regular tiling |
| Alt+J / Alt+K | Focus the next or previous window |
| Alt+Shift+J / Alt+Shift+K | Move the focused window forward or backward in the tab order |
| Alt+Ctrl+W | Switch the bottom tab bar between automatic and hidden |
| Alt+Space | Toggle between the current and previous layout for this workspace |

### USB drives

In **KestrelDesk Settings → USB drives**, select a drive to see its mount location, then choose **Mount** or **Unmount**. A manual mount is accessible at `~/media`, which must be empty before mounting. Drives mounted by UDiskie appear here with their own paths under `/run/media/$USER`.

**Alt+U** mounts a USB drive. If several USB filesystems are available, pick one in Rofi. A USB icon appears to the left of the RAM icon while a drive is mounted. Press **Alt+Shift+U** and wait for confirmation before unplugging it. The shortcut unmounts `~/media` first and offers a picker if several other USB drives are mounted. You can also run [`usb-media.py`](scripts/hardware/usb-media.py) with `mount` or `unmount` from your terminal.

To automount removable media at login, install [UDiskie](https://archlinux.org/packages/extra/any/udiskie/) and create the opt-in file.

```sh
sudo pacman -S udiskie
mkdir -p "${XDG_STATE_HOME:-$HOME/.local/state}/kestreldesk"
touch "${XDG_STATE_HOME:-$HOME/.local/state}/KestrelDesk/usb-automount"
```

Sign out and back in to start UDiskie. It mounts media as your desktop user. The manual controls also work with USB drives mounted automatically.

### Displays

Open **KestrelDesk Settings → Displays** and choose Extend, Mirror, Primary display only, External display only, or Selected display only. Select a monitor card to change its resolution or zoom. Mirror mode uses a resolution shared by all connected displays and a single zoom level. External-only falls back to the built-in display when the external display is unplugged.

After applying a change, select **Keep Changes** within 10 seconds or KestrelDesk restores the previous layout. Confirmed settings are restored at login and when displays reconnect. **Alt+P** reapplies the saved layout.

### Power

Open **KestrelDesk Settings → Power** to see charge, battery health, and estimated time remaining when the hardware reports it. Choose a power profile and select **Apply Profile**. The app uses the system power profiles service when available and otherwise offers the profiles exposed by the firmware. Applying a firmware profile may require administrator authorization. [Power profiles API](https://upower.pages.freedesktop.org/power-profiles-daemon/gdbus-org.freedesktop.UPower.PowerProfiles.html) · [Linux firmware profiles](https://www.kernel.org/doc/html/latest/userspace-api/sysfs-platform_profile.html)

Use **Display Power Saving** to choose how long the screens stay on while idle. The timeout is saved for future logins. [ArchWiki display power management](https://wiki.archlinux.org/title/Display_Power_Management_Signaling)

### Mouse & touchpad

Open **KestrelDesk Settings → Mouse & Touchpad** to change pointer speed, natural scrolling, or tap-to-click. The available controls follow your libinput devices. Saved preferences are applied at login.

## Wallpapers and bar themes

Press **Alt+Shift+T** to open **Appearance** in KestrelDesk Settings. On **Desktop**, choose a wallpaper or a palette and use the apply button. Choosing a palette shows matching wallpapers. When both choices change, use **Apply Both** or open **Apply Only** to save one. Clear **Matching wallpapers only** to browse the full collection. The desktop palette applies to the bar, Quick Settings, and KestrelDesk Settings.

On **Rofi launcher**, choose an installed theme and use **Preview in Rofi** or **Apply Rofi Theme**. The bundled **LinUtil** option comes from the SideTab Nord configuration used by earlier LinUtil releases. [DWM Titus theme source](https://github.com/ChrisTitusTech/dwm-titus/blob/8a178bcf7aff2c79061ea1997d3d4dc9cdb5aad0/config/rofi/themes/sidetab-nord.rasi)

On **GTK apps**, choose one of the 15 bundled DWM Titus themes and select **Apply GTK Theme**. Reopen GTK applications to see the change. [DWM Titus GTK themes](https://github.com/ChrisTitusTech/dwm-titus/tree/8e98f59093028fa695fdea64a1b2bbad345088a9/assets/themes)

If the Shikai LightDM greeter is installed, its login wallpapers also appear in **Appearance → Desktop**. Search for **Shikai**, select an image, and choose **Apply Wallpaper** to use it on your desktop. Shikai’s login-screen shuffle is controlled from the greeter. [Shikai](https://github.com/TheWisker/Shikai)

The gallery includes the **220 images** in the [ML4W wallpaper collection](https://github.com/mylinuxforwork/wallpaper) at the pinned revision. It uses curated pairings and recommends additional images by color similarity. Choose **Download ML4W Wallpapers** or run the command below. The full collection is about 790 MB. Downloads use `curl`, skip complete files, resume partial files, and store images in the ignored `assets/wallpapers/ml4w/` directory.

```sh
~/.config/KestrelDesk/scripts/appearance/theme-menu.sh --download
```

The bar blends between palettes. Wallpapers fade in with an active X11 compositor such as `xcompmgr` and Python GTK bindings (`python-gobject` and `gtk3` on Arch). Without those, wallpaper changes apply immediately.

If upgrading an existing installation, [rebuild KestrelDesk](#customize) and start a fresh session once to load the shortcut and live bar colors. Subsequent switches apply in the running session.

## Project layout

| Folder | Contents |
| --- | --- |
| [`KestrelDesk/`](KestrelDesk/) | Native window manager, layout code, and [keybindings](KestrelDesk/config.def.h). |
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

- Edit [`KestrelDesk/config.def.h`](KestrelDesk/config.def.h) for native keybindings, layouts, and window colors. Edit [`themes/bar/`](themes/bar/) for switchable bar palettes.
- Edit [`config/eww/eww.yuck`](config/eww/eww.yuck) and [`config/eww/eww.scss`](config/eww/eww.scss) for Quick Settings. Run `eww reload` to apply changes.
- Try the bundled Rofi configuration with `rofi -config "$HOME/.config/KestrelDesk/config/rofi/config.rasi" -show drun`.
- Automatic display settings keep the laptop primary in extended mode. The `DP-2` preset uses 1080p and 80% desktop zoom.

<details>
<summary>Rebuild after editing config.def.h</summary>

Save any local changes to the generated `config.h` before copying over it.

```sh
cd "$HOME/.config/KestrelDesk/KestrelDesk"
cp config.def.h config.h
make
make PREFIX="$HOME/.local" install
```

Start a new KestrelDesk session to load the rebuilt binary.

</details>

## Troubleshooting

- **KestrelDesk doesn't start.** Check `~/.local/bin/kestreldesk` first. The session launcher also checks `PATH` for a system-wide install.
- **Quick Settings doesn't open.** Check that `eww list-windows` shows `quick-settings`. To test the launcher, run `~/.config/KestrelDesk/scripts/session/panel-menu.sh quick-settings` from the X11 session. Check `eww logs` for errors.
- **Wi-Fi or Bluetooth is missing.** Check that the corresponding service is active and the adapter is available. The feature table above lists the packages for each control.
