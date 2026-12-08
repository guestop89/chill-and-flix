"""Filename recognition and optional public metadata suggestions."""

import html
import json
import os
import re
import threading
import unicodedata
from difflib import SequenceMatcher
from functools import lru_cache
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen

EPISODE = re.compile(r"\bS(\d{1,2})\s*E(\d{1,3})\b|\b(\d{1,2})x(\d{1,3})\b", re.I)
TAGS = re.compile(r"\b(?:2160p|1080p|720p|480p|4K|Blu\s*Ray|WEB\s*DL|WEBRip|HDRip|DVDRip|x26[45]|HEVC|Multi|VOSTFR)\b", re.I)
YEAR = re.compile(r"(?<!^)\b(?:19|20)\d{2}\b")
LOOKUPS = threading.BoundedSemaphore(3)


def recognize(stem):
    cleaned = re.sub(r"[._]+", " ", stem)
    cleaned = re.sub(r"^\[[^\]]{1,35}\]\s*", "", cleaned)
    episode = EPISODE.search(cleaned)
    tag = TAGS.search(cleaned)
    end = min((match.start() for match in (episode, tag) if match), default=len(cleaned))
    title = cleaned[:end].strip(" ()[]-") or cleaned
    years = list(YEAR.finditer(title))
    year = years[-1] if years and not title[years[-1].end():].strip(" ()[]-") else None
    anime_hint = bool(re.match(r"^\[[^\]]+\]", stem))
    anime_episode = re.search(r"\s-\s(\d{1,3})(?:\s|$)", title) if anime_hint and not episode else None
    if anime_episode:
        title = title[:anime_episode.start()].strip()
    return {
        "name": title[:year.start()].strip(" ()[]-") if year else title,
        "year": year.group() if year else "",
        "episode": f"S{int(episode[1] or episode[3]):02}E{int(episode[2] or episode[4]):02}" if episode else f"E{int(anime_episode[1]):02}" if anime_episode else "",
        "anime_hint": anime_hint,
    }


def normal(value):
    value = unicodedata.normalize("NFKD", value.casefold())
    return " ".join(re.findall(r"[a-z0-9]+", "".join(c for c in value if not unicodedata.combining(c))))


def score(query, names):
    needle = normal(query)
    return max((SequenceMatcher(None, needle, normal(name)).ratio() for name in names if name), default=0)


def fetch(url, params, token=None):
    headers = {"Accept": "application/json", "User-Agent": "ChillAndFlix/1.0"}
    if token:
        headers["Authorization"] = "Bearer " + token
    with urlopen(Request(url + "?" + urlencode(params), headers=headers), timeout=4) as response:
        return json.loads(response.read(1024 * 1024))


def image(url, host):
    if url and urlsplit(url).scheme == "https" and urlsplit(url).hostname == host:
        return url
    return ""


@lru_cache(maxsize=256)
def tmdb(name, year, category, token):
    kind = "movie" if category == "film" else "tv"
    params = {"query": name, "language": "fr-FR", "include_adult": "false"}
    if year:
        params["year" if kind == "movie" else "first_air_date_year"] = year
    results = fetch("https://api.themoviedb.org/3/search/" + kind, params, token).get("results", [])
    ranked = [(score(name, [row.get("title"), row.get("name"), row.get("original_title"), row.get("original_name")]), row) for row in results[:12]]
    match, row = max(ranked, key=lambda result: result[0], default=(0, {}))
    if match < .82:
        return None
    def asset(field, size):
        file = row.get(field) or ""
        return f"https://image.tmdb.org/t/p/{size}{file}" if re.fullmatch(r"/[A-Za-z0-9_.-]+", file) else ""
    return {"title": row.get("title") or row.get("name"), "summary": row.get("overview"),
            "poster": asset("poster_path", "w342"), "backdrop": asset("backdrop_path", "w1280"),
            "provider": "TMDB", "source": f"https://www.themoviedb.org/{kind}/{int(row['id'])}"}


@lru_cache(maxsize=256)
def tvmaze(name, year):
    results = fetch("https://api.tvmaze.com/search/shows", {"q": name})
    ranked = [(score(name, [show.get("name")]), show) for entry in results[:12]
              if (show := entry.get("show")) and (not year or (show.get("premiered") or "").startswith(year))]
    match, show = max(ranked, key=lambda result: result[0], default=(0, {}))
    if match < .86:
        return None
    artwork = show.get("image") or {}
    summary = html.unescape(re.sub(r"<[^>]*>", "", show.get("summary") or ""))
    return {"title": show["name"], "summary": summary,
            "poster": image(artwork.get("medium"), "static.tvmaze.com"), "backdrop": "",
            "provider": "TVmaze", "source": image(show.get("url"), "www.tvmaze.com")}


def suggest(item):
    name, year, category = item["name"], item["year"], item["category"]
    token = os.environ.get("CHILLFLIX_TMDB_TOKEN")
    if not name.strip() or len(name) > 150:
        return None, "Titre non reconnu."
    if not token and category == "film":
        return None, "Le catalogue de films nécessite un jeton TMDB sur le serveur."
    if not LOOKUPS.acquire(blocking=False):
        return None, "L’assistant traite déjà plusieurs demandes. Réessaie."
    try:
        result = tmdb(name, year, category, token) if token else None
        if not result and category != "film":
            result = tvmaze(name, year)
        return result, "" if result else "Aucune correspondance suffisamment proche."
    except (OSError, ValueError, KeyError, TypeError):
        return None, "Le catalogue est indisponible. Réessaie plus tard."
    finally:
        LOOKUPS.release()
