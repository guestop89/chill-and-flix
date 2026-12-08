"""Auxiliary files and uploads for the private video library."""

import os
import shutil
import subprocess
import threading
import tempfile
from dataclasses import replace
from functools import lru_cache
from pathlib import Path
from xml.etree import ElementTree

from library import VIDEO, open_video

FOLDERS = {"film": "Films", "series": "Séries", "anime": "Animés"}
ART = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".webp": "image/webp"}
FRAME_SLOTS = threading.BoundedSemaphore(2)
MAX_UPLOAD = 32 * 1024 ** 3


def sidecar(video, kind):
    if kind == "nfo":
        names = (video.relative.stem + ".nfo", "tvshow.nfo" if video.public("")["category"] != "film" else "movie.nfo")
    else:
        short = "poster" if kind == "poster" else "fanart"
        names = tuple(name + suffix for name in (video.relative.stem + "-" + short, short) for suffix in ART)
        if kind == "poster":
            names += tuple(video.relative.stem + suffix for suffix in ART)
    for name in names:
        candidate = replace(video, relative=video.relative.with_name(name))
        try:
            stream = open_video(candidate)
        except OSError:
            continue
        return stream, candidate.relative.suffix
    return None, ""


def local_info(video, key):
    result = {}
    stream, _ = sidecar(video, "nfo")
    if stream is not None:
        with stream:
            try:
                contents = stream.read(64 * 1024)
                if b"<!DOCTYPE" not in contents.upper() and b"<!ENTITY" not in contents.upper():
                    info = ElementTree.fromstring(contents)
                    result = {field: value for field, name in (("title", "title"), ("summary", "plot"))
                              if (value := (info.findtext(name) or "").strip())}
            except (ElementTree.ParseError, OSError):
                pass
    for kind in ("poster", "backdrop"):
        stream, _ = sidecar(video, kind)
        if stream is not None:
            stream.close()
            result[kind] = f"/art/{key}/{kind}"
    return result


def validate_upload(name, category, size, root):
    if not name or name.startswith(".") or any(c in name for c in "/\\") or any(ord(c) < 32 for c in name):
        raise ValueError("Nom de fichier invalide.")
    if len(name.encode()) > 230 or Path(name).suffix.casefold() not in VIDEO:
        raise ValueError("Format vidéo ou nom de fichier non pris en charge.")
    if category not in FOLDERS or not 0 < size <= MAX_UPLOAD:
        raise ValueError("Catégorie ou taille de fichier invalide (maximum : 32 Gio).")
    if shutil.disk_usage(root).free < size + 64 * 1024 ** 2:
        raise ValueError("Espace insuffisant sur le disque du serveur.")


def save_upload(root, name, category, size, source):
    folder = root / FOLDERS[category]
    folder.mkdir(exist_ok=True)
    if folder.is_symlink():
        raise OSError("Le dossier de destination doit appartenir à la bibliothèque.")
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(prefix=".upload-", dir=folder, delete=False) as output:
            temporary = Path(output.name)
            remaining = size
            while remaining:
                block = source.read(min(remaining, 1024 * 1024))
                if not block:
                    raise OSError("Transfert interrompu.")
                output.write(block)
                remaining -= len(block)
        os.link(temporary, folder / name)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


@lru_cache(maxsize=96)
def extract_frame(video, stamp):
    """Decode a real frame without saving a copy of the video."""
    if not FRAME_SLOTS.acquire(timeout=2):
        raise TimeoutError("Aperçus en cours")
    try:
        with open_video(video) as stream:
            fd = stream.fileno()
            result = subprocess.run(
                ["ffmpeg", "-nostdin", "-v", "error", "-protocol_whitelist", "file,pipe",
                 "-threads", "1", "-ss", "2", "-i", f"/proc/self/fd/{fd}",
                 "-frames:v", "1", "-an", "-sn", "-vf", "scale=480:-2",
                 "-threads", "1", "-f", "image2pipe", "-vcodec", "mjpeg", "-q:v", "5", "-"],
                pass_fds=(fd,), capture_output=True, check=True, timeout=8,
            )
        return result.stdout
    except (OSError, subprocess.SubprocessError):
        return b""
    finally:
        FRAME_SLOTS.release()
