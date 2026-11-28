import math
import json
import random
import sys
from dataclasses import asdict
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).parents[1]))

import game as g  # noqa: E402
from app import ROOMS, app  # noqa: E402


DEFAULTS = {
    "tongue_cooldown_min": 4,
    "tongue_cooldown_max": 7,
    "turnstile_tongue_cooldown": 0.5,
    "turnstile_speed_multiplier": 1,
    "turnstile_interval_multiplier": 1,
    "turnstile_damage": 1,
    "bruno_laser_speed": 21,
    "tongue_chase_speed": 42,
    "bruno_laser_cooldown": 5,
    "bruno_laser_duration": 3,
    "laser_damage": 1,
    "stamina_max": 100,
    "stamina_regen": 10,
    "dash_cost": 50,
    "dash_duration": 0.5,
    "dash_distance": 30,
    "player_hp": 3,
    "arrow_damage": 1,
    "tongue_damage": 1,
    "mouth_damage": 1,
    "attack_cooldown": 0.5,
    "boss_hp": 300,
    "bruno_hp": 100,
    "arrow_speed_multiplier": 2.0,
    "arrow_spawn_multiplier": 2.0,
    "arrow_ramp_seconds": 120,
}
CUSTOM = {
    "tongue_cooldown_min": 2,
    "tongue_cooldown_max": 5,
    "turnstile_tongue_cooldown": 0.25,
    "turnstile_speed_multiplier": 2,
    "turnstile_interval_multiplier": 3,
    "turnstile_damage": 2,
    "bruno_laser_speed": 15,
    "tongue_chase_speed": 60,
    "bruno_laser_cooldown": 7,
    "bruno_laser_duration": 2,
    "laser_damage": 2,
    "stamina_max": 80,
    "stamina_regen": 5,
    "dash_cost": 20,
    "dash_duration": 0.25,
    "dash_distance": 40,
    "player_hp": 5,
    "arrow_damage": 2,
    "tongue_damage": 3,
    "mouth_damage": 4,
    "attack_cooldown": 0.2,
    "boss_hp": 750,
    "bruno_hp": 250,
    "arrow_speed_multiplier": 3.0,
    "arrow_spawn_multiplier": 4.0,
    "arrow_ramp_seconds": 20,
}


def room():
    game = g.Game(random.Random(1))
    return game, game.add_player("Host")


def fighting(settings):
    game, host = room()
    game.man_speed = 0
    assert game.update_settings(host.id, settings) is None
    assert game.start(host.id)
    game.tick(g.COUNTDOWN_SECONDS + g.TICK)
    assert game.phase == g.PLAYING
    game.spawn_timer = game.tongue_timer = 10**9
    return game, host


def receive_until(ws, predicate):
    for _ in range(120):
        message = ws.receive_json()
        if predicate(message):
            return message
    pytest.fail("Expected WebSocket message was not received")


def test_settings_are_private_to_each_room_and_defaults_stay_unchanged():
    first, host = room()
    second, _ = room()
    assert first.update_settings(host.id, CUSTOM) is None
    assert asdict(first.settings) == CUSTOM
    assert asdict(second.settings) == DEFAULTS
    assert first.boss_hp == 750 and second.boss_hp == 300
    assert g.BOSS_MAX_HP == 300 and g.ATTACK_COOLDOWN == 0.5
    snapshot = first.snapshot()
    assert snapshot["settings"] == CUSTOM
    assert snapshot["boss"]["max_hp"] == 750
    snapshot["settings"]["boss_hp"] = 1
    assert first.settings.boss_hp == 750


def test_only_connected_host_can_edit_settings_and_host_transfer_works():
    game, host = room()
    guest = game.add_player("Guest")
    assert game.update_settings(guest.id, CUSTOM) == "host_only"
    assert game.update_settings(9999, CUSTOM) == "host_only"
    assert asdict(game.settings) == DEFAULTS
    game.disconnect(host.id)
    assert game.update_settings(host.id, CUSTOM) == "host_only"
    assert game.update_settings(guest.id, CUSTOM) is None
    assert asdict(game.settings) == CUSTOM


@pytest.mark.parametrize("phase", [g.COUNTDOWN, g.PLAYING, g.CUTSCENE])
def test_settings_cannot_change_during_a_fight(phase):
    game, host = room()
    game.phase = phase
    assert game.update_settings(host.id, CUSTOM) == "in_progress"
    assert asdict(game.settings) == DEFAULTS and game.boss_hp == 300


