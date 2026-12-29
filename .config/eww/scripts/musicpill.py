#!/usr/bin/env python3
"""Print the currently playing track as JSON for the Eww music pill.

The payload carries the player state, title/artist/album, a local path to the
album art (downloaded from mpris:artUrl on demand), and lyric lines fetched
from lrclib.net. Everything is cached under ~/.cache/eww-musicpill so a 2s Eww
poll costs nothing but a playerctl call.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import urllib.parse
import urllib.request
from pathlib import Path

CACHE = Path(os.environ.get("XDG_CACHE_HOME", os.path.expanduser("~/.cache"))) / "eww-musicpill"
USER_AGENT = "eww-musicpill/1.0 (personal dotfiles bar)"
LRCLIB = "https://lrclib.net/api"
TIMEOUT = 6


def cache_dir() -> Path:
    CACHE.mkdir(parents=True, exist_ok=True)
    return CACHE


def playerctl(*args: str) -> str:
    try:
        result = subprocess.run(
            ["playerctl", *args], capture_output=True, text=True, timeout=3, check=False
        )
    except (OSError, subprocess.SubprocessError):
        return ""
    return result.stdout.strip() if result.returncode == 0 else ""


def fetch(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
            return response.read()
    except Exception:
        return b""


def fetch_json(url: str, params: dict[str, object]):
    query = urllib.parse.urlencode({k: v for k, v in params.items() if v not in (None, "")})
    body = fetch(f"{url}?{query}")
    if not body:
        return None
    try:
        return json.loads(body)
    except ValueError:
        return None


def sniff_extension(data: bytes) -> str:
    if data.startswith(b"\xff\xd8"):
        return ".jpg"
    if data.startswith(b"\x89PNG"):
        return ".png"
    if data.startswith(b"GIF8"):
        return ".gif"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return ".webp"
    return ".jpg"


def resolve_local_file(url: str) -> str:
    """Turn a file:// URL into a real path, tolerating bad casing.

    mpDris2 reports ~/Music while mpd's music_directory is ~/music, so a plain
    unquote is not enough.
    """
    if not url.startswith("file://"):
        return ""
    path = Path(urllib.parse.unquote(url[len("file://") :]))
    if path.is_file():
        return str(path)

    current = Path("/")
    for part in path.parts[1:]:
        try:
            match = next((c for c in current.iterdir() if c.name.lower() == part.lower()), None)
        except OSError:
            return ""
        if match is None:
            return ""
        current = match
    return str(current) if current.is_file() else ""


COVER_NAMES = ("cover", "folder", "front", "album", "albumart", "artwork")


def embedded_art(path: str) -> str:
    """Extract the cover picture attached to an audio file's tags via ffmpeg."""
    source = Path(path)
    try:
        stat = source.stat()
    except OSError:
        return ""

    key = hashlib.sha1(f"{path}\n{stat.st_mtime_ns}\n{stat.st_size}".encode()).hexdigest()[:16]
    directory = cache_dir()
    for ext in (".jpg", ".png", ".gif", ".webp"):
        cached = directory / f"embed-{key}{ext}"
        if cached.is_file() and cached.stat().st_size > 0:
            return str(cached)

    if not shutil.which("ffmpeg"):
        return ""
    try:
        result = subprocess.run(
            ["ffmpeg", "-v", "error", "-i", path, "-an", "-vcodec", "copy",
             "-f", "image2pipe", "-"],
            capture_output=True,
            timeout=10,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return ""

    data = result.stdout
    if not data:
        return ""
    target = directory / f"embed-{key}{sniff_extension(data)}"
    try:
        target.write_bytes(data)
    except OSError:
        return ""
    return str(target)


def folder_art(path: str) -> str:
    """Fall back to a cover image sitting next to the track."""
    directory = Path(path).parent
    try:
        entries = list(directory.iterdir())
    except OSError:
        return ""

    images = [e for e in entries if e.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp")]
    for entry in images:
        stem = entry.stem.lower()
        if any(stem == name or stem.startswith(name) for name in COVER_NAMES):
            return str(entry)
    return ""


PLACEHOLDER_PNG = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00"
    b"\x00\x00\x1f\x15\xc4\x89\x00\x00\x00\nIDATx\x9cc\x00\x01\x00\x00\x05\x00\x01"
    b"\r\n-\xb4\x00\x00\x00\x00IEND\xaeB`\x82"
)


def placeholder() -> str:
    """A transparent 1x1 PNG so the image widget always has a real path."""
    target = cache_dir() / "placeholder.png"
    if not target.is_file():
        try:
            target.write_bytes(PLACEHOLDER_PNG)
        except OSError:
            return ""
    return str(target)


def local_art(url: str) -> str:
    if not url:
        return ""
    if url.startswith("file://"):
        return resolve_local_file(url)
    if not url.startswith("http"):
        return ""

    digest = hashlib.sha1(url.encode()).hexdigest()[:16]
    directory = cache_dir()
    for ext in (".jpg", ".png", ".gif", ".webp"):
        cached = directory / f"art-{digest}{ext}"
        if cached.is_file() and cached.stat().st_size > 0:
            return str(cached)

    data = fetch(url)
    if not data:
        return ""
    target = directory / f"art-{digest}{sniff_extension(data)}"
    try:
        target.write_bytes(data)
    except OSError:
        return ""
    return str(target)


def split_lyrics(text: str) -> list[dict[str, str]]:
    lines = [line.rstrip() for line in text.splitlines()]
    out: list[dict[str, str]] = []
    for line in lines:
        if line == "" and (not out or out[-1]["text"] == ""):
            continue
        out.append({"text": line})
    while out and out[-1]["text"] == "":
        out.pop()
    return out[:400]


def lyrics_for(artist: str, title: str, album: str, duration: int) -> list[str]:
    if not title:
        return []

    signature = "\n".join(["v2", artist, title, album])
    cached = cache_dir() / f"lyrics-{hashlib.sha1(signature.encode()).hexdigest()[:16]}.json"
    if cached.is_file():
        try:
            return json.loads(cached.read_text())
        except (ValueError, OSError):
            pass

    lines: list[str] = []
    result = fetch_json(
        f"{LRCLIB}/get",
        {
            "artist_name": artist,
            "track_name": title,
            "album_name": album,
            "duration": duration or None,
        },
    )
    if not result and duration:
        result = fetch_json(
            f"{LRCLIB}/get", {"artist_name": artist, "track_name": title}
        )
    if isinstance(result, dict) and result.get("plainLyrics"):
        lines = split_lyrics(result["plainLyrics"])
    if not lines:
        found = fetch_json(
            f"{LRCLIB}/search",
            {"artist_name": artist, "track_name": title, "album_name": album},
        )
        if isinstance(found, list):
            for entry in found:
                if isinstance(entry, dict) and entry.get("plainLyrics"):
                    lines = split_lyrics(entry["plainLyrics"])
                    break

    try:
        cached.write_text(json.dumps(lines))
    except OSError:
        pass
    return lines


def active_player() -> str:
    """Prefer a playing player, fall back to the first one MPRIS exposes."""
    names = [name.strip() for name in playerctl("-l").splitlines() if name.strip()]
    for name in names:
        if playerctl("--player", name, "status") == "Playing":
            return name
    return names[0] if names else ""


def current_track() -> dict[str, object] | None:
    player = active_player()
    if not player:
        return None
    fmt = (
        "{{status}}\x1f{{artist}}\x1f{{title}}\x1f{{album}}\x1f{{mpris:artUrl}}"
        "\x1f{{mpris:length}}\x1f{{xesam:url}}"
    )
    raw = playerctl("--player", player, "metadata", "--format", fmt)
    if not raw:
        return None
    fields = raw.split("\x1f")
    fields += [""] * (7 - len(fields))
    status, artist, title, album, art_url, length, track_url = (f.strip() for f in fields[:7])
    if not title and not artist:
        # Some players (mpDris2 on files without tags) only expose the file URL.
        track_file = resolve_local_file(track_url)
        if not track_file:
            return None
        title = Path(track_file).stem

    duration = 0
    try:
        duration = round(int(length) / 1_000_000)
    except ValueError:
        pass

    art = local_art(art_url)
    if not art:
        track_file = resolve_local_file(track_url)
        if track_file:
            art = embedded_art(track_file) or folder_art(track_file)
    art = art or placeholder()

    lines = lyrics_for(artist, title, album, duration)
    return {
        "state": status or "Playing",
        "title": title or "Unknown title",
        "artist": artist or "Unknown artist",
        "album": album,
        "art": art,
        "lyrics": lines or [{"text": "No lyrics found"}],
    }


def fmt_time(seconds: float) -> str:
    total = max(0, int(seconds))
    return f"{total // 60}:{total % 60:02d}"


def progress() -> dict[str, object]:
    """Status and position for the pill's progress bar and timer."""
    player = active_player()
    if not player:
        return {"state": "", "position": "0:00", "duration": "0:00", "percent": 0}

    raw = playerctl(
        "--player",
        player,
        "metadata",
        "--format",
        "{{status}}\x1f{{mpris:length}}",
    )
    if not raw:
        return {"state": "", "position": "0:00", "duration": "0:00", "percent": 0}

    fields = raw.split("\x1f") + ["", ""]
    status = fields[0].strip()
    try:
        duration = int(fields[1].strip()) / 1_000_000
    except ValueError:
        duration = 0.0
    try:
        position = float(playerctl("--player", player, "position") or 0)
    except ValueError:
        position = 0.0

    fraction = min(1.0, position / duration) if duration > 0 else 0.0
    return {
        "state": status,
        "position": fmt_time(position),
        "duration": fmt_time(duration) if duration else "0:00",
        "percent": round(fraction * 100, 2),
    }


def run_action(action: str) -> None:
    player = active_player()
    if not player:
        return
    if action in ("play-pause", "toggle"):
        playerctl("--player", player, "play-pause")
    elif action in ("next", "previous", "prev"):
        playerctl("--player", player, "next" if action == "next" else "previous")


def detach(script: str) -> None:
    """Run a helper without waiting; the poll path must never call eww itself."""
    try:
        subprocess.Popen(
            ["/bin/sh", str(Path(__file__).with_name(script))],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
    except OSError:
        pass


def refit_pill() -> None:
    detach("musicpill_refit.sh")


def toggle_lyrics() -> None:
    detach("musicpill_lyrics.sh")


def main() -> None:
    args = sys.argv[1:]

    if "--progress" in args:
        print(json.dumps(progress()))
        return
    if "--action" in args:
        index = args.index("--action")
        if index + 1 < len(args):
            run_action(args[index + 1])
        return
    if "--toggle-lyrics" in args:
        toggle_lyrics()
        return

    track = current_track() or {
        "state": "",
        "title": "Nothing playing",
        "artist": "",
        "album": "",
        "art": placeholder(),
        "lyrics": [],
    }
    print(json.dumps(track))

    # Content width follows the track, so refit the window when it changes.
    signature = "\n".join(
        str(track[key]) for key in ("title", "artist", "album", "art", "lyrics")
    )
    marker = cache_dir() / "last-fit"
    try:
        previous = marker.read_text()
    except OSError:
        previous = ""
    if previous != signature:
        try:
            marker.write_text(signature)
        except OSError:
            pass
        refit_pill()


if __name__ == "__main__":
    main()
