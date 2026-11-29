import math
import json
import random
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[1]))
import game as g


def fighting(settings=None):
    game = g.Game(random.Random(11))
    game.settings = g.RoomSettings(boss_type="timur")
    host, guest = game.add_player("Host"), game.add_player("Guest")
    assert game.update_settings(host.id, {"player_hp": 5} | (settings or {})) is None
    assert game.start(host.id)
    game.tick(g.COUNTDOWN_SECONDS)
    game.man_speed = 0
    game.spawn_timer = game.tongue_timer = 10000
    host.x, host.y = 40, 10
    guest.x, guest.y = 180, 50
    return game, host, guest


@pytest.mark.parametrize("frequency", [0.5, 1, 4])
def test_timur_shouts_about_turnstiles_after_bruno_outro_and_keeps_game_paused(frequency):
    game, host, guest = fighting({"turnstile_interval_multiplier": frequency})
    game._begin_scene("bruno_outro")
    music_position = game.music_elapsed
    game.tick(g.BRUNO_OUTRO_SECONDS)
    assert game.phase == g.CUTSCENE and game.scene == "turnstile_intro"
    assert game.message == "НИКТО НЕ ПРОЙДЁТ ЧЕРЕЗ МОИ ТУРНИКЕТЫ!"
    assert not game.turnstiles_active and not game.arrows and not game.turnstiles
    frozen = game.man_x, game.man_y, host.x, host.y, game.elapsed
    for _ in range(30):
        game.set_input(host.id, 1, 0)
        assert not game.attack(host.id, g.W / 2, g.H / 2) and not game.dash(host.id)
        game.tick()
    assert (game.man_x, game.man_y, host.x, host.y, game.elapsed) == frozen
    assert game.music_elapsed > music_position and game.snapshot()["music"]["playing"]
    game.tick(g.TURNSTILE_INTRO_SECONDS)
    assert game.phase == g.PLAYING and game.turnstiles_active
    assert not game.scene and not game.bruno_active
    assert host.alive and guest.alive
    assert game.spawn_timer == pytest.approx(g.ARROW_START_GAP / frequency)
    assert game.tongue_state == "idle" and game.tongue_timer == pytest.approx(0.5)


def test_turnstile_tongue_cooldown_is_half_a_second_after_each_attack():
    game, _, _ = fighting()
    game.turnstiles_active = True
    for _ in range(3):
        game.tongue_state, game.tongue_timer = "retract", 0
        game._update_tongue(0)
        assert game.tongue_state == "idle" and game.tongue_timer == pytest.approx(0.5)
        game._update_tongue(0.49)
        assert game.tongue_state == "idle"
        game._update_tongue(0.011)
        assert game.tongue_state == "warn"
        assert game.tongue_timer == pytest.approx(g.TONGUE_WARN)


@pytest.mark.parametrize("elapsed", [0, 120, 100000])
def test_turnstile_defaults_use_arrow_start_values_without_arrow_ramp(elapsed):
    game, _, _ = fighting({"arrow_speed_multiplier": 10, "arrow_spawn_multiplier": 10,
                           "arrow_ramp_seconds": 1})
    game.turnstiles_active, game.elapsed, game.spawn_timer = True, elapsed, 0
    game._spawn_turnstiles(0)
    assert len(game.turnstiles) == 1 and game.turnstiles[0].speed == g.ARROW_START_SPEED
    assert game.spawn_timer == pytest.approx(g.ARROW_START_GAP)
    game._spawn_arrows(10)
    assert not game.arrows


