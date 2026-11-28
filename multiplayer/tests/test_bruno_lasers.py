import math
import random
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[1]))
import game as g


def fighting(settings=None):
    game = g.Game(random.Random(8))
    game.settings = g.RoomSettings(boss_type="timur")
    host = game.add_player("Host")
    guest = game.add_player("Guest")
    assert game.update_settings(host.id, {"player_hp": 10} | (settings or {})) is None
    assert game.start(host.id)
    game.tick(g.COUNTDOWN_SECONDS)
    game.man_speed = 0
    game.spawn_timer = game.tongue_timer = 10000
    game.bruno_active = game.bruno_summoned = True
    host.x, host.y = 97, 45
    guest.x, guest.y = 5, 0  # Above the eyes, outside every laser sweep.
    return game, host, guest


def test_bruno_stops_for_warning_and_attack_then_starts_full_cooldown():
    game, _, _ = fighting()
    center = game.bruno_x
    game.tick(g.TONGUE_WARN + 0.5)
    assert game.bruno_laser_firing and game.bruno_x == center
    assert game.bruno_laser_cooldown == 0 and game.bruno_laser_elapsed == pytest.approx(0.5)
    game.tick(2.5)
    assert not game.bruno_laser_firing and game.bruno_x == center
    assert game.bruno_laser_cooldown == pytest.approx(5)
    game.tick(1)
    assert game.bruno_x > center and not game.bruno_laser_firing
    assert game.bruno_laser_cooldown == pytest.approx(4)
    game.tick(4)
    assert game.bruno_laser_cooldown == pytest.approx(0)
    assert not game.bruno_laser_firing  # Ready, but not yet back at the center.
    travel = (game.bruno_x - center) / g.BRUNO_SPEED
    assert game.bruno_direction == -1 and travel > 0
    game.tick(travel + g.TONGUE_WARN + 0.1)
    assert game.bruno_laser_firing and game.bruno_x == center
    assert game.bruno_laser_elapsed == pytest.approx(0.1)


@pytest.mark.parametrize("direction", [-1, 1])
def test_center_crossing_is_detected_from_both_sides_without_skipping(direction):
    game, _, _ = fighting()
    center = game.bruno_x
    game.bruno_x -= direction * 0.2
    game.bruno_direction = direction
    game.tick()
    assert game.bruno_x == center and game.bruno_laser_warning > 0
    assert not game.bruno_laser_firing
    assert game.bruno_laser_warning == pytest.approx(g.TONGUE_WARN - (g.TICK - 0.2 / g.BRUNO_SPEED))


@pytest.mark.parametrize("offset,cooldown,should_fire", [(0.5, 0.01, True), (0.1, 0.02, False)])
def test_cooldown_must_be_over_at_the_actual_center_crossing(offset, cooldown, should_fire):
    game, _, _ = fighting()
    game.bruno_x -= offset
    game.bruno_laser_cooldown = cooldown
    game.tick()
    assert (game.bruno_laser_warning > 0) == should_fire


def test_snapshot_reports_warning_target_then_tracking_rays_from_ascii_eyes():
    game, host, _ = fighting()
    game._prepare_bruno_laser()
    laser = game.snapshot()["bruno"]["laser"]
    assert laser["warning"] and not laser["active"] and laser["target"] == host.center
    assert laser["target_id"] == host.id and laser["name"] == host.name
    assert laser["eyes"] == [(game.bruno_x + dx, game.bruno_y + dy) for dx, dy in g.BRUNO_EYES]
    game.tick(g.TONGUE_WARN + 0.75)
    laser = game.snapshot()["bruno"]["laser"]
    assert laser["progress"] == pytest.approx(0.25)
    assert laser["target"] == host.center and laser["active"]
    game.tick(2.25)
    laser = game.snapshot()["bruno"]["laser"]
    assert not laser["active"] and not laser["warning"]


