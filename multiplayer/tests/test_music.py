import random
import sys
import wave
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).parents[1]))
import game as g
from app import ROOMS, app
import music as library


def music_state(game):
    return {key: value for key, value in game.snapshot()["music"].items() if key != "seed"}


def room():
    game = g.Game(random.Random(3))
    game.settings = g.RoomSettings(boss_type="timur")
    host = game.add_player("Host")
    guest = game.add_player("Guest")
    return game, host, guest


def test_music_starts_at_countdown_and_continues_through_play_and_cutscene():
    game, host, _ = room()
    assert music_state(game) == {"playing": False, "position": 0}
    assert game.start(host.id)
    assert music_state(game) == {"playing": True, "position": 0}
    game.tick(g.COUNTDOWN_SECONDS)
    assert game.phase == g.PLAYING and game.snapshot()["music"]["position"] == 3
    game.man_speed = 0
    game.spawn_timer = game.tongue_timer = 10000
    game.tick(2)
    assert music_state(game) == {"playing": True, "position": 5}
    elapsed = game.elapsed
    game._begin_scene("bruno_intro")
    game.tick(1)
    assert game.phase == g.CUTSCENE and game.elapsed == elapsed
    assert music_state(game) == {"playing": True, "position": 6}


@pytest.mark.parametrize("victory", [False, True])
def test_music_stops_at_defeat_or_victory_and_new_attempt_starts_from_zero(victory):
    game, host, guest = room()
    game.start(host.id)
    game.tick(g.COUNTDOWN_SECONDS)
    if victory:
        game.boss_hp = 0
    else:
        for p in (host, guest):
            game._eliminate(p, "down")
    game._resolve_round()
    assert not game.snapshot()["music"]["playing"]
    position = game.music_elapsed
    game.tick(10)
    assert game.music_elapsed == position
    assert game.start(host.id)
    assert music_state(game) == {"playing": True, "position": 0}


def test_spectators_keep_room_music_while_teammates_are_alive():
    game, host, guest = room()
    game.start(host.id)
    game.tick(g.COUNTDOWN_SECONDS)
    game._eliminate(host, "down")
    game._resolve_round()
    assert guest.alive and game.phase == g.PLAYING
    assert game.snapshot()["music"]["playing"]


def test_room_music_clocks_are_independent_and_volume_is_not_a_room_setting():
    first, host, _ = room()
    second, _, _ = room()
    first.start(host.id)
    first.tick(1)
    assert first.snapshot()["music"]["position"] == 1
    assert music_state(second) == {"playing": False, "position": 0}
    assert "volume" not in first.snapshot()["settings"]


def write_wave(path, seconds=2):
    with wave.open(str(path), "wb") as track:
        track.setnchannels(1)
        track.setsampwidth(2)
        track.setframerate(8000)
        track.writeframes(b"\0\0" * int(8000 * seconds))


def test_tracks_are_served_with_byte_ranges_without_loading_whole_file(tmp_path, monkeypatch):
    monkeypatch.setattr(library, "MUSIC_DIR", tmp_path)
    track_path = tmp_path / "track.wav"
    write_wave(track_path)
    with TestClient(app) as client:
        response = client.head("/audio/track.wav")
        assert response.status_code == 200
        assert response.headers["content-type"] == "audio/wav"
        assert int(response.headers["content-length"]) == track_path.stat().st_size
        assert response.headers["accept-ranges"] == "bytes" and response.content == b""
        response = client.get("/audio/track.wav", headers={"Range": "bytes=0-15"})
        assert response.status_code == 206
        assert response.headers["content-range"] == f"bytes 0-15/{track_path.stat().st_size}"
        with track_path.open("rb") as track:
            assert response.content == track.read(16)


def test_music_catalog_reads_all_valid_files_and_encodes_names(tmp_path, monkeypatch):
    monkeypatch.setattr(library, "MUSIC_DIR", tmp_path)
    write_wave(tmp_path / "Бой #1.WAV")
    write_wave(tmp_path / "second.wav", 1)
    (tmp_path / "invalid.mp3").write_text("broken")
    (tmp_path / "secret.txt").write_text("not audio")
    (tmp_path / "nested").mkdir()
    write_wave(tmp_path / "nested/hidden.wav")
    with TestClient(app) as client:
        tracks = client.get("/api/music").json()["tracks"]
        assert {track["name"] for track in tracks} == {"Бой #1.WAV", "second.wav"}
        assert sorted(track["duration"] for track in tracks) == [1, 2]
        special = next(track for track in tracks if track["name"].startswith("Бой"))
        assert "%23" in special["url"] and " " not in special["url"]
        assert client.head(special["url"]).status_code == 200


@pytest.mark.parametrize("missing", [False, True])
def test_empty_or_missing_music_directory_is_silent(tmp_path, monkeypatch, missing):
    monkeypatch.setattr(library, "MUSIC_DIR", tmp_path / "missing" if missing else tmp_path)
    with TestClient(app) as client:
        assert client.get("/api/music").json() == {"tracks": []}
        assert client.get("/audio/missing.mp3").status_code == 404


@pytest.mark.parametrize("name", ["../requirements.txt", "..\\requirements.txt", "/etc/passwd", "secret.txt"])
def test_music_route_never_exposes_files_outside_audio_directory(tmp_path, monkeypatch, name):
    monkeypatch.setattr(library, "MUSIC_DIR", tmp_path)
    (tmp_path / "secret.txt").write_text("not audio")
    assert library.track_path(name) is None


def test_replacing_track_refreshes_duration_without_restart(tmp_path, monkeypatch):
    monkeypatch.setattr(library, "MUSIC_DIR", tmp_path)
    track = tmp_path / "track.wav"
    write_wave(track, 1)
    assert library.catalog()[0]["duration"] == 1
    write_wave(track, 3)
    assert library.catalog()[0]["duration"] == 3


def test_new_attempt_changes_music_seed_even_when_round_number_repeats():
    game, host, _ = room()
    game.start(host.id)
    first = game.snapshot()["music"]["seed"]
    game.phase = g.MATCH_OVER
    game.start(host.id)
    assert game.round == 1 and game.snapshot()["music"]["seed"] != first


def test_room_catalog_is_frozen_for_late_joins_and_refreshed_next_attempt(tmp_path, monkeypatch):
    monkeypatch.setattr(library, "MUSIC_DIR", tmp_path)
    write_wave(tmp_path / "first.wav")
    with TestClient(app) as client:
        code = client.post("/api/rooms").json()["code"]
        game = ROOMS[code].game
        host = game.add_player("Host")
        game.start(host.id)
        params = {"room": code, "seed": game.music_seed}
        first = client.get("/api/music", params=params).json()
        write_wave(tmp_path / "second.wav")
        assert client.get("/api/music", params=params).json() == first
        game.phase = g.MATCH_OVER
        game.start(host.id)
        assert client.get("/api/music", params=params).json() == {"tracks": []}
        second = client.get("/api/music", params={"room": code, "seed": game.music_seed}).json()
        assert len(second["tracks"]) == 2
        assert client.get("/api/music", params={"room": "MISSING"}).status_code == 404
