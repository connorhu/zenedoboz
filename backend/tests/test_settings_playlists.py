import json

import pytest

from zenedoboz import playlists
from zenedoboz.settings import ListEnd, Settings

ID = "37i9dQZF1DXcBWIGoYBM5M"


@pytest.mark.parametrize(
    "link",
    [
        f"spotify:playlist:{ID}",
        f"https://open.spotify.com/playlist/{ID}",
        f"https://open.spotify.com/intl-hu/playlist/{ID}?si=abc",
    ],
)
def test_accepts_playlist_links(link):
    assert playlists.to_uri(link) == f"spotify:playlist:{ID}"


@pytest.mark.parametrize("link", ["", f"spotify:track:{ID}", f"https://example.com/playlist/{ID}"])
def test_rejects_other_links(link):
    with pytest.raises(ValueError):
        playlists.to_uri(link)


def test_loads_file(tmp_path):
    path = tmp_path / "playlists.json"
    assert playlists.load(path) == []
    path.write_text(json.dumps([{"name": "Reggel", "link": f"spotify:playlist:{ID}"}]))
    assert playlists.load(path) == [playlists.Playlist("Reggel", f"spotify:playlist:{ID}")]


def test_settings_survive_a_restart(tmp_path):
    path = tmp_path / "z.db"
    first = Settings(path)
    assert (first.list_end, first.max_volume) == (ListEnd.STOP, 80)
    first.list_end = ListEnd.SIMILAR
    first.max_volume = 55
    first.close()
    second = Settings(path)
    assert (second.list_end, second.max_volume) == (ListEnd.SIMILAR, 55)
    second.close()
