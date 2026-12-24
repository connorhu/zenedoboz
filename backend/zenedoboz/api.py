"""A kijelzős felület végpontjai."""

import asyncio
import contextlib
import os
from collections.abc import AsyncIterator
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Annotated

from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import playlists
from .player import Player
from .settings import ListEnd, Settings
from .soloist import NotConnected, SoloistClient

ROOT = Path(__file__).resolve().parents[2]


@dataclass(frozen=True)
class Config:
    soloist_url: str = "ws://127.0.0.1:9090"
    database: str = str(ROOT / "zenedoboz.db")
    playlists: Path = ROOT / "playlists.json"

    @classmethod
    def from_env(cls) -> "Config":
        return cls(
            soloist_url=os.environ.get("ZENEDOBOZ_SOLOIST_URL", cls.soloist_url),
            database=os.environ.get("ZENEDOBOZ_DATABASE", cls.database),
            playlists=Path(os.environ.get("ZENEDOBOZ_PLAYLISTS", cls.playlists)),
        )


class PlayRequest(BaseModel):
    uri: str


class VolumeRequest(BaseModel):
    volume: Annotated[int, Field(ge=0, le=100)]


class ListEndRequest(BaseModel):
    list_end: ListEnd


def create_app(config: Config | None = None) -> FastAPI:
    config = config or Config.from_env()
    available = playlists.load(config.playlists)
    screens: set[WebSocket] = set()

    async def broadcast() -> None:
        for screen in list(screens):
            try:
                await screen.send_json(player.state())
            except (RuntimeError, WebSocketDisconnect):
                screens.discard(screen)

    settings = Settings(config.database)
    soloist = SoloistClient(config.soloist_url)
    player = Player(soloist, settings, broadcast)

    @contextlib.asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        task = asyncio.create_task(soloist.run(player.on_event, player.on_connection))
        yield
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task
        settings.close()

    app = FastAPI(title="Zenedoboz", lifespan=lifespan)
    # Más weboldal ne érje el a lejátszót egy erre a gépre mutató saját domainnel.
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])

    @app.exception_handler(NotConnected)
    async def not_connected(_: Request, __: NotConnected) -> JSONResponse:
        return JSONResponse({"detail": "A lejátszó most nem érhető el."}, status_code=503)

    @app.get("/api/playlists")
    async def get_playlists() -> list[dict]:
        return [asdict(playlist) for playlist in available]

    @app.get("/api/state")
    async def get_state() -> dict:
        return player.state()

    @app.post("/api/play", status_code=204)
    async def play(request: PlayRequest) -> None:
        if request.uri not in {playlist.uri for playlist in available}:
            raise HTTPException(404, "Ez a lista nincs a választhatók között.")
        await player.play_list(request.uri)

    @app.post("/api/resume", status_code=204)
    async def resume() -> None:
        await player.resume()

    @app.post("/api/pause", status_code=204)
    async def pause() -> None:
        await player.pause()

    @app.post("/api/next", status_code=204)
    async def skip_next() -> None:
        await player.skip_next()

    @app.post("/api/previous", status_code=204)
    async def skip_prev() -> None:
        await player.skip_prev()

    @app.put("/api/volume", status_code=204)
    async def set_volume(request: VolumeRequest) -> None:
        await player.set_volume(request.volume)

    @app.put("/api/list-end", status_code=204)
    async def set_list_end(request: ListEndRequest) -> None:
        await player.set_list_end(request.list_end)

    @app.websocket("/api/events")
    async def events(screen: WebSocket) -> None:
        await screen.accept()
        await screen.send_json(player.state())
        screens.add(screen)
        try:
            while True:
                await screen.receive_text()
        except WebSocketDisconnect:
            pass
        finally:
            screens.discard(screen)

    app.mount("/", StaticFiles(directory=ROOT / "web" / "kiosk", html=True))
    return app
