import random
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[1]))
import game as g


def fighting(boss_hp=10, bruno_hp=3):
    game = g.Game(random.Random(7))
    game.settings = g.RoomSettings(boss_type="timur")
    host = game.add_player("Host")
    guest = game.add_player("Guest")
    assert game.update_settings(host.id, {"boss_hp": boss_hp, "bruno_hp": bruno_hp}) is None
    assert game.start(host.id)
    game.tick(g.COUNTDOWN_SECONDS)
    game.spawn_timer = game.tongue_timer = 10000
    return game, host, guest


def hit_target(game, count=1):
    x, y = ((game.bruno_x + g.BRUNO_W / 2, game.bruno_y + g.BRUNO_H / 2)
            if game.bruno_active else (game.man_x + g.MAN_W / 2, game.man_y + g.MAN_H / 2))
    game.balls = [g.Ball(x, y, 1, 0, 0) for _ in range(count)]
    game.tick()


def summon(game):
    hit_target(game, game.boss_max_hp)
    assert game.phase == g.CUTSCENE and game.scene == "bruno_intro"
    game.tick(g.BRUNO_INTRO_SECONDS)
    assert game.phase == g.PLAYING and game.bruno_active


@pytest.mark.parametrize("hp", [2, 10, 11, 300])
def test_half_health_interrupts_simultaneous_hits_and_clears_arena(hp):
    game, host, guest = fighting(boss_hp=hp)
    game.arrows = [g.Arrow(host.x, host.y, 1000)]
    game.tongue_state, game.tongue_timer = "hold", 0.3
    game.set_input(host.id, 1, 0)
    hit_target(game, game.boss_max_hp + 5)
    assert game.boss_hp == game.boss_max_hp // 2
    assert game.bruno_summoned and not game.bruno_active
    assert game.phase == g.CUTSCENE and game.message == g.BRUNO_INTRO_TEXT
    assert not game.arrows and not game.balls
    assert game.tongue_state == "idle" and game.tongue_target is None
    assert host.alive and guest.alive
    assert host.dx == host.dy == 0
    assert game.snapshot()["boss"]["writing"]