@pytest.mark.parametrize("frequency", [0.5, 2, 4, 10])
def test_spawn_frequency_multiplier_is_independent_of_speed(frequency):
    game, _, _ = fighting({"turnstile_speed_multiplier": 3, "turnstile_interval_multiplier": frequency})
    gap = g.ARROW_START_GAP / frequency
    game.turnstiles_active, game.spawn_timer = True, gap
    game._spawn_turnstiles(gap - 1e-6)
    assert not game.turnstiles
    game._spawn_turnstiles(2e-6)
    assert len(game.turnstiles) == 1 and game.turnstiles[0].speed == 60
    assert game.spawn_timer == pytest.approx(gap - 1e-6)
    game._spawn_turnstiles(gap)
    assert len(game.turnstiles) == 2
    assert game.spawn_timer == pytest.approx(gap - 1e-6)


def test_frame_matches_requested_art_and_the_open_middle_is_safe():
    game, host, _ = fighting()
    gate = g.Turnstile(50, 10, 0)
    cells = set(gate.cells(50, 10))
    assert g.TURNSTILE_ART == ("|-----------|", "|           |", "|           |")
    assert len(cells) == 17 and (56, 11) not in cells and (56, 12) not in cells
    assert (50, 12) in cells and (62, 12) in cells and (56, 10) in cells
    host.x, host.y = 53, 11
    game.turnstiles = [gate]
    game._move_turnstiles(0, {})
    assert host.hp == 5 and host.alive


@pytest.mark.parametrize("position", [(49, 11), (60, 11), (53, 8)])
def test_each_post_and_crossbar_damage_player(position):
    game, host, _ = fighting()
    host.x, host.y = position
    gate = g.Turnstile(50, 10, 0)
    game.turnstiles = [gate]
    game._move_turnstiles(0, {})
    assert host.hp == 4 and gate.hit_players == {host.id}
    for _ in range(10):
        game._move_turnstiles(0, {})
    assert host.hp == 4  # The same object cannot repeatedly drain HP.


def test_one_frame_can_damage_each_player_once():
    game, host, guest = fighting()
    host.x = guest.x = 49
    host.y = guest.y = 11
    gate = g.Turnstile(50, 10, 0)
    game.turnstiles = [gate]
    game._move_turnstiles(0, {})
    assert host.hp == guest.hp == 4 and gate.hit_players == {host.id, guest.id}


def test_fast_turnstile_cannot_skip_over_player():
    game, host, _ = fighting()
    game.turnstiles = [g.Turnstile(60, 10, 10000)]
    game._move_turnstiles(g.TICK, {})
    assert host.hp == 4 and not game.turnstiles


def test_fast_player_cannot_skip_through_a_stationary_post():
    game, host, _ = fighting()
    host.x, host.y = 80, 11
    game.turnstiles = [g.Turnstile(60, 10, 0)]
    game._move_turnstiles(0, {host.id: (40, 11)})
    assert host.hp == 4


def test_dash_blocks_turnstile_damage_and_does_not_consume_its_hit():
    game, host, _ = fighting()
    game.turnstiles_active = True
    host.x, host.y = 49, 11
    gate = g.Turnstile(50, 10, 0)
    game.turnstiles = [gate]
    assert game.dash(host.id)
    game._move_turnstiles(0, {})
    assert host.hp == 5 and host.id not in gate.hit_players
    game.tick(0.5)
    host.x, host.y = gate.cells(gate.x, gate.y)[0]
    game._move_turnstiles(0, {})
    assert host.hp == 4 and host.id in gate.hit_players


@pytest.mark.parametrize("damage,expected", [(0, 5), (2, 3), (10000, 0)])
def test_turnstile_damage_is_configurable(damage, expected):
    game, host, _ = fighting({"turnstile_damage": damage})
    host.x, host.y = 49, 11
    game.turnstiles = [g.Turnstile(50, 10, 0)]
    game._move_turnstiles(0, {})
    assert host.hp == expected and host.alive == (expected > 0)


@pytest.mark.parametrize("direction", g.DIRECTIONS)
def test_turnstiles_have_equal_screen_speed_and_leave_arena_in_every_direction(direction):
    game, _, _ = fighting()
    gate = g.Turnstile(100, 30, 20, *direction)
    vx, vy = gate.velocity
    assert math.hypot(vx, vy * 2) == pytest.approx(20)
    game.turnstiles = [gate]
    game._move_turnstiles(40, {})
    assert not game.turnstiles


