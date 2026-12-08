"""Serve a selected video library to browsers on a trusted local network."""

import argparse
import base64
import hmac
import json
import mimetypes
import os
import re
import shutil
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from library import Library, VIDEO, open_video
from library_extras import ART, extract_frame, local_info, save_upload, sidecar, validate_upload
from metadata import recognize, suggest
from profiles import Profiles

WEB = Path(__file__).with_name("web")
STATIC = {"/": "index.html", "/app.js": "app.js", "/style.css": "style.css", "/logo.svg": "logo.svg",
          "/tmdb-logo.svg": "tmdb-logo.svg", "/profiles.js": "profiles.js"}
STATIC.update({f"/avatars/{name}.webp": f"avatars/{name}.webp" for name in ("general", "momotaro", "bunny")})
STATIC.update({f"/backdrops/{name}.svg": f"backdrops/{name}.svg"
               for name in ("cwute", "velours", "minuit", "papier", "beige", "neon")})


def byte_range(header, size):
    match = re.fullmatch(r"bytes=([0-9]{0,20})-([0-9]{0,20})", header)
    if not match or not size:
        raise ValueError("Invalid range")
    left, right = match.groups()
    if left:
        start, end = int(left), min(int(right), size - 1) if right else size - 1
    elif right and int(right):
        start, end = max(0, size - int(right)), size - 1
    else:
        raise ValueError("Invalid range")
    if start > end:
        raise ValueError("Invalid range")
    return start, end


class LibraryServer(ThreadingHTTPServer):
    def __init__(self, address, root, password, detect_usb=True, auto_mount=False, state_dir=None):
        super().__init__(address, LibraryHandler)
        state = state_dir or root
        state.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.profiles = Profiles(state / ".chillflix-profiles.sqlite3")
        self.library = Library(root, detect_usb, auto_mount)
        self.upload_lock = threading.Lock()
        self.library.refresh()
        self.scanner = threading.Thread(target=self.library.run, daemon=True)
        self.scanner.start()
        self.authorization = (
            b"Basic " + base64.b64encode(f"chillflix:{password}".encode()) if password else None
        )


    def server_close(self):
        self.library.stopped.set()
        super().server_close()


class LibraryHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        try:
            self.serve(send_body=True)
        except (BrokenPipeError, ConnectionResetError, TimeoutError):
            pass

    def do_HEAD(self):
        self.serve(send_body=False)

    def respond(self, data, content_type, send_body, status=200):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", "default-src 'self'; media-src 'self' blob:; img-src 'self' https://image.tmdb.org https://static.tvmaze.com; frame-ancestors 'none'; base-uri 'none'")
        self.end_headers()
        if send_body:
            self.wfile.write(data)

    def authorized(self):
        expected = self.server.authorization
        supplied = self.headers.get("Authorization", "").encode()
        if expected and not hmac.compare_digest(expected, supplied):
            self.send_response(401)
            self.send_header("WWW-Authenticate", 'Basic realm="Chill & Flix"')
            self.send_header("Content-Length", "0")
            self.end_headers()
            return False
        return True

    def serve(self, send_body):
        if not self.authorized():
            return
        route = urlsplit(self.path).path
        if route in STATIC:
            path = WEB / STATIC[route]
            self.respond(path.read_bytes(), mimetypes.guess_type(path)[0], send_body)
        elif route == "/api/catalog":
            if urlsplit(self.path).query == "refresh=1":
                self.server.library.refresh_requested.set()
            payload = self.server.library.snapshot[1]
            self.respond(json.dumps(payload, ensure_ascii=False).encode(), "application/json; charset=utf-8", send_body)
        elif route == "/api/profiles":
            self.json_response(self.server.profiles.list(), send_body)
        elif route == "/api/stats":
            params = parse_qs(urlsplit(self.path).query)
            try:
                payload = self.server.profiles.stats(params.get("profile", [""])[0], params.get("period", ["week"])[0])
            except ValueError as exc:
                self.json_response({"error": str(exc)}, send_body, status=400)
            else:
                self.json_response(payload, send_body)
        elif route == "/api/settings":
            self.json_response({"tmdb": bool(os.environ.get("CHILLFLIX_TMDB_TOKEN"))}, send_body)
        elif route.startswith("/api/details/"):
            key = route.removeprefix("/api/details/")
            video = self.server.library.snapshot[0].get(key)
            if video is None:
                self.send_error(404)
                return
            details = local_info(video, key)
            message = ""
            if urlsplit(self.path).query == "online=1" and any(not details.get(field) for field in ("summary", "poster", "backdrop")):
                suggestion, message = suggest(video.public(key))
                if suggestion:
                    details = {**suggestion, **details}
            details.setdefault("backdrop", f"/art/{key}/frame")
            self.json_response({"details": details, "message": message}, send_body)
        elif route.startswith("/art/"):
            _, _, key, kind = route.split("/", 3) if route.count("/") == 3 else ("", "", "", "")
            video = self.server.library.snapshot[0].get(key)
            if video is None or kind not in {"poster", "backdrop", "frame"}:
                self.send_error(404)
                return
            if kind == "frame":
                try:
                    with open_video(video) as video_file:
                        metadata = os.fstat(video_file.fileno())
                    data = extract_frame(video, (metadata.st_ino, metadata.st_mtime_ns, metadata.st_size))
                except OSError:
                    data = b""
                if data:
                    self.respond(data, "image/jpeg", send_body)
                else:
                    self.send_error(404)
                return
            stream, suffix = sidecar(video, kind)
            if stream is None:
                self.send_error(404)
                return
            with stream:
                self.serve_video(stream, ART[suffix], send_body)
        elif route.startswith("/media/"):
            video = self.server.library.snapshot[0].get(route.removeprefix("/media/"))
            if video is None:
                self.send_error(404)
                return
            try:
                stream = open_video(video)
            except OSError:
                self.send_error(404)
                return
            with stream:
                self.serve_video(stream, VIDEO[video.relative.suffix.lower()], send_body)
        else:
            self.send_error(404)

    def json_response(self, data, send_body=True, status=200):
        self.respond(json.dumps(data, ensure_ascii=False).encode(), "application/json; charset=utf-8", send_body, status)

    def do_POST(self):
        self.close_connection = True
        if not self.authorized():
            return
        request = urlsplit(self.path)
        if request.path in {"/api/profiles", "/api/watch"}:
            self.handle_profile_write(request.path)
            return
        if request.path != "/api/upload" or self.headers.get("X-ChillFlix-Upload") != "1":
            self.send_error(404)
            return
        values = parse_qs(request.query)
        name = values.get("name", [""])[0]
        category = values.get("category", [""])[0]
        if category == "auto":
            identity = recognize(Path(name).stem)
            category = "anime" if identity["episode"] and identity["anime_hint"] else "series" if identity["episode"] else "film"
        root = self.server.library.primary.root
        try:
            size = int(self.headers.get("Content-Length", "0"))
            validate_upload(name, category, size, root)
        except (ValueError, OSError) as exc:
            self.json_response({"error": str(exc)}, status=400)
            return
        if not self.server.upload_lock.acquire(blocking=False):
            self.json_response({"error": "Un transfert est déjà en cours."}, status=409)
            return
        try:
            self.connection.settimeout(90)
            save_upload(root, name, category, size, self.rfile)
            self.server.library.refresh_requested.set()
            self.json_response({"name": name}, status=201)
        except FileExistsError:
            self.json_response({"error": "Un fichier de ce nom existe déjà."}, status=409)
        except (BrokenPipeError, ConnectionResetError):
            pass
        except OSError:
            self.json_response({"error": "Le serveur n’a pas pu enregistrer la vidéo."}, status=500)
        finally:
            self.server.upload_lock.release()

    def handle_profile_write(self, route):
        try:
            if self.headers.get("X-ChillFlix-Profile") != "1":
                self.send_error(403)
                return
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 4096:
                raise ValueError("Données invalides.")
            self.connection.settimeout(8)
            data = json.loads(self.rfile.read(size))
            if not isinstance(data, dict):
                raise ValueError("Données invalides.")
            if route == "/api/profiles":
                self.json_response(self.server.profiles.create(data), status=201)
                return
            for key, length in (("profile", 32), ("event", 32), ("video", 64)):
                value = data.get(key)
                if not isinstance(value, str) or not re.fullmatch(rf"[0-9a-f]{{{length}}}", value):
                    raise ValueError("Identifiant invalide.")
            if data["video"] not in self.server.library.snapshot[0]:
                raise ValueError("Vidéo introuvable.")
            self.server.profiles.watch(data)
            self.json_response({"ok": True})
        except (ValueError, UnicodeError) as exc:
            self.json_response({"error": str(exc)}, status=400)
        except (BrokenPipeError, ConnectionResetError, TimeoutError):
            pass

    def serve_video(self, stream, content_type, send_body):
        size = os.fstat(stream.fileno()).st_size
        requested = self.headers.get("Range")
        if requested:
            try:
                start, end = byte_range(requested, size)
            except ValueError:
                self.send_response(416)
                self.send_header("Content-Range", f"bytes */{size}")
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            self.send_response(206)
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        else:
            start, end = 0, size - 1
            self.send_response(200)
        remaining = end - start + 1
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(remaining))
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Cache-Control", "private, no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        if send_body and requested:
            stream.seek(start)
            while remaining:
                chunk = stream.read(min(remaining, 256 * 1024))
                if not chunk:
                    break
                self.wfile.write(chunk)
                remaining -= len(chunk)
        elif send_body:
            shutil.copyfileobj(stream, self.wfile, length=256 * 1024)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--media", type=Path, required=True, help="dossier vidéo à partager")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--no-usb", action="store_true", help="désactiver la détection USB")
    parser.add_argument("--auto-mount", action="store_true", help="tenter le montage USB en lecture seule avec UDisks")
    parser.add_argument("--state-dir", type=Path, help="dossier inscriptible des profils et statistiques")
    args = parser.parse_args()
    password = os.environ.get("CHILLFLIX_PASSWORD")
    if not args.media.is_dir():
        parser.error("le dossier vidéo doit exister")
    if args.host != "127.0.0.1" and not password:
        parser.error("définis CHILLFLIX_PASSWORD pour autoriser l’accès réseau")
    with LibraryServer((args.host, args.port), args.media, password, not args.no_usb, args.auto_mount, args.state_dir) as server:
        print(f"Chill & Flix sur http://{args.host}:{args.port}", flush=True)
        server.serve_forever()


if __name__ == "__main__":
    main()
