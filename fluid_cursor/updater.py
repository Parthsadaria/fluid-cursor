"""Lightweight stdlib-only GitHub Releases update checker."""

from __future__ import annotations

from dataclasses import dataclass
import json
import re
import threading
import urllib.error
import urllib.request
import webbrowser

from . import __version__

GITHUB_REPO = "Parthsadaria/fluid-cursor"
LATEST_API_URL = f"https://api.github.com/repos/{GITHUB_REPO}/releases/latest"
LATEST_RELEASE_PAGE = f"https://github.com/{GITHUB_REPO}/releases/latest"


@dataclass
class UpdateInfo:
    current_version: str = __version__
    latest_version: str = ""
    has_update: bool = False
    release_url: str = LATEST_RELEASE_PAGE
    download_url: str = LATEST_RELEASE_PAGE
    asset_name: str = ""
    asset_size_bytes: int = 0
    published_at: str = ""
    notes: str = ""
    error: str = ""


def parse_version(ver: str) -> tuple[int, ...]:
    cleaned = (ver or "").strip().lstrip("vV")
    nums = [int(n) for n in re.findall(r"\d+", cleaned.split("-")[0])]
    return tuple(nums) if nums else (0,)


def is_newer_version(latest: str, current: str) -> bool:
    lv = parse_version(latest)
    cv = parse_version(current)
    max_len = max(len(lv), len(cv))
    lv = lv + (0,) * (max_len - len(lv))
    cv = cv + (0,) * (max_len - len(cv))
    return lv > cv


def format_bytes(num_bytes: int) -> str:
    if num_bytes <= 0:
        return ""
    mb = num_bytes / (1024.0 * 1024.0)
    if mb >= 1.0:
        return f"{mb:.1f} MB"
    return f"{num_bytes / 1024.0:.0f} KB"


def _summarize_notes(body: str) -> str:
    lines: list[str] = []
    for raw in (body or "").splitlines():
        s = raw.strip()
        if not s or s.startswith("#"):
            continue
        s = re.sub(r"\*\*([^*]+)\*\*", r"\1", s)
        s = re.sub(r"`([^`]+)`", r"\1", s)
        lines.append(s)
        if len(lines) >= 6:
            break
    return "\n".join(lines)


def fetch_latest_release(
    current_version: str = __version__, timeout: float = 5.0
) -> UpdateInfo:
    info = UpdateInfo(current_version=current_version)
    req = urllib.request.Request(
        LATEST_API_URL,
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": f"FluidCursor/{current_version}",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        if exc.code == 403:
            info.error = "Rate limited by GitHub. Try again later."
        elif exc.code == 404:
            info.error = "No published releases found yet."
        else:
            info.error = f"Could not reach GitHub ({exc.code})."
        return info
    except (urllib.error.URLError, TimeoutError, OSError):
        info.error = "No internet connection."
        return info
    except Exception:
        info.error = "Could not read release info."
        return info

    tag = str(data.get("tag_name") or "").strip()
    if not tag:
        info.error = "Release version missing."
        return info

    info.latest_version = tag.lstrip("vV")
    info.has_update = is_newer_version(info.latest_version, current_version)
    info.release_url = str(data.get("html_url") or LATEST_RELEASE_PAGE)
    info.download_url = info.release_url
    info.published_at = str(data.get("published_at") or "")[:10]
    info.notes = _summarize_notes(str(data.get("body") or ""))

    assets = data.get("assets") or []
    for asset in assets:
        name = str(asset.get("name") or "")
        if name.lower().endswith(".zip"):
            info.asset_name = name
            info.asset_size_bytes = int(asset.get("size") or 0)
            info.download_url = str(asset.get("browser_download_url") or info.release_url)
            break

    return info


def check_updates_async(
    on_result, current_version: str = __version__, timeout: float = 5.0
) -> None:
    def _worker() -> None:
        result = fetch_latest_release(current_version=current_version, timeout=timeout)
        try:
            on_result(result)
        except Exception:
            pass

    threading.Thread(target=_worker, daemon=True).start()


def open_url(url: str) -> bool:
    try:
        return bool(webbrowser.open(url))
    except Exception:
        return False
