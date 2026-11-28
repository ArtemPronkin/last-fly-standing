import random
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[1]))
import game as g


def fighting():
    game = g.Game(random.Random(3))
    game.settings = g.RoomSettings(boss_type="timur")
    host = game.add_player("Host")
    guest = game.add_player("Guest")
    game.update_settings(host.id, {"player_hp": 1})
    game.start(host.id)
    game.tick(g.COUNTDOWN_SECONDS)
    game.man_speed = 0
    game.spawn_timer = game.tongue_timer = 10000
    guest.x, guest.y = 0, g.H - g.FLY_H
    return game, host, guest


@pytest.mark.parametrize("direction", g.DIRECTIONS)
def test_crossing_mouth_from_any_direction_eats_fly_even_in_one_long_tick(direction):
    game, host, guest = fighting()
    mx, my = game.mouth
    dx, dy = direction
    host.x = mx - g.FLY_W // 2 - dx * g.FLY_SPEED_X / 2
    host.y = my - g.FLY_H // 2 - dy * g.FLY_SPEED_Y / 2
    game.set_input(host.id, dx, dy)
    game.tick(1)
    assert not host.alive and guest.alive and game.phase == g.PLAYING
    assert host.dx == host.dy == 0
    assert game.gulp > 0 and game.man_face() == "open"
    assert game.feed == "Тимур bit Host — out!"


@pytest.mark.parametrize("row", [g.MAN_Y, g.MAN_Y + 9, g.MAN_Y + 13])
@pytest.mark.parametrize("direction", [-1, 1])
def test_body_head_and_legs_allow_safe_horizontal_crossing(row, direction):
    game, host, _ = fighting()
    host.x = g.MAN_X - g.FLY_W - 1 if direction == 1 else g.MAN_X + g.MAN_W + 1
    host.y = row
    start_x = host.x
    game.set_input(host.id, direction, 0)
    game.tick(1)
    assert host.alive and host.x == pytest.approx(start_x + direction * g.FLY_SPEED_X)


def test_mouth_follows_relocated_timur_and_vacated_mouth_is_safe():
    game, host, _ = fighting()
    host.x, host.y = g.MOUTH_X - 3, g.MOUTH_Y - 1
    game.man_x, game.man_y = 140, 8
    game.tick()
    assert host.alive
    mx, my = game.mouth
    host.x, host.y = mx - 3, my - 1
    game.tick()
    assert not host.alive


def test_walking_mouth_can_eat_stationary_fly_without_skipping_over_it():
    game, host, guest = fighting()
    game.man_speed = 500
    mx, my = game.mouth
    host.x, host.y = mx + 20, my - 3
    # A long step ends past the victim; only the swept path meets the mouth.
    game._move_man(1)
    assert not host.alive and guest.alive and game.gulp > 0


def test_stationary_mouth_still_eats_during_bruno_fight():
    game, host, _ = fighting()
    game.bruno_active = game.bruno_summoned = True
    game.bruno_laser_cooldown = 5  # This test isolates mouth damage from lasers.
    host.x, host.y = game.mouth[0] - 3, game.mouth[1] - 1
    old_position = game.man_x, game.man_y
    game.tick()
    assert not host.alive and (game.man_x, game.man_y) == old_position
    assert game.man_face() == "open" and game.bruno_active


@pytest.mark.parametrize("phase", [g.COUNTDOWN, g.CUTSCENE, g.ROUND_OVER, g.MATCH_OVER])
def test_mouth_does_not_eat_outside_active_play(phase):
    game, host, _ = fighting()
    game.phase, game.timer = phase, 10
    host.x, host.y = game.mouth[0] - 3, game.mouth[1] - 1
    game.tick()
    assert host.alive


def test_all_eaten_players_trigger_normal_retry():
    game, host, guest = fighting()
    for p in (host, guest):
        p.x, p.y = game.mouth[0] - 3, game.mouth[1] - 1
    game.tick()
    assert not game.alive() and game.phase == g.ROUND_OVER
    game.tick(10)
    assert game.phase == g.ROUND_OVER
    assert game.start(host.id)
    assert game.phase == g.COUNTDOWN and host.alive and guest.alive
    assert game.boss_hp == 2 * game.settings.boss_hp and game.gulp == 0