@pytest.mark.parametrize("values", [
    None, [], "settings", {}, {"unknown": 1},
    {"boss_hp": True}, {"boss_hp": "100"}, {"boss_hp": 0},
    {"boss_hp": 10001}, {"boss_hp": 3.5},
    {"bruno_hp": True}, {"bruno_hp": "100"}, {"bruno_hp": 0},
    {"bruno_hp": 10001}, {"bruno_hp": 3.5}, {"bruno_hp": float("nan")},
    {"attack_cooldown": 0}, {"attack_cooldown": 0.09}, {"attack_cooldown": 10.1},
    {"attack_cooldown": float("nan")}, {"attack_cooldown": float("inf")},
    {"arrow_speed_multiplier": 0.5}, {"arrow_speed_multiplier": 10.1},
    {"arrow_spawn_multiplier": 0}, {"arrow_spawn_multiplier": math.inf},
    {"arrow_ramp_seconds": 0}, {"arrow_ramp_seconds": 3601},
    {"arrow_ramp_seconds": 1.5}, {"boss_hp": 800, "attack_cooldown": -1},
])
def test_invalid_settings_are_rejected_without_partial_changes(values):
    game, host = room()
    assert game.update_settings(host.id, values) == "invalid"
    assert asdict(game.settings) == DEFAULTS and game.boss_hp == 300


@pytest.mark.parametrize("values", [
    {"attack_cooldown": 0.1, "boss_hp": 1, "bruno_hp": 1, "arrow_speed_multiplier": 1,
     "arrow_spawn_multiplier": 1, "arrow_ramp_seconds": 1,
     "player_hp": 1, "arrow_damage": 0, "tongue_damage": 0, "mouth_damage": 0,
     "stamina_max": 1, "stamina_regen": 0, "dash_cost": 0, "dash_duration": 0.05, "dash_distance": 1,
     "bruno_laser_cooldown": 0, "bruno_laser_duration": 0.5, "laser_damage": 0,
     "bruno_laser_speed": 0, "tongue_chase_speed": 0,
     "tongue_cooldown_min": 0, "tongue_cooldown_max": 0, "turnstile_tongue_cooldown": 0,
     "turnstile_speed_multiplier": 0.1, "turnstile_interval_multiplier": 0.1, "turnstile_damage": 0},
    {"attack_cooldown": 10, "boss_hp": 10000, "bruno_hp": 10000, "arrow_speed_multiplier": 10,
     "arrow_spawn_multiplier": 10, "arrow_ramp_seconds": 3600,
     "player_hp": 10000, "arrow_damage": 10000, "tongue_damage": 10000, "mouth_damage": 10000,
     "stamina_max": 10000, "stamina_regen": 10000, "dash_cost": 10000, "dash_duration": 5, "dash_distance": 200,
     "bruno_laser_cooldown": 60, "bruno_laser_duration": 30, "laser_damage": 10000,
     "bruno_laser_speed": 200, "tongue_chase_speed": 200,
     "tongue_cooldown_min": 60, "tongue_cooldown_max": 60, "turnstile_tongue_cooldown": 60,
     "turnstile_speed_multiplier": 10, "turnstile_interval_multiplier": 10, "turnstile_damage": 10000},
])
def test_settings_accept_allowed_endpoints(values):
    game, host = room()
    assert game.update_settings(host.id, values) is None
    assert asdict(game.settings) == values


def test_partial_update_keeps_other_settings():
    game, host = room()
    assert game.update_settings(host.id, {"boss_hp": 500}) is None
    assert asdict(game.settings) == DEFAULTS | {"boss_hp": 500}


@pytest.mark.parametrize("cooldown,ticks", [(0.2, 6), (1.5, 45)])
def test_projectiles_use_room_cooldown(cooldown, ticks):
    game, host = fighting({"attack_cooldown": cooldown})
    assert game.attack(host.id)
    for _ in range(ticks - 1):
        game.tick()
    assert not game.attack(host.id)
    game.tick()
    assert game.attack(host.id)


