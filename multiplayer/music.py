"""Local audio catalog; tracks never need to be part of the source repository."""

import math
import os
from functools import lru_cache
from pathlib import Path
from urllib.parse import quote

import mutagen

MUSIC_DIR = Path(os.environ.get("MUSIC_DIR", Path(__file__).resolve().parents[1] / "music"))
AUDIO_TYPES = {".mp3": "audio/mpeg", ".ogg": "audio/ogg", ".opus": "audio/ogg",
               ".wav": "audio/wav", ".m4a": "audio/mp4", ".flac": "audio/flac"}


def track_path(name: str) -> Path | None:
    if not name or Path(name).name != name or "/" in name or "\\" in name:
        return None
    path = MUSIC_DIR / name
    try:
        if path.suffix.lower() not in AUDIO_TYPES or path.is_symlink() or not path.is_file():
            return None
        return path
    except OSError:
        return None


@lru_cache(maxsize=256)
def _duration(path: str, modified: int, size: int) -> float | None:
    # The stat fields invalidate cached metadata when a file is replaced.
    try:
        audio = mutagen.File(path)
        length = float(audio.info.length) if audio is not None else 0.0
        return length if math.isfinite(length) and length > 0 else None
    except (OSError, mutagen.MutagenError, ValueError, AttributeError):
        return None


def catalog() -> list[dict]:
    try:
        names = sorted((p.name for p in MUSIC_DIR.iterdir()), key=lambda name: (name.casefold(), name))
    except OSError:
        return []
    tracks = []
    for name in names:
        path = track_path(name)
        if path is None:
            continue
        try:
            stat = path.stat()
        except OSError:
            continue
        duration = _duration(str(path), stat.st_mtime_ns, stat.st_size)
        if duration is not None:
            tracks.append({"name": name, "url": "/audio/" + quote(name, safe=""),
                           "duration": duration, "type": AUDIO_TYPES[path.suffix.lower()]})
    return tracks
