"""Ál-Soloist: a valódi WebSocket-üzeneteit utánozza, hogy Pi és Spotify nélkül is fejleszthess.

Csak azt tudja, amit a Zenedoboz használ. Minden lista három számból áll, utána ajánlott
("autoplay") számok következnek, ahogy a Spotifynál is.
"""

import argparse
import asyncio
import contextlib
import json

from websockets.asyncio.server import ServerConnection, broadcast, serve
from websockets.exceptions import ConnectionClosed

LIST_LENGTH = 3
AUTOPLAY_LENGTH = 20


def entity(kind: str, key: str, name: str, **decorations) -> dict:
    return {
        "uri": f"spotify:{kind}:{key}",
        "entity_type": kind,
        "decorations": {"identity": {"name": name}, **decorations},
    }


def track(key: str, name: str) -> dict:
    artist = {"entity": entity("artist", "proba", "Próba Zenekar")}
    return entity("track", key, name, creators=[artist])


class FakeSoloist:
    def __init__(self, track_seconds: float = 20.0) -> None:
        self.track_seconds = track_seconds
        self.status = "idle"
        self.volume = 40
        self.context: dict | None = None
        self.tracks: list[tuple[str, dict]] = []
        self.index = 0
        self.received: list[dict] = []
        self._clients: set[ServerConnection] = set()
        self._timer: asyncio.Task | None = None

    def _playback_state(self) -> dict:
        return {
            "type": "playback_state",
            "status": self.status,
            "item": self.tracks[self.index][1] if self.tracks else None,
            "context": self.context,
            "volume": self.volume,
            "is_active": True,
        }

    def _queue(self) -> dict:
        upcoming = self.tracks[self.index + 1 : self.index + 11]
        return {
            "type": "queue_changed",
            "previous": [],
            "upcoming": [
                {"uid": item["uri"], "source": source, "item": item} for source, item in upcoming
            ],
        }

    def _send(self, *events: dict) -> None:
        for event in events:
            broadcast(self._clients, json.dumps(event))

    def _restart_timer(self) -> None:
        if self._timer:
            self._timer.cancel()
        self._timer = None
        if self.status == "playing":
            self._timer = asyncio.create_task(self._advance_later())

    async def _advance_later(self) -> None:
        await asyncio.sleep(self.track_seconds)
        self._timer = None
        self._move(1)

    def _move(self, step: int) -> None:
        if not self.tracks:
            return
        self.index = max(0, min(self.index + step, len(self.tracks) - 1))
        self.status = "playing"
        self._send(
            {"type": "track_changed", "item": self.tracks[self.index][1]},
            self._playback_state(),
            self._queue(),
        )
        self._restart_timer()

    def _start(self, uri: str) -> None:
        key = uri.rsplit(":", 1)[-1]
        self.context = entity("playlist", key, "Próbalista")
        self.tracks = [
            ("context", track(f"{key}-{n}", f"{n}. szám")) for n in range(1, LIST_LENGTH + 1)
        ] + [
            ("autoplay", track(f"{key}-ajanlott-{n}", f"Ajánlott {n}."))
            for n in range(1, AUTOPLAY_LENGTH + 1)
        ]
        self.index = 0
        self._move(0)

    def _set_status(self, status: str) -> None:
        self.status = status
        self._send({"type": "playback_changed", "status": status}, self._playback_state())
        self._restart_timer()

    async def _handle(self, client: ServerConnection, message: dict) -> None:
        self.received.append(message)
        match message["command"]:
            case "get_queue":
                await client.send(json.dumps(self._queue()))
                return
            case "play" if "uri" in message:
                self._start(message["uri"])
            case "play" if self.tracks:
                self._set_status("playing")
            case "pause":
                self._set_status("paused")
            case "skip_next":
                self._move(1)
            case "skip_prev":
                self._move(-1)
            case "set_volume":
                self.volume = message["volume"]
                self._send({"type": "volume_changed", "volume": self.volume})
        await client.send(json.dumps({"type": "command_result", "command": message["command"]}))

    async def _serve_client(self, client: ServerConnection) -> None:
        auth = {
            "type": "auth_state",
            "logged_in": True,
            "is_active": True,
            "device_name": "Ál-Zenedoboz",
        }
        await client.send(json.dumps(auth))
        await client.send(json.dumps(self._playback_state()))
        self._clients.add(client)
        try:
            with contextlib.suppress(ConnectionClosed):
                async for message in client:
                    await self._handle(client, json.loads(message))
        finally:
            self._clients.discard(client)

    def serve(self, port: int):
        return serve(self._serve_client, "127.0.0.1", port)


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=9090)
    parser.add_argument("--track-seconds", type=float, default=20.0)
    args = parser.parse_args()
    async with FakeSoloist(args.track_seconds).serve(args.port) as server:
        print(f"Ál-Soloist fut: ws://127.0.0.1:{args.port}")
        await server.serve_forever()


if __name__ == "__main__":
    with contextlib.suppress(KeyboardInterrupt):
        asyncio.run(main())
