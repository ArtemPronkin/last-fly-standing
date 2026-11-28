import math
import random
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).parents[1]))
import game as g
from app import ROOMS, app


def fighting():
    game = g.Game(random.Random(12))
    game.settings = g.RoomSettings(boss_type="timur")
    host = game.add_player("Host")
    assert game.start(host.id)
    game.tick(g.COUNTDOWN_SECONDS)
    game.man_speed = 0
    game.spawn_timer = game.tongue_timer = 10000
    host.x, host.y = 10, 50
    return game, host


@pytest.mark.parametrize("target", [(0, 0), (200, 60), (13, 0), (200, 52), (67.25, 45.5)])
def test_shot_uses_cursor_direction_and_screen_speed_without_steering(target):
    game, host = fighting()
    x, y = host.center
    assert game.attack(host.id, *target)
    ball = game.balls[0]
    vx, vy = ball.vx, ball.vy
    assert math.hypot(vx, 2 * vy) == pytest.approx(g.BALL_SPEED)
    assert vx * (target[1] - y) == pytest.approx(vy * (target[0] - x))
    game.man_x, game.man_y = 150, 0
    game.bruno_active = True
    game._move_balls(.01)
    assert (ball.vx, ball.vy) == (vx, vy)
    assert (ball.x, ball.y) == pytest.approx((x + vx * .01, y + vy * .01))


@pytest.mark.parametrize("target", [
    (None, None), ("50", 30), (50, "30"), (True, 30), (50, False),
    (-1, 30), (201, 30), (50, -1), (50, 61), (math.nan, 30),
    (50, math.inf), (-math.inf, 30), (10**1000, 30), ({}, 30), ([50], 30),
])
def test_invalid_aim_does_not_spawn_a_shot_or_consume_cooldown(target):
    game, host = fighting()
    assert not game.attack(host.id, *target)
    assert not game.balls and host.next_attack_at == 0
    assert game.attack(host.id, 0, 0)


def test_missing_aim_and_own_center_are_rejected_without_fallback():
    game, host = fighting()
    assert not game.attack(host.id)
    assert not game.attack(host.id, *host.center)
    assert not game.balls and host.next_attack_at == 0


def test_shot_continues_past_cursor_and_is_removed_at_arena_edge():
    game, host = fighting()
    x, y = host.center
    assert game.attack(host.id, x + 1, y)
    ball = game.balls[0]
    game._move_balls(.1)
    assert ball.x == pytest.approx(x + 7) and ball.y == y
    game._move_balls(10)
    assert not game.balls and game.boss_hp == game.boss_max_hp


@pytest.mark.parametrize("final_phase,timur_first", [(False, True), (False, False), (True, True), (True, False)])
def test_fast_shot_hits_first_boss_on_path_and_writing_timur_is_immune(final_phase, timur_first):
    game, _ = fighting()
    game.bruno_active = game.bruno_summoned = True
    game.final_phase = final_phase
    game.man_x, game.man_y = (40 if timur_first else 100), 20
    game.bruno_x, game.bruno_y = (100 if timur_first else 40), 24
    initial_hp = game.boss_hp, game.bruno_hp
    game.balls = [g.Ball(0, 28, 1000, 0, 0)]
    game._move_balls(.2)
    assert not game.balls
    assert game.boss_hp == initial_hp[0] - int(final_phase and timur_first)
    assert game.bruno_hp == initial_hp[1] - int(not timur_first)
    assert bool(game.boss_hit) == (final_phase and timur_first)


@pytest.mark.parametrize("inside", [False, True])
def test_writing_timur_breaks_shots_crossing_or_starting_inside_him(inside):
    game, _ = fighting()
    game.bruno_active = game.bruno_summoned = True
    hp = game.boss_hp, game.bruno_hp
    game.balls = [g.Ball(game.man_x + 10 if inside else 0, game.man_y + 8, 10000, 0, 0)]
    game._move_balls(1)
    assert not game.balls and (game.boss_hp, game.bruno_hp) == hp
    assert game.boss_hit == game.bruno_hit == 0


def test_fly_still_crosses_writing_timur():
    game, host = fighting()
    game.bruno_active = game.bruno_summoned = True
    host.x, host.y = game.man_x - 8, game.man_y + 12
    game.set_input(host.id, 1, 0)
    game._move_flies(1)
    assert host.x > game.man_x + g.MAN_W and host.hp == host.max_hp


def test_bruno_hexagon_corner_does_not_block_a_shot():
    game, _ = fighting()
    game.bruno_active = True
    game.balls = [g.Ball(game.bruno_x + 1, game.bruno_y - 1, 0, 10, 0)]
    game._move_balls(.2)
    assert len(game.balls) == 1 and game.bruno_hp == game.bruno_max_hp


def test_boss_crossing_between_frames_collides_with_straight_shot():
    game, _ = fighting()
    game.man_x, game.man_y = 100, 20
    game.balls = [g.Ball(80, 28, 0, 1, 0)]
    game._move_balls(1, ((40, 20), (game.bruno_x, game.bruno_y)))
    assert not game.balls and game.boss_hp == game.boss_max_hp - 1


def test_final_fight_can_damage_timur_before_bruno_and_ignore_defeated_body():
    game, _ = fighting()
    game.final_phase = game.bruno_active = game.bruno_summoned = True
    game.boss_hp = 1
    game.balls = [g.Ball(game.man_x - 5, game.man_y + 8, 1000, 0, 0)]
    game._move_balls(.05)
    game._resolve_round()
    assert game.boss_hp == 0 and game.bruno_active and game.phase == g.PLAYING
    game.balls = [g.Ball(game.man_x - 5, game.man_y + 8, 100, 0, 0)]
    game._move_balls(.5)
    assert game.balls and game.balls[0].x > game.man_x + g.MAN_W


def receive_until(ws, predicate):
    for _ in range(120):
        state = ws.receive_json()
        if predicate(state):
            return state
    pytest.fail("Expected WebSocket message was not received")


def test_websocket_requires_aim_and_broadcasts_straight_shot_to_guest():
    with TestClient(app) as client:
        code = client.post("/api/rooms").json()["code"]
        with client.websocket_connect(f"/ws/{code}") as host, client.websocket_connect(f"/ws/{code}") as guest:
            host.send_json({"t": "join", "name": "Host"})
            welcome = host.receive_json()
            guest.send_json({"t": "join", "name": "Guest"})
            guest.receive_json()
            game = ROOMS[code].game
            assert game.start(welcome["id"])
            game.tick(g.COUNTDOWN_SECONDS)
            game.spawn_timer = game.tongue_timer = 10000
            player = game.players[welcome["id"]]
            player.x, player.y = 10, 50
            host.send_json({"t": "attack"})
            host.send_json({"t": "attack", "x": "bad", "y": 52})
            # A later settings reply confirms both invalid messages were processed.
            host.send_json({"t": "settings", "settings": {"boss_hp": 1}})
            receive_until(host, lambda m: m["t"] == "settings_result")
            assert not game.balls and player.next_attack_at == 0
            host.send_json({"t": "attack", "x": 200, "y": 52, "damage": 9999})
            state = receive_until(guest, lambda m: bool(m.get("balls")))
            assert len(state["balls"]) == 1 and state["balls"][0][1] == 52
            assert game.balls[0].vx == g.BALL_SPEED and game.balls[0].vy == 0
            assert state["boss"]["hp"] == state["boss"]["max_hp"]
        ROOMS[code].task.cancel()
