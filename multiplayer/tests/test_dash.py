import math
import random
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).parents[1]))
import game as g
from app import ROOMS, app


def fighting(settings=None):
    game = g.Game(random.Random(10))
    game.settings = g.RoomSettings(boss_type="timur")
    host = game.add_player("Host")
    guest = game.add_player("Guest")
    if settings:
        assert game.update_settings(host.id, settings) is None
    assert game.start(host.id)
    game.tick(g.COUNTDOWN_SECONDS)
    game.man_speed = 0
    game.spawn_timer = game.tongue_timer = 10000
    host.x, host.y = 60, 30
    guest.x, guest.y = 5, 50
    return game, host, guest


def test_default_stamina_cost_regeneration_and_no_stacking_dashes():
    game, host, guest = fighting()
    assert host.stamina == host.max_stamina == guest.stamina == 100
    assert game.dash(host.id)
    assert host.stamina == 50 and host.dash_remaining == 0.5
    for _ in range(10):
        assert not game.dash(host.id)
    assert host.stamina == 50
    game.tick(0.5)
    assert host.stamina == pytest.approx(55) and host.dash_remaining == 0
    assert game.dash(host.id)
    assert host.stamina == pytest.approx(5)
    game.tick(0.5)
    assert not game.dash(host.id) and host.stamina == pytest.approx(10)
    game.tick(4)
    assert host.stamina == pytest.approx(50) and game.dash(host.id)
    assert guest.stamina == 100


@pytest.mark.parametrize("direction", [(0, 0), *g.DIRECTIONS])
def test_dash_uses_movement_or_upward_default_with_equal_distance(direction):
    game, host, _ = fighting()
    game.set_input(host.id, *direction)
    x, y = host.x, host.y
    assert game.dash(host.id)
    game.tick(0.5)
    dx, dy = direction if direction != (0, 0) else (0, -1)
    length = math.hypot(dx, dy)
    assert host.x == pytest.approx(x + 30 * dx / length)
    assert host.y == pytest.approx(y + 15 * dy / length)
    assert host.hp == 3 and host.dash_remaining == 0


def test_changing_input_does_not_turn_dash_and_normal_movement_resumes_afterward():
    game, host, _ = fighting()
    game.set_input(host.id, 1, 0)
    assert game.dash(host.id)
    game.set_input(host.id, -1, 0)
    game.tick(0.5)
    assert host.x == pytest.approx(90)
    game.tick(0.1)
    assert host.x == pytest.approx(90 - g.FLY_SPEED_X * 0.1)


def test_custom_duration_ends_between_ticks_without_extra_movement_or_immunity():
    game, host, _ = fighting({"dash_duration": 0.07})
    game.set_input(host.id, 1, 0)
    assert game.dash(host.id)
    game.tick(0.1)
    assert host.x == pytest.approx(60 + 30 + 0.03 * g.FLY_SPEED_X)
    assert host.stamina == pytest.approx(51) and host.dash_remaining == 0
    assert game._damage(host, 1, "vulnerable") and host.hp == 2


@pytest.mark.parametrize("source", ["arrow", "tongue", "mouth"])
def test_dash_blocks_every_hazard_and_protection_expires_exactly_after_duration(source):
    game, host, _ = fighting()

    def hit():
        if source == "arrow":
            game.arrows = [g.Arrow(host.x + 2, host.y + 1, 0.01)]
            game._move_arrows(0)
        elif source == "tongue":
            game.tongue_tip = host.center
            game._tongue_catch()
        else:
            game.man_x, game.man_y = host.center[0] - 10, host.center[1] - 5
            game._eat_at_mouth(host)

    assert game.dash(host.id)
    hit()
    assert host.hp == 3
    game.tick(0.499)
    hit()
    assert host.hp == 3 and host.dash_remaining > 0
    game.tick(0.001)
    assert host.dash_remaining == 0
    hit()
    assert host.hp == 2 and host.alive


def test_dash_does_not_permanently_consume_a_tongue_hit_or_mouth_contact():
    game, host, _ = fighting()
    assert game.dash(host.id)
    game.tongue_tip = host.center
    game._tongue_catch()
    assert host.id not in game.tongue_hit_players
    game.man_x, game.man_y = host.center[0] - 10, host.center[1] - 5
    game._eat_at_mouth(host)
    assert not host.in_mouth


