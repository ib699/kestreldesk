#!/usr/bin/env python3
"""Mount one USB filesystem at ~/media and unmount it before removal."""

import argparse
import fcntl
import json
import os
from pathlib import Path
import shutil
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


def choose_device(devices):
    if len(devices) == 1:
        return devices[0]

    labels = []
    for device in devices:
        label = "".join(char for char in (device["label"] or "") if char.isprintable())
        name = f'{device["path"]} · {device["size"]} · {device["fstype"]}'
        labels.append(f"{name} · {label}" if label else name)

    result = subprocess.run(
        ["rofi", "-dmenu", "-i", "-no-custom", "-format", "i", "-p", "Mount USB"],
        input="\n".join(labels) + "\n", text=True, capture_output=True, check=False,
    )
    if result.returncode == 1:
        return None
    result.check_returncode()
    index = int(result.stdout.strip())
    return devices[index] if 0 <= index < len(devices) else None


def mounted_source(target):
    result = subprocess.run(
        ["findmnt", "--mountpoint", str(target), "--noheadings", "--nofsroot", "--output", "SOURCE"],
        text=True, stdout=subprocess.PIPE, check=False,
    )
    if result.returncode == 1:
        return None
    result.check_returncode()
    return result.stdout.strip()


def mounted_usb_source(target):
    source = mounted_source(target)
    if source and any(device["path"] == source for device in usb_devices()):
        return source
    return None


def mount_usb(target, device_path=None):
    if target.is_symlink() or mounted_source(target) or (target.exists() and any(target.iterdir())):
        raise ValueError(f"{target} must be an empty, unmounted directory.")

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

    print(f'Mounting {selected["path"]} at {target}.', flush=True)
    subprocess.run(["sudo", "-v"], check=True)
    if not any(
        all(device[key] == selected[key] for key in ("path", "maj:min", "uuid", "fstype"))
        for device in available_devices()
    ):
        raise ValueError("The selected USB device changed while waiting for authorization.")

    if target.is_symlink() or mounted_source(target):
        raise ValueError(f"{target} became unavailable.")
    target.mkdir(mode=0o700, exist_ok=True)
    if any(target.iterdir()):
        raise ValueError(f"{target} must be empty.")

    fstype = selected["fstype"]
    options = ["nosuid", "nodev", "noexec"]
    if fstype in ("vfat", "exfat", "ntfs"):
        options.extend([f"uid={os.getuid()}", f"gid={os.getgid()}", "umask=077"])
    if fstype == "ntfs" and not shutil.which("mount.ntfs"):
        fstype = "ntfs3"

    subprocess.run([
        "sudo", "-n", "mount", "-t", fstype, "-o", ",".join(options),
        "--", selected["path"], str(target),
    ], check=True)
    print(f"USB mounted at {target}.")


def unmount_usb(target):
    if target.is_symlink():
        raise ValueError(f"{target} is a symbolic link.")
    source = mounted_usb_source(target)
    if not source:
        raise ValueError(f"No USB filesystem is mounted at {target}.")

    print(f"Unmounting {source} from {target}.", flush=True)
    subprocess.run(["sudo", "-v"], check=True)
    if target.is_symlink() or mounted_source(target) != source:
        raise ValueError("The mount changed while waiting for authorization.")
    subprocess.run(["sudo", "-n", "umount", "--", str(target)], check=True)
    print("USB unmounted. You can unplug it.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("mount", "unmount", "status", "list"))
    parser.add_argument("--device")
    args = parser.parse_args()
    if args.device and args.action != "mount":
        parser.error("--device is only valid for mount")
    target = Path.home() / "media"
    if args.action == "status":
        return 0 if not target.is_symlink() and mounted_usb_source(target) else 1
    if args.action == "list":
        devices = usb_devices()
        source = None if target.is_symlink() else mounted_source(target)
        mounted = next((device for device in devices if device["path"] == source), None)
        occupied = bool(source) or target.is_symlink() or (
            target.exists() and (not target.is_dir() or any(target.iterdir()))
        )
        print(json.dumps({"target": str(target), "mounted": mounted, "occupied": occupied,
                          "available": [device for device in devices if not any(device["mountpoints"] or [])]}))
        return 0

    if os.geteuid() == 0:
        raise ValueError("Run this script as your regular user. It prompts for sudo when needed.")

    runtime = Path(os.environ.get("XDG_RUNTIME_DIR") or Path.home() / ".cache/chadwm")
    runtime.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (runtime / "chadwm-usb.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if args.action == "mount":
            mount_usb(target, args.device)
        else:
            unmount_usb(target)


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except BlockingIOError:
        sys.exit("Another USB mount or unmount is in progress.")
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        sys.exit(str(error))
