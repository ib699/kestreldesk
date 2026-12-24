#!/usr/bin/env python3
"""Mount a USB filesystem at ~/media and manage private UDisks mounts."""

import argparse
import fcntl
import json
import os
from pathlib import Path
import pwd
import subprocess
import sys

FILESYSTEMS = {"vfat", "exfat", "ntfs", "ext2", "ext3", "ext4", "btrfs", "f2fs", "xfs", "udf", "iso9660"}


def usb_filesystems(devices, usb_parent=False):
    for device in devices:
        on_usb = usb_parent or device["tran"] == "usb"
        if on_usb and device["type"] in ("disk", "part") and device["fstype"] in FILESYSTEMS:
            yield device
        yield from usb_filesystems(device.get("children", []), on_usb)


def usb_devices():
    output = subprocess.check_output([
        "lsblk", "--json", "--tree",
        "--output", "PATH,TYPE,TRAN,FSTYPE,UUID,MAJ:MIN,LABEL,SIZE,MOUNTPOINTS",
    ], text=True)
    return list(usb_filesystems(json.loads(output)["blockdevices"]))


def available_devices():
    return [device for device in usb_devices() if not any(device["mountpoints"] or [])]


def choose_device(devices, prompt="Mount USB"):
    if len(devices) == 1:
        return devices[0]

    labels = []
    for device in devices:
        label = "".join(char for char in (device["label"] or "") if char.isprintable())
        name = f'{device["path"]} · {device["size"]} · {device["fstype"]}'
        labels.append(f"{name} · {label}" if label else name)

    result = subprocess.run(
        ["rofi", "-dmenu", "-i", "-no-custom", "-format", "i", "-p", prompt],
        input="\n".join(labels) + "\n", text=True, capture_output=True, check=False,
    )
    if result.returncode == 1:
        return None
    result.check_returncode()
    index = int(result.stdout.strip())
    return devices[index] if 0 <= index < len(devices) else None


def mounted_usb(target, devices):
    if target.is_symlink() and not media_link(target):
        return None
    location = str(target.resolve())
    return next((device for device in devices if location in (device["mountpoints"] or [])), None)


def media_link(target):
    return target.is_symlink() and target.resolve().parent == private_media_dir()


def private_media_dir():
    return Path("/run/media") / pwd.getpwuid(os.getuid()).pw_name


def private_mount(device):
    root = private_media_dir()
    return next((path for path in device["mountpoints"] or [] if path and Path(path).parent == root), None)


def occupied(target):
    if target.is_symlink():
        return not media_link(target) or target.resolve().is_mount()
    return target.exists() and (not target.is_dir() or target.is_mount() or any(target.iterdir()))


def udisks(action, path):
    options = ["--options", "nosuid,nodev,noexec"] if action == "mount" else []
    result = subprocess.run(["udisksctl", action, "--block-device", path, "--no-user-interaction", *options],
                            text=True, capture_output=True)
    if result.returncode:
        raise ValueError(result.stderr.strip() or f"Could not {action} the USB drive.")


def mount_usb(target, device_path=None):
    if occupied(target):
        raise ValueError(f"{target} must be empty before mounting a USB drive.")

    devices = available_devices()
    if not devices:
        raise ValueError("No unmounted USB filesystem found.")
    if device_path:
        selected = next((device for device in devices if device["path"] == device_path), None)
        if selected is None:
            raise ValueError("That USB filesystem is no longer available.")
    else:
        selected = choose_device(devices)
    if selected is None:
        return

    if not any(all(device[key] == selected[key] for key in ("path", "maj:min", "uuid", "fstype"))
               for device in available_devices()):
        raise ValueError("The selected USB device changed while it was being selected.")
    path = selected["path"]
    udisks("mount", path)
    try:
        device = next((item for item in usb_devices() if item["path"] == path), None)
        location = private_mount(device) if device else None
        if location is None:
            raise ValueError("UDisks did not report a private mount point for this drive.")
        if target.is_symlink() and media_link(target) and not target.resolve().is_mount():
            target.unlink()
        elif target.is_dir() and not target.is_symlink():
            target.rmdir()
        target.symlink_to(location, target_is_directory=True)
    except (OSError, ValueError, subprocess.CalledProcessError):
        udisks("unmount", path)
        raise
    print(f"USB mounted at {target}.")


def unmount_usb(target, device_path=None):
    devices = usb_devices()
    linked = mounted_usb(target, devices)
    mounted = [device for device in devices if device == linked or private_mount(device)]
    if device_path:
        device = next((item for item in mounted if item["path"] == device_path), None)
        if device is None:
            raise ValueError("That USB filesystem is no longer mounted in your session.")
    elif linked:
        device = linked
    elif mounted:
        device = choose_device(mounted, "Unmount USB")
        if device is None:
            return
        current = next((item for item in usb_devices() if item == device and private_mount(item)), None)
        if current is None:
            raise ValueError("The USB filesystem changed while it was being selected.")
    else:
        raise ValueError("No USB filesystem is mounted in your session.")
    location = target.resolve()
    udisks("unmount", device["path"])
    if device == linked and target.is_symlink() and target.resolve() == location:
        target.unlink()
        target.mkdir(mode=0o700, exist_ok=True)
    print("USB unmounted. You can unplug it.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("mount", "unmount", "status", "list"))
    parser.add_argument("--device")
    args = parser.parse_args()
    if args.device and args.action not in ("mount", "unmount"):
        parser.error("--device is only valid for mount or unmount")
    target = Path.home() / "media"
    if args.action == "status":
        devices = usb_devices()
        return 0 if mounted_usb(target, devices) or any(map(private_mount, devices)) else 1
    if args.action == "list":
        devices = usb_devices()
        mounted = mounted_usb(target, devices)
        mounted_drives = [{**device, "location": str(target) if device == mounted else private_mount(device)}
                          for device in devices if device == mounted or private_mount(device)]
        print(json.dumps({"target": str(target), "mounted": mounted, "occupied": occupied(target),
                          "mounted_drives": mounted_drives,
                          "available": [device for device in devices if not any(device["mountpoints"] or [])]}))
        return 0

    if os.geteuid() == 0:
        raise ValueError("Run this script as your regular desktop user.")

    runtime = Path(os.environ.get("XDG_RUNTIME_DIR") or Path.home() / ".cache/kestreldesk")
    runtime.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (runtime / "kestreldesk-usb.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if args.action == "mount":
            mount_usb(target, args.device)
        else:
            unmount_usb(target, args.device)


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except BlockingIOError:
        sys.exit("Another USB mount or unmount is in progress.")
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        sys.exit(str(error))