def test_spawn_directions_cover_arena_edges_and_avoid_nearby_players():
    game, _, _ = fighting()
    directions = set()
    for _ in range(200):
        gate = game._new_turnstile(20)
        assert gate is not None
        directions.add((gate.dx, gate.dy))
        assert gate.x in (-g.TURNSTILE_W, g.W) or gate.y in (-g.TURNSTILE_H, g.H)
    assert directions == set(g.DIRECTIONS)


@pytest.mark.parametrize("victory", [False, True])
def test_end_of_attempt_clears_frames_and_manual_start_restores_arrow_phase(victory):
    game, host, guest = fighting()
    game.turnstiles_active = True
    game.turnstiles = [g.Turnstile(50, 10, 20)]
    if victory:
        game.final_phase = True
        game.boss_hp = 0
    else:
        for p in (host, guest):
            game._eliminate(p, "down")
    game._resolve_round()
    assert not game.turnstiles and not game.arrows
    assert game.start(host.id)
    assert not game.turnstiles_active and not game.turnstiles
    assert game.tongue_timer == pytest.approx(game.settings.tongue_cooldown)


def test_snapshot_sends_frame_positions_and_phase_to_client():
    game, _, _ = fighting()
    game.turnstiles_active = True
    game.turnstiles = [g.Turnstile(12.4, 20.8, 20, angle=math.pi / 3)]
    state = game.snapshot()
    assert state["turnstiles_active"] and state["turnstiles"] == [[12, 20, math.pi / 3]]


def test_turnstile_turns_around_center_and_completes_revolution_in_four_seconds():
    game, _, _ = fighting()
    gate = g.Turnstile(70, 25, 20)
    upright = gate.cells(gate.x, gate.y)
    game.turnstiles = [gate]
    game._move_turnstiles(1, {})
    assert gate.angle == pytest.approx(math.pi / 2)
    assert (gate.x, gate.y) == pytest.approx((50, 25))
    assert set(gate.cells(70, 25)) == ({(78, row) for row in range(23, 30)} |
                                           {(col, row) for col in range(74, 79) for row in (23, 29)})
    game._move_turnstiles(3, {})
    assert gate.angle == pytest.approx(0)
    assert gate.cells(70, 25) == upright


def test_rotation_can_hit_a_player_outside_the_upright_frame():
    game, host, _ = fighting()
    gate = g.Turnstile(50, 20, 0)
    host.x, host.y = 53, 15
    assert not game._turnstile_hits_fly(gate, gate.x, gate.y, host.x, host.y)
    assert not game._turnstile_hits_fly(gate, gate.x, gate.y, host.x, host.y, math.pi)
    game.turnstiles = [gate]
    game._move_turnstiles(2, {})
    assert host.hp == 4 and host.id in gate.hit_players


def test_rotated_frame_keeps_its_open_middle_and_dash_immunity():
    game, host, _ = fighting()
    gate = g.Turnstile(50, 20, 0, angle=math.pi)
    host.x, host.y = 53, 18
    game.turnstiles = [gate]
    game._move_turnstiles(0, {})
    assert host.hp == 5
    gate.angle = math.pi / 2
    host.x, host.y = 57, 17
    assert game.dash(host.id)
    game._move_turnstiles(0, {})
    assert host.hp == 5 and not gate.hit_players
    host.dash_remaining = 0
    game._move_turnstiles(0, {})
    assert host.hp == 4


def test_rotation_envelope_is_not_removed_while_it_can_still_enter_arena():
    gate = g.Turnstile(-13, 20, 20)
    assert not gate.off_screen
    gate.x = -14
    assert gate.off_screen


