"""Photos of real things, with a licence that lets a reel use them.

The motion engine builds 3D objects out of photos (a GPU, a house, a skyline),
and a real photo of the thing reads far better than a drawn one. This module
finds them on Wikimedia Commons -- the one large source where every file
carries its licence -- and keeps only files a post may use with credit:
public domain, CC0, CC BY and CC BY-SA. Anything non-commercial or
no-derivatives is skipped, because a reel is a derivative and the account is
commercial.

Every photo kept is written next to a ``credits`` entry (title, author,
licence, source page) that the post caption carries. Nothing is used without
it.
"""

from __future__ import annotations

import json
import re
import urllib.parse
from dataclasses import asdict, dataclass
from pathlib import Path

from .voice import Http, VoiceError

API = "https://commons.wikimedia.org/w/api.php"
#: A generic client name, as Wikimedia asks of automated clients. Nothing
#: about the user goes in it.
USER_AGENT = "ReelForge-studio/1.0 (automated reel builder; photo search)"
WIDTH = 1280
FREE = re.compile(r"^(public domain|pd\b|cc0|cc[- ]?by(?:[- ]sa)?(?:[- ]\d|\s*$))", re.I)
NOT_FREE = re.compile(r"\b(nc|nd|non-?commercial|no ?deriv)", re.I)
IMAGE_TYPES = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp"}


class PhotoError(RuntimeError):
    pass


@dataclass
class Credit:
    query: str
    file: str
    title: str
    author: str
    licence: str
    page: str

    def line(self) -> str:
        return f"{self.title} by {self.author or 'unknown'} ({self.licence}), {self.page}"


def _strip_html(text: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", text or "")).strip()


def usable(licence: str) -> bool:
    licence = (licence or "").strip()
    return bool(licence) and not NOT_FREE.search(licence) and bool(FREE.search(licence))


def search(query: str, *, http: Http | None = None, limit: int = 8) -> list[dict]:
    """Candidate files for ``query``: url, mime, licence, author, page."""
    http = http or Http(timeout=30)
    params = {"action": "query", "format": "json", "generator": "search",
              "gsrsearch": f"filetype:bitmap {query}", "gsrnamespace": "6",
              "gsrlimit": str(limit), "prop": "imageinfo",
              "iiprop": "url|mime|extmetadata", "iiurlwidth": str(WIDTH)}
    status, raw = http.request("GET", f"{API}?{urllib.parse.urlencode(params)}",
                               headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    if status >= 400:
        raise PhotoError(f"Wikimedia Commons answered {status} for {query!r}")
    pages = (json.loads(raw).get("query") or {}).get("pages") or {}
    found = []
    for page in sorted(pages.values(), key=lambda p: p.get("index", 0)):
        info = (page.get("imageinfo") or [{}])[0]
        meta = info.get("extmetadata") or {}
        found.append({
            "title": page.get("title", "").removeprefix("File:"),
            "url": info.get("thumburl") or info.get("url"),
            "mime": info.get("mime", ""),
            "licence": _strip_html((meta.get("LicenseShortName") or {}).get("value", "")),
            "author": _strip_html((meta.get("Artist") or {}).get("value", "")),
            "page": info.get("descriptionurl", ""),
        })
    return found


def fetch(query: str, dst_dir: Path, *, http: Http | None = None, stem: str = "") -> tuple[Path, Credit] | None:
    """Download the first freely licensed photo for ``query``; None when there is none."""
    http = http or Http(timeout=60)
    for cand in search(query, http=http):
        ext = IMAGE_TYPES.get(cand["mime"])
        if not ext or not cand["url"] or not usable(cand["licence"]):
            continue
        status, raw = http.request("GET", cand["url"], headers={"User-Agent": USER_AGENT})
        if status >= 400 or len(raw) < 2048:
            continue
        dst_dir.mkdir(parents=True, exist_ok=True)
        slug = stem or re.sub(r"[^a-z0-9]+", "-", query.lower()).strip("-")[:40] or "photo"
        path = dst_dir / f"{slug}{ext}"
        path.write_bytes(raw)
        return path, Credit(query=query, file=path.name, title=cand["title"],
                            author=cand["author"], licence=cand["licence"], page=cand["page"])
    return None


def fetch_all(queries: list[str], dst_dir: Path, *, http: Http | None = None) -> tuple[list[Path], list[Credit], list[str]]:
    """Every query that found a usable photo, the credits, and notes on the rest."""
    paths, credits, notes = [], [], []
    for i, q in enumerate(queries):
        try:
            got = fetch(q, dst_dir, http=http, stem=f"photo-{i}")
        except (PhotoError, VoiceError, json.JSONDecodeError, OSError) as exc:
            # A photo is never worth a failed reel: the object is drawn instead.
            notes.append(f"photo {q!r}: {exc}; drawn instead")
            continue
        if got is None:
            notes.append(f"photo {q!r}: no freely licensed photo found; drawn instead")
            continue
        paths.append(got[0])
        credits.append(got[1])
    return paths, credits, notes


def credits_text(credits: list[Credit]) -> str:
    if not credits:
        return ""
    return "Photos: " + "; ".join(c.line() for c in credits)


def save_credits(credits: list[Credit], path: Path) -> Path:
    path.write_text(json.dumps([asdict(c) for c in credits], indent=2), encoding="utf-8")
    return path