def test_both_eyes_and_repeated_contact_count_as_one_hit_per_attack():
    game, host, guest = fighting()
    game._prepare_bruno_laser()
    game.tick(g.TONGUE_WARN)
    previous = {host.id: (host.x, host.y), guest.id: (guest.x, guest.y)}
    for _ in range(10):
        game._damage_bruno_lasers((host.center, host.center), previous)
    assert host.hp == 9 and guest.hp == 10
    assert game.bruno_laser_hit_players == {host.id}


def test_sweeping_ray_cannot_skip_player_between_its_endpoints():
    game, host, _ = fighting()
    eye = (game.bruno_x + g.BRUNO_EYES[0][0], game.bruno_y + g.BRUNO_EYES[0][1])
    assert not game._laser_hits_fly(host.x, host.y, eye, (0, g.H))
    assert not game._laser_hits_fly(host.x, host.y, eye, (g.W, g.H))
    game._damage_bruno_lasers(((0, g.H), (g.W, g.H)), {host.id: (host.x, host.y)})
    assert host.hp == 9


def test_moving_fly_cannot_skip_through_a_stationary_ray():
    game, host, _ = fighting()
    host.x = 150
    game._damage_bruno_lasers(((100, g.H), (100, g.H)), {host.id: (50, host.y)})
    assert host.hp == 9


def test_dash_blocks_lasers_and_any_future_damage_without_consuming_the_attack_hit():
    game, host, _ = fighting()
    game._prepare_bruno_laser()
    game.tick(g.TONGUE_WARN)
    assert game.dash(host.id)
    game._damage_bruno_lasers((host.center, host.center), {host.id: (host.x, host.y)})
    assert host.hp == 10 and host.id not in game.bruno_laser_hit_players
    assert not game._damage(host, 10000, "future hazard")
    game.tick(0.5)
    assert host.hp == 10 and host.dash_remaining == 0
    game._damage_bruno_lasers((host.center, host.center), {host.id: (host.x, host.y)})
    assert host.hp == 9 and host.id in game.bruno_laser_hit_players


@pytest.mark.parametrize("damage,expected", [(0, 10), (2, 8), (10000, 0)])
def test_laser_damage_is_configurable(damage, expected):
    game, host, guest = fighting({"laser_damage": damage})
    game._damage_bruno_lasers((host.center, host.center), {host.id: (host.x, host.y)})
    assert host.hp == expected and host.alive == (expected > 0)
    assert guest.hp == 10


def test_custom_duration_and_cooldown_are_exact_even_with_large_tick():
    game, _, _ = fighting({"bruno_laser_duration": 0.7, "bruno_laser_cooldown": 1.2})
    game.tick(g.TONGUE_WARN + 0.9)
    assert not game.bruno_laser_firing
    assert game.bruno_laser_cooldown == pytest.approx(1.0)
    assert game.bruno_x == pytest.approx((g.W - g.BRUNO_W) / 2 + g.BRUNO_SPEED * 0.2)


def test_defeating_bruno_immediately_cancels_lasers_and_resets_on_manual_retry():
    game, host, guest = fighting()
    game._prepare_bruno_laser()
    game.bruno_hp = 1
    x, y = game.bruno_x + g.BRUNO_W / 2, game.bruno_y + g.BRUNO_H / 2
    game.balls = [g.Ball(x, y, 1, 0, 0)]
    game.tick()
    assert game.phase == g.CUTSCENE and game.scene == "bruno_outro"
    assert not game.snapshot()["bruno"]["laser"]["active"]
    for p in (host, guest):
        game._eliminate(p, "down")
    game.tick()
    assert game.phase == g.ROUND_OVER and not game.bruno_laser_firing
    assert game.start(host.id)
    assert not game.bruno_laser_firing and game.bruno_laser_cooldown == 0
    assert game.bruno_laser_elapsed == 0 and not game.bruno_laser_hit_players


@pytest.mark.parametrize("phase", [g.COUNTDOWN, g.CUTSCENE, g.ROUND_OVER, g.MATCH_OVER])
def test_lasers_do_not_damage_or_advance_outside_playing(phase):
    game, host, _ = fighting()
    game._prepare_bruno_laser()
    game.phase, game.timer = phase, 10
    game.tick(1)
    assert game.bruno_laser_elapsed == 0 and host.hp == 10