def test_client_draws_exactly_the_cells_used_for_rotating_collisions():
    node = shutil.which("node")
    if not node:
        pytest.skip("Node is required to compare client and server geometry")
    poses = [[12.4, 20.8, angle * math.pi / 24] for angle in range(49)]
    poses += [[-3.2, -1.8, math.pi / 4]]
    script = r"""
const fs = require('node:fs'), vm = require('node:vm');
const html = fs.readFileSync(process.argv[1], 'utf8');
const source = html.slice(html.indexOf('function turnstileCells('), html.indexOf('function drawWritingProps('));
const cells = vm.runInNewContext(source + ';turnstileCells');
const poses = JSON.parse(fs.readFileSync(0, 'utf8'));
process.stdout.write(JSON.stringify(poses.map(pose => cells(...pose))));
"""
    result = subprocess.run([node, "-e", script, str(Path(__file__).parents[1] / "static/index.html")],
                            input=json.dumps(poses), text=True, capture_output=True, check=True)
    for (x, y, angle), drawn in zip(poses, json.loads(result.stdout), strict=True):
        gate = g.Turnstile(x, y, 20, angle=angle)
        assert sorted((col, row) for col, row, _ in drawn) == gate.cells(x, y)
        if angle == 0:
            assert {(col - 12, row - 20): char for col, row, char in drawn} == {
                (col, row): char for row, line in enumerate(g.TURNSTILE_ART)
                for col, char in enumerate(line) if char != " "}


def test_far_turnstile_skips_raster_even_while_barrier_is_active(monkeypatch):
    game, host, _ = fighting()
    host.class_id = "armored"
    host.skills.q_until = 5
    gate = g.Turnstile(100, 43, 20)
    game.turnstiles = [gate]

    def unexpected_raster(*args, **kwargs):
        pytest.fail("A distant turnstile should only update position and angle")

    monkeypatch.setattr(g.Turnstile, "cells", unexpected_raster)
    game._move_turnstiles(g.TICK, {})
    assert gate in game.turnstiles
    assert gate.x == pytest.approx(100 - 20 * g.TICK)
    assert gate.angle == pytest.approx(g.TURNSTILE_SPIN * g.TICK)


def test_far_turnstile_skips_raster_outside_lightning_path(monkeypatch):
    game, host, _ = fighting()
    host.effects["lightning"] = g.Effect(game.elapsed + 10)
    assert game.set_fire(host.id, True, g.W, host.center[1])
    game.turnstiles = [g.Turnstile(100, 43, 20)]
    monkeypatch.setattr(g.Turnstile, "cells", lambda *a, **k: pytest.fail("Gate is far from players and lightning"))
    game._move_turnstiles(g.TICK, {})
    assert len(game.turnstiles) == 1


def test_nearby_players_and_barrier_share_one_raster_per_pose(monkeypatch):
    game, host, guest = fighting({"turnstile_damage": 0})
    third = game.add_player("Third")
    third.alive = True
    for player in (host, guest, third):
        player.x, player.y = 49, 11
    host.class_id = "armored"
    host.skills.q_until = 5
    host.skills.facing = (-1, 0)
    game.turnstiles = [g.Turnstile(50, 10, 0)]
    original = g.Turnstile.cells
    poses = []

    def raster(gate, x, y, angle=None):
        poses.append((x, y, angle))
        return original(gate, x, y, angle)

    monkeypatch.setattr(g.Turnstile, "cells", raster)
    game._move_turnstiles(.1, {})
    assert len(poses) > 1
    assert len(poses) == len(set(poses))
    assert all(p.hp == p.max_hp for p in (host, guest, third))


def test_lightning_paths_are_shared_across_turnstiles(monkeypatch):
    game, host, _ = fighting()
    host.effects["lightning"] = g.Effect(game.elapsed + 10)
    game.set_fire(host.id, True, g.W, host.center[1])
    original = game._weapon_ray_groups
    calls = []

    def ray_groups(*args, **kwargs):
        calls.append(1)
        return original(*args, **kwargs)

    monkeypatch.setattr(game, "_weapon_ray_groups", ray_groups)
    game.turnstiles = [g.Turnstile(100, 43, 20)]
    game._move_turnstiles(g.TICK, {})
    one_gate = len(calls)
    calls.clear()
    game.turnstiles = [g.Turnstile(100 + i, 43, 20) for i in range(20)]
    game._move_turnstiles(g.TICK, {})
    assert one_gate > 0 and len(calls) == one_gate