def test_room_health_applies_to_damage_and_survives_failed_attempts():
    game, host = fighting({"boss_hp": 17, "attack_cooldown": 0.2})
    assert game.boss_hp == 17 and game.snapshot()["boss"]["max_hp"] == 17
    game.balls = [g.Ball(float(g.MOUTH_X), float(g.MOUTH_Y), 1.0, 0.0, host.color)]
    game.tick()
    assert game.boss_hp == 16
    game._eliminate(host, "hit")
    game.tick()
    game.tick(10)
    assert game.phase == g.ROUND_OVER
    assert game.start(host.id)
    assert game.phase == g.COUNTDOWN and game.boss_hp == 17
    assert game.settings.attack_cooldown == 0.2 and not game.balls


def test_settings_can_change_for_rematch_without_reviving_defeated_boss():
    game, host = fighting({"boss_hp": 1})
    game.balls = [g.Ball(float(g.MOUTH_X), float(g.MOUTH_Y), 1.0, 0.0, host.color)]
    game.tick()
    assert game.phase == g.MATCH_OVER and game.boss_hp == 0
    assert game.update_settings(host.id, {"boss_hp": 450}) is None
    assert game.boss_hp == 0
    assert game.start(host.id)
    assert game.boss_hp == 450


def test_arrow_speed_spawn_rate_and_ramp_use_independent_room_settings():
    samples = []
    for elapsed in [0, 10, 20, 1000]:
        game, host = room()
        assert game.update_settings(host.id, CUSTOM) is None
        game.elapsed, game.spawn_timer = elapsed, 0
        game._spawn_arrows(0)
        samples.append((game.arrows[0].speed, game.spawn_timer))
    speed, gap = samples[0]
    assert samples[1] == pytest.approx((speed * 2, gap / 2.5))
    assert samples[2] == pytest.approx((speed * 3, gap / 4))
    assert samples[3] == pytest.approx(samples[2])


def test_multiplier_one_disables_arrow_escalation():
    samples = []
    for elapsed in [0, 10000]:
        game, host = room()
        assert game.update_settings(host.id, {"arrow_speed_multiplier": 1,
                                               "arrow_spawn_multiplier": 1}) is None
        game.elapsed, game.spawn_timer = elapsed, 0
        game._spawn_arrows(0)
        samples.append((game.arrows[0].speed, game.spawn_timer))
    assert samples[0] == samples[1]


def test_reconnecting_during_fight_keeps_room_settings():
    game, host = fighting(CUSTOM)
    game.disconnect(host.id)
    assert game.reconnect(host.token) is host
    assert asdict(game.settings) == CUSTOM


def test_websocket_settings_sync_to_guests_and_stay_isolated_between_rooms():
    payload = json.dumps({"t": "settings", "settings": CUSTOM}, indent=1)
    assert 256 < len(payload) < 1024
    with TestClient(app) as client:
        first = client.post("/api/rooms").json()["code"]
        second = client.post("/api/rooms").json()["code"]
        with client.websocket_connect(f"/ws/{first}") as host, \
                client.websocket_connect(f"/ws/{first}") as guest, \
                client.websocket_connect(f"/ws/{second}") as other:
            for ws, name in [(host, "Host"), (guest, "Guest"), (other, "Other")]:
                ws.send_json({"t": "join", "name": name})
                assert ws.receive_json()["t"] == "welcome"
            host.send_text(payload)
            reply = receive_until(host, lambda m: m["t"] == "settings_result")
            assert reply["ok"] and reply["reason"] is None
            state = receive_until(guest, lambda m: m["t"] == "state" and m["settings"] == CUSTOM)
            assert state["boss"]["hp"] == 750
            state = receive_until(other, lambda m: m["t"] == "state")
            assert state["settings"] == DEFAULTS
            guest.send_json({"t": "settings", "settings": {"boss_hp": 1}})
            reply = receive_until(guest, lambda m: m["t"] == "settings_result")
            assert not reply["ok"] and reply["reason"] == "host_only"
            host.send_json({"t": "settings", "settings": {"attack_cooldown": 0}})
            reply = receive_until(host, lambda m: m["t"] == "settings_result")
            assert not reply["ok"] and reply["reason"] == "invalid"
            host.send_json({"t": "start"})
            state = receive_until(host, lambda m: m["t"] == "state" and m["phase"] == "countdown")
            assert state["settings"] == CUSTOM and state["boss"]["hp"] == 750
        ROOMS[first].task.cancel()
        ROOMS[second].task.cancel()
