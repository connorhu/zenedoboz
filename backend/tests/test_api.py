"""Végponttól végpontig: a valódi backend az ál-Soloisttal beszél."""

import asyncio
import json
import threading
import time
from contextlib import contextmanager

import pytest
from fake_soloist import FakeSoloist
from fastapi.testclient import TestClient

from zenedoboz.api import Config, create_app

URI = "spotify:playlist:37i9dQZF1DXcBWIGoYBM5M"


@contextmanager
def running_fake(track_seconds):
    fake = FakeSoloist(track_seconds)
    ready = threading.Event()
    result = {}

    async def run():
        stop = asyncio.Event()
        async with fake.serve(0) as server:
            result.update(
                port=server.sockets[0].getsockname()[1], stop=stop, loop=asyncio.get_running_loop()
            )
            ready.set()
            await stop.wait()

    thread = threading.Thread(target=lambda: asyncio.run(run()))
    thread.start()
    ready.wait()
    try:
        yield fake, result["port"]
    finally:
        result["loop"].call_soon_threadsafe(result["stop"].set)
        thread.join()


def make_client(tmp_path, port):
    lists = tmp_path / "playlists.json"
    lists.write_text(json.dumps([{"name": "Reggel", "link": URI}]))
    config = Config(f"ws://127.0.0.1:{port}", str(tmp_path / "z.db"), lists)
    return TestClient(create_app(config), base_url="http://127.0.0.1")


def wait_for(client, condition, timeout=5):
    deadline = time.monotonic() + timeout
    while not condition(state := client.get("/api/state").json()):
        assert time.monotonic() < deadline, state
        time.sleep(0.01)
    return state


@pytest.mark.parametrize("list_end", ["stop", "similar"])
def test_list_end(tmp_path, list_end):
    with running_fake(0.1) as (_, port), make_client(tmp_path, port) as client:
        wait_for(client, lambda s: s["logged_in"])
        client.put("/api/list-end", json={"list_end": list_end})
        assert client.post("/api/play", json={"uri": URI}).status_code == 204
        if list_end == "stop":
            wait_for(client, lambda s: s["stopped_at_end"] and s["status"] == "paused")
            client.post("/api/resume")
            wait_for(
                client, lambda s: s["track"]["title"] == "1. szám" and s["status"] == "playing"
            )
        else:
            state = wait_for(client, lambda s: s["track"] and "Ajánlott 2" in s["track"]["title"])
            assert state["status"] == "playing"


def test_controls_and_events(tmp_path):
    with running_fake(60) as (_, port), make_client(tmp_path, port) as client:
        wait_for(client, lambda s: s["logged_in"])
        with client.websocket_connect("ws://127.0.0.1/api/events") as screen:
            assert screen.receive_json()["connected"]
            client.post("/api/play", json={"uri": URI})
            while (state := screen.receive_json())["status"] != "playing":
                pass
            assert state["track"]["title"] == "1. szám"
        client.post("/api/next")
        wait_for(client, lambda s: s["track"]["title"] == "2. szám")
        client.post("/api/previous")
        wait_for(client, lambda s: s["track"]["title"] == "1. szám")
        client.post("/api/pause")
        wait_for(client, lambda s: s["status"] == "paused")
        client.put("/api/volume", json={"volume": 100})
        wait_for(client, lambda s: s["volume"] == 80)


def test_only_listed_playlists_can_be_played(tmp_path):
    with running_fake(60) as (fake, port), make_client(tmp_path, port) as client:
        wait_for(client, lambda s: s["logged_in"])
        assert client.post("/api/play", json={"uri": "spotify:playlist:mas"}).status_code == 404
        assert all(message["command"] != "play" for message in fake.received)


def test_without_soloist(tmp_path):
    with make_client(tmp_path, 1) as client:
        assert client.get("/api/state").json()["connected"] is False
        assert client.post("/api/pause").status_code == 503
        assert client.get("/", headers={"host": "gonosz.example"}).status_code == 400
        assert "Zenedoboz" in client.get("/").text