def test_cutscene_freezes_simulation_and_rejects_controls_for_every_player():
    game, host, guest = fighting()
    hit_target(game, game.boss_max_hp // 2)
    positions = [(p.x, p.y) for p in (host, guest)]
    frozen = (game.man_x, game.man_y, game.bruno_x, game.elapsed,
              game.spawn_timer, game.tongue_timer, game.feed_timer)
    for _ in range(60):
        for p in (host, guest):
            game.set_input(p.id, 1, -1)
            assert not game.attack(p.id, g.W / 2, g.H / 2)
            assert p.dx == p.dy == 0
        game.tick()
    assert game.phase == g.CUTSCENE
    assert [(p.x, p.y) for p in (host, guest)] == positions
    assert (game.man_x, game.man_y, game.bruno_x, game.elapsed,
            game.spawn_timer, game.tongue_timer, game.feed_timer) == frozen
    assert not game.arrows and not game.balls
    assert game.update_settings(host.id, {"bruno_hp": 1}) == "in_progress"


def test_bruno_moves_and_players_shoot_him_while_timur_is_frozen():
    game, host, guest = fighting()
    summon(game)
    game.bruno_laser_cooldown = 5  # Isolate horizontal movement from the new center attack.
    assert game.bruno_y < g.H / 3
    boss_position = game.man_x, game.man_y
    x = game.bruno_x
    host.x, host.y = 150, 14
    guest.x, guest.y = 5, 48
    game.set_input(guest.id, 1, 0)
    old_guest_x = guest.x
    tx, ty = game.bruno_x + g.BRUNO_W / 2, game.bruno_y + g.BRUNO_H / 2
    assert game.attack(host.id, tx, ty)
    ball = game.balls[0]
    assert ball.vx / ball.vy == pytest.approx((tx - ball.x) / (ty - ball.y))
    game.tick()
    assert game.bruno_x != x and guest.x > old_guest_x
    assert (game.man_x, game.man_y) == boss_position and not game.man_moving
    game.set_input(guest.id, 0, 0)
    for _ in range(100):
        game.tick()
        if not game.balls:
            break
    assert game.bruno_hp == game.bruno_max_hp - 1 and game.boss_hp == game.boss_max_hp // 2
    assert game.tongue_state == "idle" and game.snapshot()["boss"]["writing"]
    assert game.arrows  # Hazard spawning resumes during Bruno's phase.


def test_bruno_hit_shape_matches_hexagon_and_bounces_inside_arena():
    game, _, _ = fighting()
    summon(game)
    assert game._bruno_contains(game.bruno_x + g.BRUNO_W / 2, game.bruno_y + g.BRUNO_H / 2)
    assert not game._bruno_contains(game.bruno_x, game.bruno_y)
    game.bruno_x = g.W - g.BRUNO_W - 0.01
    game._move_bruno(g.TICK)
    assert game.bruno_direction == -1 and game.bruno_x == g.W - g.BRUNO_W
    game.bruno_x = 0.01
    game._move_bruno(g.TICK)
    assert game.bruno_direction == 1 and game.bruno_x == 0


def test_defeating_bruno_pauses_again_then_restores_boss_fight_until_victory():
    game, host, guest = fighting()
    summon(game)
    # Writing Timur blocks the shot without taking damage.
    game.balls = [g.Ball(game.man_x + 10, game.man_y + 5, 1, 0, 0)]
    game.tick()
    assert game.boss_hp == 10 and game.bruno_hp == 6
    assert not game.balls
    game.arrows = [g.Arrow(0, 0, 20)]
    hit_target(game, 10)
    assert game.phase == g.CUTSCENE and game.scene == "bruno_outro"
    assert game.message == g.BRUNO_OUTRO_TEXT
    assert game.bruno_hp == 0 and not game.bruno_active
    assert game.boss_hp == 10 and not game.balls and not game.arrows
    assert not game.attack(host.id, g.W / 2, g.H / 2)
    boss_position = game.man_x, game.man_y
    game.tick(g.BRUNO_OUTRO_SECONDS)
    assert game.phase == g.CUTSCENE and game.scene == "turnstile_intro"
    assert game.message == g.TURNSTILE_INTRO_TEXT and not game.attack(host.id, g.W / 2, g.H / 2)
    game.tick(g.TURNSTILE_INTRO_SECONDS)
    assert game.phase == g.PLAYING and not game.scene and not game.message
    assert game.turnstiles_active
    assert not game.snapshot()["boss"]["writing"]
    assert game.attack(host.id, g.W / 2, g.H / 2)
    game.tick()
    assert (game.man_x, game.man_y) != boss_position
    hit_target(game, 20)
    assert game.phase == g.CUTSCENE and game.scene == "turnstile_absorb"
    game.tick(g.ABSORPTION_SECONDS)
    assert game.scene == "final_intro" and game.boss_hp == game.boss_max_hp
    assert game.message == g.FINAL_INTRO_TEXT
    game.tick(g.FINAL_INTRO_SECONDS)
    assert game.phase == g.PLAYING and game.bruno_active and game.final_phase
    hit_target(game, game.bruno_max_hp)
    assert game.phase == g.PLAYING and not game.bruno_active
    hit_target(game, game.boss_max_hp)
    assert game.phase == g.MATCH_OVER and game.boss_hp == 0
    assert not game.balls and not game.arrows
    assert game.start(host.id)
    assert not game.bruno_summoned and not game.bruno_active and not game.scene
    assert not game.turnstiles_active and not game.turnstiles
    assert not game.final_phase and not game.absorption_origins
    assert game.bruno_hp == 6 and game.boss_hp == 20


@pytest.mark.parametrize("outro", [False, True])
def test_disconnect_during_either_scene_retries_with_fresh_bruno(outro):
    game, host, guest = fighting()
    if outro:
        summon(game)
        hit_target(game, game.bruno_max_hp)
    else:
        hit_target(game, game.boss_max_hp // 2)
    game.disconnect(host.id)
    game.disconnect(guest.id)
    assert not host.alive and not guest.alive
    game.tick()
    assert game.phase == g.ROUND_OVER
    assert game.reconnect(host.token) is host
    game.tick(10)
    assert game.phase == g.ROUND_OVER
    assert game.start(host.id)
    assert game.phase == g.COUNTDOWN and host.alive
    assert game.boss_hp == 10 and game.bruno_hp == 3
    assert not game.bruno_summoned and not game.bruno_active and not game.scene


def test_snapshot_includes_scene_props_and_room_specific_bruno_health():
    game, _, _ = fighting(bruno_hp=57)
    hit_target(game, game.boss_max_hp // 2)
    state = game.snapshot()
    assert state["phase"] == g.CUTSCENE and state["scene"] == "bruno_intro"
    assert state["message"] == g.BRUNO_INTRO_TEXT and state["boss"]["writing"]
    assert state["bruno"]["hp"] == state["bruno"]["max_hp"] == 114
    assert state["settings"]["bruno_hp"] == 57
    game.tick(g.BRUNO_INTRO_SECONDS)
    assert game.snapshot()["bruno"]["active"]
