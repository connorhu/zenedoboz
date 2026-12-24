# Zenedoboz

Otthoni, egycélú Spotify-lejátszó Raspberry Pi-re: érintőképernyő, néhány kiválasztott lista, semmi más.

A lejátszást a Spotify hivatalos, felület nélküli kliense, a [Spotify Soloist](https://developer.spotify.com/documentation/soloist) végzi. A Zenedoboz backendje ezt vezérli, és kiszolgálja a kijelző felületét.

## Kipróbálás Pi és Spotify nélkül

[uv](https://docs.astral.sh/uv/) kell hozzá. Az ál-Soloist a valódi üzeneteit utánozza, hang nélkül.

```bash
cp playlists.example.json playlists.json
cd backend
uv run python ../tools/fake_soloist.py --track-seconds 10
```

Egy másik terminálban, szintén a `backend` mappából:

```bash
uv run uvicorn --factory zenedoboz.api:create_app --port 8000
```

A felület ezután a <http://127.0.0.1:8000> címen nyílik meg.

## Beállítás

| Mi | Hol | Alapérték |
| --- | --- | --- |
| Választható listák | `playlists.json` (név és Spotify-link) | üres |
| Soloist címe | `ZENEDOBOZ_SOLOIST_URL` | `ws://127.0.0.1:9090` |
| Beállítások fájlja | `ZENEDOBOZ_DATABASE` | `zenedoboz.db` |
| Listák fájlja | `ZENEDOBOZ_PLAYLISTS` | `playlists.json` |

A backendet csak a `127.0.0.1` címen futtasd: ezeken a végpontokon nincs belépés.

## Tesztek

```bash
cd backend
uv run pytest
uv run ruff check . ../tools
```

## Mi kerülhet a repóba

A repo nyilvános. Spotify API-kulcs, token, saját listák és a Soloist programfájlja nem kerülhet bele. Az utóbbit a Spotify nem engedi továbbadni, ezért mindenkinek tőlük kell letöltenie.
