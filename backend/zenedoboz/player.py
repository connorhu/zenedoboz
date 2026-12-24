"""Lejátszási állapot és a Zenedoboz saját szabályai (lista vége, hangerőkorlát)."""

from collections.abc import Awaitable, Callable
from typing import Protocol

from .settings import ListEnd, Settings


class Sender(Protocol):
    async def send(self, command: str, **fields) -> None: ...


def _name(entity: dict) -> str:
    return entity.get("decorations", {}).get("identity", {}).get("name", "")


def _cover(entity: dict) -> str | None:
    decorations = entity.get("decorations", {})
    covers = decorations.get("visual_identity", {}).get("cover", [])
    if not covers and (parent := decorations.get("parent", {}).get("entity")):
        return _cover(parent)
    by_size = {cover.get("size"): cover.get("url") for cover in covers}
    return next(
        (by_size[s] for s in ("large", "xlarge", "default", "small") if by_size.get(s)), None
    )


def _track(entity: dict | None) -> dict | None:
    if not entity or not entity.get("uri"):
        return None
    creators = entity.get("decorations", {}).get("creators", [])
    return {
        "uri": entity["uri"],
        "title": _name(entity),
        "artist": ", ".join(filter(None, (_name(c.get("entity", c)) for c in creators))),
        "cover": _cover(entity),
    }


class Player:
    def __init__(
        self,
        soloist: Sender,
        settings: Settings,
        on_change: Callable[[], Awaitable[None]],
    ) -> None:
        self._soloist = soloist
        self._settings = settings
        self._on_change = on_change
        self._connected = False
        self._logged_in = False
        self._active = False
        self._status = "idle"
        self._track: dict | None = None
        self._context_uri: str | None = None
        self._volume = 0
        # Az ajánlott (nem a listából jövő) számok, amelyeket a várólistában láttunk.
        self._autoplay_uris: set[str] = set()
        self._stopped_at_end = False

    def state(self) -> dict:
        return {
            "connected": self._connected,
            "logged_in": self._logged_in,
            "status": self._status,
            "track": self._track,
            "context_uri": self._context_uri,
            "volume": self._volume,
            "max_volume": self._settings.max_volume,
            "list_end": self._settings.list_end,
            "stopped_at_end": self._stopped_at_end,
        }

    # Parancsok a felületről

    async def play_list(self, uri: str) -> None:
        if not self._active:
            await self._soloist.send("activate")
        await self._soloist.send("play", uri=uri)
        self._autoplay_uris.clear()
        self._stopped_at_end = False

    async def resume(self) -> None:
        restart = self._stopped_at_end and self._settings.list_end is ListEnd.STOP
        if restart and self._context_uri:
            await self.play_list(self._context_uri)
            return
        await self._soloist.send("play")
        self._stopped_at_end = False

    async def pause(self) -> None:
        await self._soloist.send("pause")

    async def skip_next(self) -> None:
        await self._soloist.send("skip_next")

    async def skip_prev(self) -> None:
        await self._soloist.send("skip_prev")

    async def set_volume(self, volume: int) -> None:
        await self._soloist.send("set_volume", volume=min(volume, self._settings.max_volume))

    async def set_list_end(self, value: ListEnd) -> None:
        self._settings.list_end = value
        await self._on_change()

    # Események a Soloisttól

    async def on_connection(self, connected: bool) -> None:
        self._connected = connected
        if not connected:
            self._logged_in = False
            self._active = False
            self._status = "idle"
        await self._on_change()

    async def on_event(self, event: dict) -> None:
        match event.get("type"):
            case "auth_state":
                self._logged_in = event["logged_in"]
                self._active = event["is_active"]
                if self._logged_in:
                    await self._soloist.send("get_queue")
            case "device_changed":
                self._active = event["is_active"]
            case "playback_state":
                self._active = event.get("is_active", self._active)
                self._status = event["status"]
                self._set_context(event.get("context"))
                await self._apply_volume(event["volume"])
                await self._apply_track(event.get("item"))
            case "playback_changed":
                self._status = event["status"]
            case "context_changed":
                self._set_context(event.get("context"))
            case "volume_changed":
                await self._apply_volume(event["volume"])
            case "track_changed":
                await self._apply_track(event.get("item"))
            case "queue_changed":
                self._learn_queue(event["upcoming"])
                return
            case _:
                return
        await self._on_change()

    def _set_context(self, context: dict | None) -> None:
        if context and context.get("uri"):
            self._context_uri = context["uri"]

    def _learn_queue(self, upcoming: list[dict]) -> None:
        for entry in upcoming:
            uri = entry["item"]["uri"]
            if entry["source"] == "autoplay":
                self._autoplay_uris.add(uri)
            else:
                self._autoplay_uris.discard(uri)

    async def _apply_volume(self, volume: int) -> None:
        self._volume = volume
        if volume > self._settings.max_volume:
            await self._soloist.send("set_volume", volume=self._settings.max_volume)

    async def _apply_track(self, item: dict | None) -> None:
        previous = self._track
        self._track = _track(item)
        if self._track is None or (previous and previous["uri"] == self._track["uri"]):
            return
        # Csak számváltáskor avatkozunk be, így az ajánlott szám kézzel továbbra is elindítható.
        self._stopped_at_end = (
            self._settings.list_end is ListEnd.STOP and self._track["uri"] in self._autoplay_uris
        )
        if self._stopped_at_end:
            await self._soloist.send("pause")
