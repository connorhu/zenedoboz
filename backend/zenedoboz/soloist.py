"""WebSocket-kapcsolat a Spotify Soloisthoz, automatikus újracsatlakozással."""

import asyncio
import json
import logging
from collections.abc import Awaitable, Callable

from websockets.asyncio.client import ClientConnection, connect
from websockets.exceptions import WebSocketException

log = logging.getLogger(__name__)

EventHandler = Callable[[dict], Awaitable[None]]
ConnectionHandler = Callable[[bool], Awaitable[None]]


class NotConnected(Exception):
    """A Soloist most nem érhető el."""


class SoloistClient:
    def __init__(self, url: str, retry_seconds: float = 2.0) -> None:
        self._url = url
        self._retry_seconds = retry_seconds
        self._ws: ClientConnection | None = None

    async def send(self, command: str, **fields) -> None:
        if self._ws is None:
            raise NotConnected
        try:
            await self._ws.send(json.dumps({"type": "command", "command": command, **fields}))
        except WebSocketException as error:
            raise NotConnected from error

    async def run(self, on_event: EventHandler, on_connection: ConnectionHandler) -> None:
        while True:
            try:
                async with connect(self._url) as ws:
                    self._ws = ws
                    await on_connection(True)
                    async for message in ws:
                        await on_event(json.loads(message))
            except (OSError, WebSocketException, NotConnected) as error:
                log.warning("A Soloist nem érhető el: %s", error)
            finally:
                self._ws = None
            await on_connection(False)
            await asyncio.sleep(self._retry_seconds)