def test_cached_geometry_is_independent_of_position_and_returned_list_mutation():
    gate = g.Turnstile(10, 20, 0, angle=math.pi / 7)
    first = gate.cells(10, 20)
    shifted = gate.cells(-3, 8)
    assert shifted == [(x - 13, y - 12) for x, y in first]
    first.clear()
    assert gate.cells(-3, 8) == shifted


@pytest.mark.parametrize("fraction", [0, .01, .49, .99])
@pytest.mark.parametrize("angle", [0, math.pi / 7, math.pi / 2, math.pi])
def test_fractional_pose_culling_keeps_visible_edge_contacts(fraction, angle):
    game, host, _ = fighting()
    gate = g.Turnstile(50 + fraction, 20 + fraction, 0, angle=angle)
    col, row = gate.cells(gate.x, gate.y)[-1]
    host.x, host.y = col + fraction, row + fraction
    game.turnstiles = [gate]
    game._move_turnstiles(0, {})
    assert host.hp == host.max_hp - 1 and host.id in gate.hit_players


@pytest.mark.parametrize("seed", range(12))
def test_culling_matches_exhaustive_checks_for_swept_players_arcs_and_beams(seed, monkeypatch):
    import copy

    game, host, guest = fighting({"turnstile_damage": 1})
    rng = random.Random(seed)
    host.class_id = "armored"
    host.skills.q_until = 100
    host.skills.facing = (math.cos(seed), math.sin(seed))
    guest.effects["lightning"] = g.Effect(100)
    game.set_fire(guest.id, True, rng.uniform(0, g.W), rng.uniform(0, g.H))
    previous = {p.id: (p.x - rng.uniform(-25, 25), p.y - rng.uniform(-12, 12)) for p in game.alive()}
    game.turnstiles = [g.Turnstile(rng.uniform(-10, 200), rng.uniform(-5, 60),
                                  rng.uniform(0, 200), *rng.choice(g.DIRECTIONS), angle=rng.uniform(0, math.tau))
                       for _ in range(25)]
    exhaustive = copy.deepcopy(game)
    game._move_turnstiles(.2, previous)
    monkeypatch.setattr(g, "bounds_overlap", lambda first, second: True)
    exhaustive._move_turnstiles(.2, previous)
    assert [(p.hp, p.alive, p.skills.chitin) for p in game.players.values()] == [
        (p.hp, p.alive, p.skills.chitin) for p in exhaustive.players.values()]
    assert [(a.x, a.y, a.angle, a.hit_players) for a in game.turnstiles] == [
        (a.x, a.y, a.angle, a.hit_players) for a in exhaustive.turnstiles]


@pytest.mark.parametrize("key", ["turnstile_speed_multiplier", "turnstile_interval_multiplier", "turnstile_damage"])
@pytest.mark.parametrize("value", [True, "1", -1, 10001, float("nan"), float("inf")])
def test_invalid_turnstile_settings_are_rejected_atomically(key, value):
    game, host, _ = fighting()
    game.phase = g.ROUND_OVER
    old = game.settings
    assert game.update_settings(host.id, {key: value}) == "invalid"
    assert game.settings == old


def test_multiplier_zero_and_fractional_damage_are_rejected():
    game, host, _ = fighting()
    game.phase = g.ROUND_OVER
    for values in [{"turnstile_speed_multiplier": 0}, {"turnstile_interval_multiplier": 0}, {"turnstile_damage": 1.5}]:
        assert game.update_settings(host.id, values) == "invalid"
