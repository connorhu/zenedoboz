"""Tartós beállítások egy kis SQLite-fájlban."""

import json
import sqlite3
from enum import StrEnum
from pathlib import Path


class ListEnd(StrEnum):
    STOP = "stop"
    SIMILAR = "similar"


class Settings:
    def __init__(self, path: Path | str) -> None:
        self._db = sqlite3.connect(path, check_same_thread=False)
        with self._db:
            self._db.execute(
                "CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL)"
            )

    def close(self) -> None:
        self._db.close()

    def _get(self, key: str, default):
        row = self._db.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
        return json.loads(row[0]) if row else default

    def _set(self, key: str, value) -> None:
        with self._db:
            self._db.execute(
                "INSERT INTO settings VALUES (?, ?)"
                " ON CONFLICT (key) DO UPDATE SET value = excluded.value",
                (key, json.dumps(value)),
            )

    @property
    def list_end(self) -> ListEnd:
        return ListEnd(self._get("list_end", ListEnd.STOP))

    @list_end.setter
    def list_end(self, value: ListEnd) -> None:
        self._set("list_end", value)

    @property
    def max_volume(self) -> int:
        return self._get("max_volume", 80)

    @max_volume.setter
    def max_volume(self, value: int) -> None:
        if not 0 <= value <= 100:
            raise ValueError("A hangerő 0 és 100 közötti szám.")
        self._set("max_volume", value)
