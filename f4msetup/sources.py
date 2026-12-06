"""Where update information and downloads come from: Nexus Mods' public API and GitHub releases.

Neither needs a login or an API key. Nexus only tells us what the newest file is: downloading from Nexus needs
the user's own logged-in browser. GitHub release files can be downloaded directly.
"""

from __future__ import annotations

import hashlib
import json
import re
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Iterable, Optional

from . import NEXUS_GAME_DOMAIN, NEXUS_GAME_ID, USER_AGENT

NEXUS_API = "https://api.nexusmods.com/v2/graphql"
GITHUB_API = "https://api.github.com"
TIMEOUT = 25


class SourceError(Exception):
    pass


@dataclass(frozen=True)
class NexusFile:
    name: str
    version: str
    category: str            # MAIN, OPTIONAL, OLD_VERSION, ARCHIVED, ...
    date: int                # upload time, Unix seconds
    file_id: int
    size: Optional[int]


@dataclass(frozen=True)
class GithubAsset:
    name: str
    url: str
    size: int
    sha256: Optional[str]


@dataclass(frozen=True)
class GithubRelease:
    repo: str
    tag: str
    version: str
    notes: str
    page: str
    published: str
    assets: tuple = field(default_factory=tuple)


def nexus_files_url(mod_id: int) -> str:
    return f"https://www.nexusmods.com/{NEXUS_GAME_DOMAIN}/mods/{mod_id}?tab=files"


def _request(url: str, data: Optional[bytes] = None, headers: Optional[dict] = None):
    h = {"User-Agent": USER_AGENT}
    h.update(headers or {})
    return urllib.request.urlopen(urllib.request.Request(url, data=data, headers=h), timeout=TIMEOUT)


def _explain(e: Exception) -> str:
    if isinstance(e, urllib.error.HTTPError):
        if e.code in (403, 429) and "github" in (e.url or ""):
            return "GitHub's hourly limit for anonymous requests is used up; try again later"
        return f"HTTP {e.code} {e.reason}"
    if isinstance(e, urllib.error.URLError):
        return f"no connection ({e.reason})"
    return str(e) or type(e).__name__


def fetch_nexus(mod_ids: Iterable[int]) -> dict[int, list[NexusFile]]:
    """Every file of each mod, in one request. Raises SourceError."""
    ids = sorted(set(mod_ids))
    fields = "name version category date fileId sizeInBytes"
    query = "{ " + " ".join(f"m{i}: modFiles(modId: {i}, gameId: {NEXUS_GAME_ID}) {{ {fields} }}" for i in ids) + " }"
    try:
        with _request(NEXUS_API, json.dumps({"query": query}).encode(), {"Content-Type": "application/json"}) as r:
            body = json.load(r)
    except Exception as e:
        raise SourceError(f"Nexus Mods: {_explain(e)}")
    if body.get("errors") or not isinstance(body.get("data"), dict):
        msg = "; ".join(str(x.get("message")) for x in body.get("errors") or []) or "unexpected answer"
        raise SourceError(f"Nexus Mods: {msg}")
    out: dict[int, list[NexusFile]] = {}
    for i in ids:
        files = []
        for f in body["data"].get(f"m{i}") or []:
            try:
                size = f.get("sizeInBytes")
                files.append(NexusFile(str(f["name"]), str(f["version"] or ""), str(f["category"]), int(f["date"]),
                                       int(f["fileId"]), int(size) if size else None))
            except (KeyError, TypeError, ValueError):
                continue
        out[i] = files
    return out


def fetch_github_latest(repo: str) -> GithubRelease:
    """The newest full release (GitHub leaves out drafts and pre-releases). Raises SourceError."""
    try:
        with _request(f"{GITHUB_API}/repos/{repo}/releases/latest", headers={"Accept": "application/vnd.github+json"}) as r:
            d = json.load(r)
    except Exception as e:
        raise SourceError(f"GitHub ({repo}): {_explain(e)}")
    assets = []
    for a in d.get("assets") or []:
        digest = a.get("digest") or ""
        assets.append(GithubAsset(a.get("name", ""), a.get("browser_download_url", ""), int(a.get("size") or 0),
                                  digest[7:].lower() if digest.startswith("sha256:") else None))
    tag = d.get("tag_name") or ""
    return GithubRelease(repo, tag, re.sub(r"^[vV]", "", tag), (d.get("body") or "").strip(),
                         d.get("html_url") or f"https://github.com/{repo}/releases",
                         (d.get("published_at") or "")[:10], tuple(assets))


def sha256_of(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def download(asset: GithubAsset, dest_dir: Path, progress: Optional[Callable[[int, int], None]] = None) -> Path:
    """Downloads a release file into dest_dir and checks its size and SHA-256. Raises SourceError."""
    if not asset.url.startswith("https://github.com/"):
        raise SourceError(f"Refusing to download from {asset.url}")
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / re.sub(r"[^\w.\-]+", "_", asset.name)
    part = dest.with_name(dest.name + ".part")
    try:
        with _request(asset.url) as r, open(part, "wb") as f:
            total = int(r.headers.get("Content-Length") or asset.size or 0)
            done = 0
            while True:
                chunk = r.read(1 << 16)
                if not chunk:
                    break
                f.write(chunk)
                done += len(chunk)
                if progress:
                    progress(done, total)
    except Exception as e:
        part.unlink(missing_ok=True)
        raise SourceError(f"Download of {asset.name} failed: {_explain(e)}")
    if asset.size and part.stat().st_size != asset.size:
        part.unlink(missing_ok=True)
        raise SourceError(f"{asset.name}: the download is incomplete")
    if asset.sha256:
        got = sha256_of(part)
        if got != asset.sha256:
            part.unlink(missing_ok=True)
            raise SourceError(f"{asset.name}: checksum mismatch (expected {asset.sha256[:12]}…, got {got[:12]}…). Not installed.")
    part.replace(dest)
    return dest
