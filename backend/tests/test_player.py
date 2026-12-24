import asyncio

import pytest
from fake_soloist import track

from zenedoboz.player import Player
from zenedoboz.settings import ListEnd, Settings


class RecordingSoloist:
    def __init__(self):
        self.sent = []

    async def send(self, command, **fields):
        self.sent.append((command, fields))


@pytest.fixture
def soloist():
    return RecordingSoloist()


@pytest.fixture
def settings():
    settings = Settings(":memory:")
    yield settings
    settings.close()


@pytest.fixture
def player(soloist, settings):
    async def on_change():
        pass

    return Player(soloist, settings, on_change)


def feed(player, *events):
    async def run():
        for event in events:
            await player.on_event(event)

    asyncio.run(run())


def queue(*entries):
    upcoming = [{"uid": key, "source": source, "item": track(key, key)} for source, key in entries]
    return {"type": "queue_changed", "previous": [], "upcoming": upcoming}


def changed(key):
    return {"type": "track_changed", "item": track(key, key)}


CONTEXT = {"type": "context_changed", "context": {"uri": "spotify:playlist:lista"}}


def test_stops_when_the_list_runs_out(player, soloist):
    feed(player, CONTEXT, changed("utolso"), queue(("autoplay", "ajanlott")), changed("ajanlott"))
    assert soloist.sent == [("pause", {})]
    assert player.state()["stopped_at_end"]


def test_stops_even_if_the_new_queue_arrives_before_the_track(player, soloist):
    feed(
        player,
        changed("utolso"),
        queue(("autoplay", "a1"), ("autoplay", "a2")),
        queue(("autoplay", "a2")),
        changed("a1"),
    )
    assert soloist.sent == [("pause", {})]


def test_does_not_stop_inside_the_list(player, soloist):
    feed(player, changed("elso"), queue(("context", "utolso"), ("autoplay", "a1")))
    feed(player, changed("utolso"))
    assert soloist.sent == []


def test_similar_music_continues(player, soloist, settings):
    settings.list_end = ListEnd.SIMILAR
    feed(player, changed("utolso"), queue(("autoplay", "ajanlott")), changed("ajanlott"))
    assert soloist.sent == []


def test_resume_after_the_end_restarts_the_list(player, soloist):
    feed(player, CONTEXT, queue(("autoplay", "ajanlott")), changed("ajanlott"))
    soloist.sent.clear()
    asyncio.run(player.resume())
    assert soloist.sent[-1] == ("play", {"uri": "spotify:playlist:lista"})


def test_repeated_event_does_not_fight_a_manual_start(player, soloist):
    feed(player, queue(("autoplay", "ajanlott")), changed("ajanlott"))
    soloist.sent.clear()
    feed(player, changed("ajanlott"))
    assert soloist.sent == []


def test_volume_limit_applies_to_the_screen_and_the_spotify_app(player, soloist, settings):
    settings.max_volume = 60
    asyncio.run(player.set_volume(90))
    feed(player, {"type": "volume_changed", "volume": 75})
    assert soloist.sent == [("set_volume", {"volume": 60})] * 2


def test_cover_falls_back_to_the_album(player):
    item = track("t", "Szám")
    album = {"decorations": {"visual_identity": {"cover": [{"url": "https://k", "size": "large"}]}}}
    item["decorations"]["parent"] = {"entity": album}
    feed(player, {"type": "track_changed", "item": item})
    assert player.state()["track"] == {
        "uri": "spotify:track:t",
        "title": "Szám",
        "artist": "Próba Zenekar",
        "cover": "https://k",
    }