@pytest.mark.parametrize("key", ["bruno_laser_cooldown", "bruno_laser_duration", "laser_damage", "bruno_laser_speed", "tongue_chase_speed"])
@pytest.mark.parametrize("value", [True, "3", -1, 10001, float("nan"), float("inf")])
def test_bad_laser_settings_are_rejected(key, value):
    game, host, _ = fighting()
    game.phase = g.ROUND_OVER
    assert game.update_settings(host.id, {key: value}) == "invalid"


def test_laser_damage_requires_integer_and_duration_must_be_positive():
    game, host, _ = fighting()
    game.phase = g.ROUND_OVER
    assert game.update_settings(host.id, {"laser_damage": 1.5}) == "invalid"
    assert game.update_settings(host.id, {"bruno_laser_duration": 0}) == "invalid"


def test_bruno_selects_nearest_living_player_relative_to_his_eyes():
    game, host, guest = fighting()
    host.x, host.y = 140, 15
    guest.x, guest.y = 90, 40
    assert game._closest_fly() is guest  # Timur's nearest player is different.
    game._prepare_bruno_laser()
    assert game.bruno_laser_target == host.id


def test_warning_tracks_target_then_locks_without_dealing_damage():
    game, host, _ = fighting()
    game._prepare_bruno_laser()
    host.x += 20
    game.tick(0.1)
    assert game.bruno_laser_aim == host.center and host.hp == 10
    game.tick(g.TONGUE_WARN - g.TONGUE_LOCK - 0.1)
    locked = game.bruno_laser_aim
    assert game.snapshot()["bruno"]["laser"]["locked"]
    host.x += 20
    game.tick(g.TONGUE_LOCK)
    assert game.bruno_laser_aim == locked and host.hp == 10
    assert game.bruno_laser_firing and game.bruno_laser_elapsed == 0
    assert game.bruno_laser_cooldown == 0


@pytest.mark.parametrize("laser_speed,tongue_speed", [(21, 42), (15, 60), (0, 0)])
def test_laser_and_tongue_chase_speeds_are_independently_configurable(laser_speed, tongue_speed):
    game, host, _ = fighting({"bruno_laser_speed": laser_speed, "tongue_chase_speed": tongue_speed})
    game._prepare_bruno_laser()
    game.tick(g.TONGUE_WARN)
    start = game.bruno_laser_aim
    host.x += 60
    game.tick(0.2)
    assert game.bruno_laser_aim[0] - start[0] == pytest.approx(laser_speed * 0.2)
    assert game.bruno_laser_aim[1] == start[1]
    game.tongue_target, game.tongue_pos = host.id, start
    game._chase_prey(0.2)
    assert game.tongue_pos[0] - start[0] == pytest.approx(tongue_speed * 0.2)


@pytest.mark.parametrize("dx,dy", [(-40, 0), (40, 0), (0, -15), (0, 8), (20, -10)])
def test_lasers_follow_in_two_dimensions_without_teleporting_to_target(dx, dy):
    game, host, _ = fighting()
    game._prepare_bruno_laser()
    game.tick(g.TONGUE_WARN)
    x, y = game.bruno_laser_aim
    host.x += dx
    host.y += dy
    game.tick(0.2)
    ax, ay = game.bruno_laser_aim
    assert math.hypot(ax - x, (ay - y) * 2) == pytest.approx(36 * 0.2)
    assert (ax - x) * dx + (ay - y) * dy > 0
    assert game.bruno_laser_aim != host.center


def test_default_lasers_chase_at_36_and_running_can_outpace_them():
    game, host, _ = fighting()
    assert game.settings.bruno_laser_speed == 36
    assert game.settings.tongue_chase_speed == 42
    game._prepare_bruno_laser()
    game.tick(g.TONGUE_WARN)
    x = game.bruno_laser_aim[0]
    host.dx = 1
    game.tick(1)
    assert host.x == pytest.approx(97 + g.FLY_SPEED_X)
    # Target centers snap to cells, so catching a cell can use less than the speed cap.
    assert 0 < game.bruno_laser_aim[0] - x <= 36 + 1e-6
    assert host.x + g.FLY_W // 2 - game.bruno_laser_aim[0] >= 2 - 1e-6


