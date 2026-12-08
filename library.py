"""Index local videos and USB volumes without copying video data."""

import hashlib
import json
import os
import stat
import subprocess
import threading
from dataclasses import dataclass
from pathlib import Path

from metadata import recognize

VIDEO = {
    ".mp4": "video/mp4", ".m4v": "video/mp4", ".webm": "video/webm",
    ".ogg": "video/ogg", ".ogv": "video/ogg", ".mkv": "video/x-matroska",
    ".mov": "video/quicktime", ".avi": "video/x-msvideo", ".ts": "video/mp2t",
}
FILESYSTEMS = {"ext2", "ext3", "ext4", "btrfs", "xfs", "ntfs", "exfat", "vfat", "f2fs"}
EXCLUDED_LABELS = {"WINUSB", "RECOVERY", "EFI"}
REMOVABLE_MOUNT_ROOTS = tuple(Path(p) for p in ("/run/media", "/media", "/mnt", "/srv"))
CATEGORIES = {
    "film": "film", "films": "film", "movies": "film",
    "serie": "series", "series": "series", "tv": "series", "tv shows": "series",
    "anime": "anime", "animes": "anime",
}


@dataclass(frozen=True)
class Source:
    key: str
    label: str
    root: Path


@dataclass(frozen=True)
class Video:
    source: Source
    relative: Path
    device: int

    @property
    def path(self):
        return self.source.root / self.relative

    def public(self, key):
        identity = recognize(self.relative.stem)
        folders = self.relative.parts[:-1]
        category, collection = "film", "/".join(folders)
        for index, folder in enumerate(folders):
            normalized = folder.casefold().replace("é", "e")
            if normalized in CATEGORIES:
                category = CATEGORIES[normalized]
                collection = "/".join(folders[index + 1:])
                break
        else:
            if identity["anime_hint"] and identity["episode"]:
                category = "anime"
            elif identity["episode"]:
                category = "series"
        title = " · ".join(filter(None, (identity["name"], identity["year"], identity["episode"])))
        return {"id": key, "title": title, "collection": collection, **identity,
                "category": category, "source": self.source.label,
                "format": self.relative.suffix[1:].upper(), "url": f"/media/{key}"}



def usb_volumes(nodes, on_usb=False):
    for node in nodes:
        connected = on_usb or node.get("tran") == "usb"
        if connected and node.get("fstype") in FILESYSTEMS:
            if (node.get("label") or "").upper() not in EXCLUDED_LABELS:
                yield node
        yield from usb_volumes(node.get("children", []), connected)


def block_volumes():
    try:
        completed = subprocess.run(
            ["lsblk", "--json", "--tree", "-o", "NAME,PATH,TRAN,FSTYPE,LABEL,UUID,MOUNTPOINTS"],
            capture_output=True, text=True, check=True, timeout=5,
        )
        return list(usb_volumes(json.loads(completed.stdout)["blockdevices"]))
    except (OSError, subprocess.SubprocessError, ValueError, KeyError):
        return None


def scan(source):
    try:
        root_device = source.root.stat().st_dev
    except OSError:
        return
    for folder, directories, files in os.walk(source.root):
        directory = Path(folder)
        try:
            if directory.stat().st_dev != root_device:
                directories.clear()
                continue
        except OSError:
            directories.clear()
            continue
        directories[:] = [name for name in directories if not name.startswith(".")
                          and name not in {"lost+found", "System Volume Information", "$RECYCLE.BIN"}]
        for name in files:
            candidate = directory / name
            if name.startswith(".") or candidate.suffix.lower() not in VIDEO:
                continue
            try:
                info = candidate.lstat()
            except OSError:
                continue
            if not stat.S_ISREG(info.st_mode) or info.st_dev != root_device:
                continue
            relative = candidate.relative_to(source.root)
            key = hashlib.sha256(f"{source.key}\0{relative.as_posix()}".encode()).hexdigest()
            yield key, Video(source, relative, root_device)


def open_video(video):
    """Open each path segment without following symlinks or crossing devices."""
    dir_flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    fd = os.open(video.source.root, dir_flags)
    try:
        for part in video.relative.parts[:-1]:
            child = os.open(part, dir_flags, dir_fd=fd)
            os.close(fd)
            fd = child
        if os.fstat(fd).st_dev != video.device:
            raise FileNotFoundError("Le disque a été débranché ou remplacé")
        file_fd = os.open(video.relative.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)
        try:
            info = os.fstat(file_fd)
            if not stat.S_ISREG(info.st_mode) or info.st_dev != video.device:
                raise FileNotFoundError("Fichier indisponible")
            return os.fdopen(file_fd, "rb")
        except BaseException:
            os.close(file_fd)
            raise
    finally:
        os.close(fd)


class Library:
    def __init__(self, root, detect_usb=True, auto_mount=False):
        self.primary = Source("server", "Dossier du serveur", root.resolve())
        self.detect_usb = detect_usb
        self.auto_mount = auto_mount
        self.seen_devices = set()
        self.external = []
        self.snapshot = ({}, {"videos": [], "disks": []})
        self.refresh_requested = threading.Event()
        self.stopped = threading.Event()

    def discover(self):
        volumes = block_volumes() if self.detect_usb else []
        if volumes is None:
            return self.external
        external = []
        devices = set()
        for volume in volumes:
            device = volume["path"]
            identity = (device, volume.get("uuid"))
            devices.add(identity)
            mounts = [p for p in volume.get("mountpoints") or [] if p and p.startswith("/")]
            if not mounts and self.auto_mount and identity not in self.seen_devices:
                try:
                    subprocess.run(
                        ["udisksctl", "mount", "-b", device, "--options", "ro", "--no-user-interaction"],
                        capture_output=True, timeout=8, check=True,
                    )
                except (OSError, subprocess.SubprocessError):
                    print(f"Montage automatique indisponible pour {device}", flush=True)
            for mount in mounts:
                root = Path(mount).resolve()
                if not any(root.is_relative_to(base) for base in REMOVABLE_MOUNT_ROOTS):
                    continue
                if self.primary.root.is_relative_to(root) or root.is_relative_to(self.primary.root):
                    continue
                label = volume.get("label") or "Disque USB"
                external.append(Source(volume.get("uuid") or device, label, root))
                break
        self.seen_devices = devices
        return external

    def refresh(self):
        sources = [self.primary, *self.external]
        videos = {}
        for source in sources:
            videos.update(scan(source))
        rows = sorted((video.public(key) for key, video in videos.items()), key=lambda row: row["title"].casefold())
        self.snapshot = (videos, {
            "videos": rows,
            "disks": [source.label for source in self.external],
        })

    def run(self):
        ticks = 0
        while not self.stopped.is_set():
            external = self.discover()
            if external != self.external or ticks % 5 == 0 or self.refresh_requested.is_set():
                self.external = external
                self.refresh_requested.clear()
                self.refresh()
            ticks += 1
            self.stopped.wait(5)
