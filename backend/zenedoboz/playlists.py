"""A kijelzőn választható listák beolvasása egy JSON-fájlból."""

import json
import re
from dataclasses import dataclass
from pathlib import Path

_LINK = re.compile(
    r"^(?:spotify:playlist:|https://open\.spotify\.com/(?:intl-[a-z-]+/)?playlist/)"
    r"([A-Za-z0-9]{22})(?:\?.*)?$"
)


@dataclass(frozen=True)
class Playlist:
    name: str
    uri: str
    cover: str | None = None


def to_uri(link: str) -> str:
    match = _LINK.match(link.strip())
    if not match:
        raise ValueError(f"Nem Spotify-lista linkje: {link!r}")
    return f"spotify:playlist:{match[1]}"


def load(path: Path) -> list[Playlist]:
    if not path.exists():
        return []
    entries = json.loads(path.read_text(encoding="utf-8"))
    return [Playlist(e["name"], to_uri(e["link"]), e.get("cover")) for e in entries]