@pytest.mark.parametrize("direction,position", [
    ((-1, 0), (0, 30)), ((1, 0), (193, 30)),
    ((0, -1), (60, 0)), ((0, 1), (60, 56)),
])
def test_dash_cannot_leave_arena_and_still_costs_stamina(direction, position):
    game, host, _ = fighting()
    host.x, host.y = position
    game.set_input(host.id, *direction)
    assert game.dash(host.id)
    game.tick(0.5)
    assert (host.x, host.y) == position
    assert host.stamina == pytest.approx(55)


@pytest.mark.parametrize("phase", [g.LOBBY, g.COUNTDOWN, g.CUTSCENE, g.ROUND_OVER, g.MATCH_OVER])
def test_dash_rejected_and_stamina_does_not_regenerate_outside_combat(phase):
    game, host, _ = fighting()
    game.phase, game.timer = phase, 20
    host.stamina = 40
    assert not game.dash(host.id)
    game.tick(1)
    assert host.stamina == 40


def test_dead_disconnected_and_unknown_players_cannot_dash():
    game, host, guest = fighting()
    game._eliminate(host, "down")
    game.disconnect(guest.id)
    assert not game.dash(host.id) and not game.dash(guest.id) and not game.dash(9999)


def test_dash_and_stamina_freeze_during_bruno_scene_then_resume():
    game, host, _ = fighting()
    assert game.dash(host.id)
    game.tick(0.2)
    frozen = host.x, host.y, host.stamina, host.dash_remaining
    game._begin_scene("bruno_intro")
    game.tick(2)
    assert (host.x, host.y, host.stamina, host.dash_remaining) == frozen
    game.tick(2)
    assert game.phase == g.PLAYING and host.dash_remaining == pytest.approx(0.3)
    game.tick(0.3)
    assert host.dash_remaining == 0 and host.stamina == pytest.approx(55)


def test_custom_settings_reset_stamina_on_manual_retry_and_disable_regen_if_zero():
    game, host, guest = fighting({"stamina_max": 80, "stamina_regen": 0,
                                  "dash_cost": 20, "dash_distance": 10, "dash_duration": 0.2})
    assert game.dash(host.id)
    game.tick(0.2)
    assert host.y == pytest.approx(25) and host.stamina == 60
    game.tick(1)
    assert host.stamina == 60
    for p in (host, guest):
        game._eliminate(p, "down")
    game.tick()
    assert game.start(host.id)
    assert host.stamina == guest.stamina == 80
    assert host.dash_remaining == host.dash_vx == host.dash_vy == 0


def test_zero_cost_dash_is_valid_but_cannot_stack_while_active():
    game, host, _ = fighting({"dash_cost": 0})
    host.stamina = 0
    assert game.dash(host.id) and not game.dash(host.id)
    assert host.stamina == 0


@pytest.mark.parametrize("key", ["stamina_max", "stamina_regen", "dash_cost", "dash_duration", "dash_distance"])
@pytest.mark.parametrize("value", [True, "1", -1, 10001, float("nan"), float("inf")])
def test_dash_settings_reject_bad_values_atomically(key, value):
    game, host, _ = fighting()
    game.phase = g.ROUND_OVER
    before = game.settings
    assert game.update_settings(host.id, {key: value}) == "invalid"
    assert game.settings == before


def receive_until(ws, predicate):
    for _ in range(150):
        value = ws.receive_json()
        if predicate(value):
            return value
    raise AssertionError("Expected WebSocket state was not received")


def test_websocket_dash_uses_server_settings_and_publishes_motion_and_stamina():
    with TestClient(app) as client:
        code = client.post("/api/rooms").json()["code"]
        with client.websocket_connect(f"/ws/{code}") as ws:
            ws.send_json({"t": "join", "name": "Host"})
            assert ws.receive_json()["t"] == "welcome"
            ws.send_json({"t": "start"})
            receive_until(ws, lambda m: m.get("phase") == g.PLAYING)
            ws.send_json({"t": "input", "dx": 1, "dy": 0})
            ws.send_json({"t": "dash", "cost": 0, "duration": 99, "dy": -1})
            state = receive_until(ws, lambda m: m.get("t") == "state" and m["players"][0]["dashing"])
            player = state["players"][0]
            assert 50 <= player["stamina"] <= 55 and player["max_stamina"] == 100
            assert 0 < player["dash_remaining"] <= 0.5
            assert player["dash_vx"] == 60 and player["dash_vy"] == 0
        ROOMS[code].task.cancel()