def test_warning_retargets_a_dead_player_with_a_fresh_warning():
    game, host, guest = fighting()
    game._prepare_bruno_laser()
    game.tick(0.3)
    game._eliminate(host, "down")
    game.tick()
    assert game.bruno_laser_target == guest.id
    assert game.bruno_laser_warning == g.TONGUE_WARN and not game.bruno_laser_firing
    assert game.snapshot()["bruno"]["laser"]["name"] == guest.name


def test_lasers_end_when_their_target_disconnects_and_start_cooldown():
    game, host, guest = fighting()
    game._prepare_bruno_laser()
    game.tick(g.TONGUE_WARN)
    assert game.bruno_laser_firing
    game.disconnect(host.id)
    game.tick()
    assert guest.alive and not game.bruno_laser_firing and game.bruno_laser_warning == 0
    assert game.bruno_laser_cooldown == 5


def test_chasing_does_not_overshoot_and_uses_screen_distance():
    assert g.chase_point((0, 0), (3, 2), 10, 0.1) == pytest.approx((0.6, 0.4))
    assert g.chase_point((0, 0), (3, 2), 100, 1) == (3, 2)
    assert g.chase_point((3, 2), (3, 2), 0, 1) == (3, 2)


@pytest.mark.parametrize("aim,expected", [
    ((110, 30), (200, 30)), ((90, 30), (0, 30)),
    ((100, 40), (100, 60)), ((100, 20), (100, 0)),
    ((110, 33), (200, 60)), ((90, 27), (0, 0)),
    ((110, 27), (200, 0)), ((90, 33), (0, 60)),
    ((100, 30), (100, 60)),
])
def test_laser_extends_through_aim_to_boundary_in_every_direction(aim, expected):
    assert g.laser_endpoint((100, 30), aim) == pytest.approx(expected)


def test_laser_hits_beyond_aim_but_does_not_extend_backward_from_eye():
    assert g.Game._laser_hits_fly(95, 50, (100, 10), (100, 30))
    assert not g.Game._laser_hits_fly(95, 0, (100, 10), (100, 30))
    assert not g.Game._laser_hits_fly(120, 50, (100, 10), (100, 30))


def test_lasers_pass_through_target_and_damage_a_player_behind_them():
    game, host, guest = fighting()
    host.x, host.y = 97, 32
    guest.x, guest.y = 97, 48
    game._prepare_bruno_laser()
    assert game.bruno_laser_target == host.id
    game.tick(g.TONGUE_WARN + g.TICK)
    assert host.hp == guest.hp == 9
    assert game.bruno_laser_hit_players == {host.id, guest.id}


def test_dash_protects_player_behind_target_from_extended_beams():
    game, host, guest = fighting()
    host.x, host.y = 97, 32
    guest.x, guest.y = 97, 48
    game._prepare_bruno_laser()
    game.tick(g.TONGUE_WARN)
    assert game.dash(guest.id)
    game.tick(g.TICK)
    assert host.hp == 9 and guest.hp == 10
    assert guest.id not in game.bruno_laser_hit_players


def test_snapshot_uses_the_same_extended_endpoints_as_damage_geometry():
    game, host, _ = fighting()
    game._prepare_bruno_laser()
    laser = game.snapshot()["bruno"]["laser"]
    assert laser["target"] == host.center
    assert laser["ends"] == [g.laser_endpoint(eye, host.center) for eye in laser["eyes"]]
    for ex, ey in laser["ends"]:
        assert ex in (0, g.W) or ey in (0, g.H)
        assert 0 <= ex <= g.W and 0 <= ey <= g.H


def test_small_aim_change_near_eye_cannot_skip_distant_player():
    game, host, guest = fighting()
    host.x, host.y = 97, 50
    guest.x, guest.y = 0, 0
    # Both aim points are near the eyes, but their extended beams sweep the arena.
    game._damage_bruno_lasers(((95, 12), (105, 12)), {host.id: (host.x, host.y)})
    assert host.hp == 9
