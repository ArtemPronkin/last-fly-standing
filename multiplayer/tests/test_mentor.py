import json
import math
import random
import sys
from dataclasses import asdict
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).parents[1]))
import game as g
from app import MAX_MESSAGE_CHARS, ROOMS, app


def fighting(players=1, **settings):
    game = g.Game(random.Random(8))
    group = [game.add_player(f"P{i}") for i in range(players)]
    assert game.update_settings(group[0].id, {"boss_type": "mentor", "player_hp": 100,
                                            "mentor_beam_damage": 0, "mentor_torpedo_damage": 0,
                                            "mentor_money_rate": 0} | settings) is None
    assert game.start(group[0].id)
    game.tick(g.COUNTDOWN_SECONDS)
    game.man_speed = 0
    return game, group


def hit(game, count):
    game.balls = [g.Ball(game.man_x + g.MENTOR_W / 2, game.man_y + g.MENTOR_H / 2, 1, 0, 0)
                  for _ in range(count)]
    game.tick(0)


def money_fighting(players=1, **settings):
    game, group = fighting(players, **({"mentor_money_rate": 1, "mentor_torpedo_interval": 60,
                                      "heart_spawn_interval": 300} | settings))
    for player in group:
        player.x = game.man_x + g.MENTOR_W / 2 - g.FLY_W // 2
        player.y = game.man_y + g.MENTOR_H / 2 - g.FLY_H // 2
    return game, group


@pytest.mark.parametrize("rate", [.5, 1, 2, 10])
def test_money_drains_half_a_heart_per_particle_at_configured_rate_for_each_player(rate):
    game, group = money_fighting(2, mentor_money_rate=rate)
    game.tick(1 / rate - 1e-6)
    assert [p.hp for p in group] == [100, 100]
    assert not game.snapshot()["mentor"]["money"]["particles"]
    game.tick(1e-6)
    assert [p.hp for p in group] == [99.5, 99.5]
    money = game.snapshot()["mentor"]["money"]
    assert money["active"] and money["rate"] == rate and money["radius"] == 30
    assert len(money["particles"]) == 2
    game.tick(0)
    assert [p.hp for p in group] == [99.5, 99.5]
    game.tick(2 / rate)
    assert [p.hp for p in group] == [98.5, 98.5]


@pytest.mark.parametrize("offset,expected", [((10, 0), 99.5), ((0, 5), 99.5),
                                           ((10.001, 0), 100), ((0, 5.001), 100)])
def test_money_radius_uses_screen_units_and_includes_its_boundary(offset, expected):
    game, (player,) = money_fighting(mentor_money_radius=10)
    player.x += offset[0]
    player.y += offset[1]
    game.tick(1)
    assert player.hp == expected


def test_money_exposure_sweeps_player_and_boss_paths_between_frames():
    game, (player,) = money_fighting(mentor_money_radius=5, mentor_money_rate=10)
    player.x += 10
    game._drain_mentor_money(.2, {player.id: (player.x - 20, player.y)}, (game.man_x, game.man_y))
    assert player.hp == 99.5
    assert player.id not in game.mentor_money_charge  # Both endpoints are outside.
    player.x -= 10
    game._drain_mentor_money(.4, {}, (game.man_x - 20, game.man_y))
    assert player.hp == 99


def test_leaving_money_radius_resets_partial_charge_and_dash_prevents_damage():
    game, (player,) = money_fighting(dash_distance=1)
    game.tick(.6)
    player.x += 100
    game.tick(.2)
    player.x -= 100
    game.tick(.4)
    assert player.hp == 100
    assert game.dash(player.id)
    game.tick(.5)
    assert player.hp == 100 and not game.mentor_money_charge
    game.tick(1 - 1e-6)
    assert player.hp == 100
    game.tick(1e-6)
    assert player.hp == 99.5


def test_money_skips_dead_disconnected_and_spectating_players_and_can_be_disabled():
    game, group = money_fighting(4)
    game._eliminate(group[1], "down")
    game.disconnect(group[2].id)
    spectator = game.add_player("Late")
    game.tick(1)
    assert [p.hp for p in group] == [99.5, 0, 0, 99.5]
    assert not spectator.alive and len(game.mentor_money_particles) == 2
    disabled, (player,) = money_fighting(mentor_money_rate=0)
    disabled.tick(3)
    assert player.hp == 100 and not disabled.snapshot()["mentor"]["money"]["active"]
    assert not disabled.mentor_money_particles


def test_money_stops_in_countdown_and_cutscenes_and_restart_clears_it():
    game, (player,) = money_fighting()
    game.tick(.4)
    game.phase, game.timer = g.COUNTDOWN, 2
    game.tick(1)
    assert player.hp == 100 and game.mentor_money_charge[player.id] == pytest.approx(.4)
    game.phase = g.PLAYING
    game.tick(.6)
    assert player.hp == 99.5 and game.mentor_money_particles
    game._begin_scene("bruno_intro")
    assert not game.mentor_money_charge and not game.mentor_money_particles
    game.tick(.5)
    assert player.hp == 99.5 and not game.snapshot()["mentor"]["money"]["active"]
    game.phase, game.scene = g.PLAYING, ""
    game.tick(.4)
    assert player.hp == 99.5
    game._eliminate(player, "down")
    game.tick(0)
    assert not game.mentor_money_charge and not game.mentor_money_particles
    assert game.start(player.id)
    assert player.hp == 100 and not game.mentor_money_charge


def test_half_heart_damage_heals_caps_and_eliminates_at_exact_zero():
    from pickups import HEART
    game, (player,) = money_fighting(player_hp=3, mentor_money_rate=2)
    game.tick(.5)
    assert player.hp == 2.5 and game.snapshot()["players"][0]["hp"] == 2.5
    assert HEART.collect(game, player) and player.hp == 3
    game.tick(2.5)
    assert player.hp == .5 and player.alive
    game.tick(.5)
    assert player.hp == 0 and not player.alive and game.phase == g.ROUND_OVER


def test_money_particle_progress_expires_without_dealing_damage_again():
    game, (player,) = money_fighting()
    game.tick(1)
    game.tick(.325)
    money = game.snapshot()["mentor"]["money"]
    assert len(money["particles"]) == 1
    assert money["particles"][0]["progress"] == pytest.approx(.5)
    game.tick(.326)
    assert player.hp == 99.5 and not game.snapshot()["mentor"]["money"]["particles"]


def test_mentor_health_scales_at_start_and_is_fixed_until_retry():
    game, group = fighting(4)
    assert game.boss_hp == game.boss_max_hp == 1200
    late = game.add_player("Late")
    game.disconnect(group[1].id)
    assert game.boss_max_hp == 1200 and not late.alive
    for player in game.alive():
        game._eliminate(player, "down")
    game.tick(0)
    assert game.phase == g.ROUND_OVER and not game.torpedoes
    assert game.start(group[0].id)
    assert game.boss_hp == 1200 and game.mentor_bursts == 0
    game.disconnect(group[2].id)
    for player in game.alive():
        game._eliminate(player, "down")
    game.tick(0)
    assert game.start(group[0].id)
    assert game.boss_hp == 900


def test_mentor_walks_and_is_passable_without_timur_attacks():
    game, (player,) = fighting()
    game.man_speed = g.MAN_SPEED
    initial = game.man_x, game.man_y
    game.tick(1)
    assert (game.man_x, game.man_y) != initial and game.man_moving and game.walk_distance > 0
    game.man_speed = 0
    player.x, player.y = game.man_x - 8, game.man_y + 5
    game.set_input(player.id, 1, 0)
    game.tick(1)
    assert player.x > game.man_x + g.MENTOR_W and player.hp == 100
    assert not game.arrows and not game.turnstiles and not game.bruno_active
    assert game.tongue_state == "idle"
    state = game.snapshot()
    assert state["boss"]["type"] == "mentor"
    assert (state["boss"]["w"], state["boss"]["h"]) == (g.MENTOR_W, g.MENTOR_H)


@pytest.mark.parametrize("axis", ["horizontal", "vertical"])
def test_beam_projection_active_duration_and_cooldown_boundaries(axis):
    game, (player,) = fighting(mentor_beam_damage=1, mentor_torpedo_interval=60)
    player.x, player.y = (10, 14) if axis == "horizontal" else (49, 5)
    game.mentor_beam_state, game.mentor_beam_axis, game.mentor_beam_timer = "warning", axis, 1
    game.tick(1 - 1e-6)
    assert player.hp == 100 and game.mentor_beam_state == "warning"
    game.tick(1e-6)
    assert player.hp == 100 and game.mentor_beam_state == "active"
    game.tick(.01)
    assert player.hp == 99
    game.tick(4.99)
    assert player.hp == 90 and game.mentor_beam_state == "cooldown"
    assert game.mentor_beam_timer == pytest.approx(3)
    game.tick(3 - 1e-6)
    assert game.mentor_beam_state == "cooldown"
    game.tick(1e-6)
    assert game.mentor_beam_state == "warning" and game.mentor_beam_timer == pytest.approx(1)
    beam = game.snapshot()["mentor"]["beam"]
    assert beam["positions"] == ([15, 30, 45] if beam["axis"] == "horizontal" else [50, 100, 150])


def test_beam_orientation_chooses_both_axes_and_zero_cooldown_is_safe():
    game, _ = fighting(mentor_beam_cooldown=0, mentor_beam_duration=.1, mentor_beam_warning=.1)
    axes = set()
    for _ in range(20):
        game.tick(.2)
        axes.add(game.mentor_beam_axis)
    assert axes == {"horizontal", "vertical"}


@pytest.mark.parametrize("axis,thickness,position,hit_expected", [
    ("vertical", 2, (42, 0), False), ("vertical", 2, (43, 0), True),
    ("vertical", 8, (40, 0), True), ("horizontal", 2, (0, 10), False),
    ("horizontal", 2, (0, 11), True), ("horizontal", 8, (0, 10), True),
])
def test_beam_thickness_matches_visible_strip(axis, thickness, position, hit_expected):
    game, (player,) = fighting(mentor_beam_thickness=thickness, mentor_beam_damage=1)
    game.mentor_beam_state, game.mentor_beam_axis, game.mentor_beam_timer = "active", axis, 5
    player.x, player.y = position
    game.tick(0)
    assert player.hp == 100 - int(hit_expected)


def test_fast_fly_crossing_beam_is_hit_and_dash_does_not_consume_hit():
    game, (player,) = fighting(mentor_beam_damage=7, player_speed=200)
    game.mentor_beam_state, game.mentor_beam_axis, game.mentor_beam_timer = "active", "vertical", 5
    player.x, player.y = 30, 0
    game.set_input(player.id, 1, 0)
    game.tick(.2)
    assert player.hp == 93
    player.x = 48
    game.mentor_beam_next_hit.clear()
    assert game.dash(player.id)
    game.tick(0)
    assert player.hp == 93 and player.id not in game.mentor_beam_next_hit
    player.dash_remaining = 0
    game.tick(0)
    assert player.hp == 86


@pytest.mark.parametrize("axis", ["horizontal", "vertical"])
def test_active_beams_repeat_damage_every_half_second_for_each_player(axis):
    game, group = fighting(2, mentor_beam_damage=7, mentor_torpedo_interval=60)
    game.mentor_beam_state, game.mentor_beam_axis, game.mentor_beam_timer = "active", axis, 5
    for player in group:
        player.x, player.y = (10, 14) if axis == "horizontal" else (49, 5)
    game.tick(0)
    assert [p.hp for p in group] == [93, 93]
    game.tick(.5 - 1e-6)
    assert [p.hp for p in group] == [93, 93]
    game.tick(1e-6)
    assert [p.hp for p in group] == [86, 86]
    game.tick(0)
    assert [p.hp for p in group] == [86, 86]
    game.tick(2)
    assert [p.hp for p in group] == [58, 58]


@pytest.mark.parametrize("axis", ["horizontal", "vertical"])
def test_repeat_beam_hit_requires_contact_and_resumes_on_another_beam(axis):
    game, (player,) = fighting(mentor_beam_damage=1, mentor_torpedo_interval=60)
    game.mentor_beam_state, game.mentor_beam_axis, game.mentor_beam_timer = "active", axis, 5
    player.x, player.y = (10, 14) if axis == "horizontal" else (49, 5)
    game.tick(0)
    assert player.hp == 99
    player.x, player.y = 10, 5
    game.tick(1.1)
    assert player.hp == 99
    player.x, player.y = (10, 29) if axis == "horizontal" else (99, 5)
    game.tick(0)
    assert player.hp == 98


def test_repeat_beam_hit_waits_for_dash_to_end_without_consuming_damage_timer():
    game, (player,) = fighting(mentor_beam_damage=1, dash_distance=1, mentor_torpedo_interval=60)
    game.mentor_beam_state, game.mentor_beam_axis, game.mentor_beam_timer = "active", "horizontal", 5
    player.x, player.y = 20, 14
    game.tick(0)
    assert player.hp == 99
    game.tick(.25)
    assert game.dash(player.id)
    game.tick(.5)
    assert player.hp == 99 and player.dash_remaining == 0
    game.tick(.01)
    assert player.hp == 98


def test_zero_beam_damage_does_not_arm_repeat_timer():
    game, (player,) = fighting(mentor_beam_damage=0)
    game.mentor_beam_state, game.mentor_beam_axis, game.mentor_beam_timer = "active", "horizontal", 5
    player.x, player.y = 20, 14
    game.tick(0)
    game.tick(1)
    assert player.hp == 100 and not game.mentor_beam_next_hit


def test_new_beam_cycle_resets_repeat_timer_even_with_short_attacks():
    game, (player,) = fighting(mentor_beam_damage=1, mentor_beam_duration=.1,
                              mentor_beam_warning=.1, mentor_beam_cooldown=0,
                              mentor_torpedo_interval=60)
    game.mentor_beam_state, game.mentor_beam_axis, game.mentor_beam_timer = "active", "horizontal", .1
    player.x, player.y = 49, 14
    game.tick(0)
    assert player.hp == 99
    game.tick(.2)
    assert game.mentor_beam_state == "active"
    game.tick(.01)
    assert player.hp == 98


def test_cutscene_freezes_beam_repeat_timer_and_restart_clears_it():
    game, (player,) = fighting(mentor_beam_damage=1, mentor_torpedo_interval=60)
    game.mentor_beam_state, game.mentor_beam_axis, game.mentor_beam_timer = "active", "horizontal", 5
    player.x, player.y = 20, 14
    game.tick(0)
    game.tick(.2)
    game.phase, game.scene, game.timer = g.CUTSCENE, "bruno_intro", 10
    game.tick(2)
    assert player.hp == 99 and game.elapsed == pytest.approx(.2)
    game.phase, game.scene = g.PLAYING, ""
    game.tick(.3 - 1e-6)
    assert player.hp == 99
    game.tick(1e-6)
    assert player.hp == 98
    game._eliminate(player, "down")
    game.tick(0)
    assert not game.mentor_beam_next_hit
    assert game.start(player.id)
    assert not game.mentor_beam_next_hit


def test_large_step_does_not_extend_dash_immunity_or_warning():
    game, (player,) = fighting(mentor_beam_damage=1, dash_distance=1, mentor_torpedo_interval=60)
    game.mentor_beam_state, game.mentor_beam_axis, game.mentor_beam_timer = "active", "horizontal", 5
    player.x, player.y = 20, 14
    assert game.dash(player.id)
    game.tick(1)
    assert player.hp == 99 and player.dash_remaining == 0


@pytest.mark.parametrize("players", [1, 4])
def test_torpedoes_fire_every_three_seconds_at_each_live_player_without_marker(players):
    game, group = fighting(players)
    game.tick(3 - 1e-6)
    assert not game.torpedoes
    game.tick(1e-6)
    assert len(game.torpedoes) == players
    assert {t.target_id for t in game.torpedoes} == {p.id for p in group}
    for torpedo in game.torpedoes:
        target = game.players[torpedo.target_id]
        assert torpedo.x == game.man_x + g.MENTOR_W / 2
        assert torpedo.y == game.man_y + g.MENTOR_H / 2
        assert torpedo.angle == pytest.approx(math.atan2((target.center[1] - torpedo.y) * 2,
                                                       target.center[0] - torpedo.x))
    assert not game.snapshot()["bruno"]["laser"]["warning"]
    assert game.snapshot()["tongue"]["state"] == "idle"
    game.torpedoes.clear()
    game.tick(3)
    assert len(game.torpedoes) == players
    assert {t.target_id for t in game.torpedoes} == {p.id for p in group}


def test_next_homing_salvo_excludes_dead_disconnected_and_spectating_players():
    game, group = fighting(4)
    game.tick(3)
    assert len(game.torpedoes) == 4
    game.torpedoes.clear()
    game._eliminate(group[1], "down")
    game.disconnect(group[2].id)
    spectator = game.add_player("Late")
    assert spectator.connected and not spectator.alive
    game.tick(3)
    assert len(game.torpedoes) == 2
    assert {t.target_id for t in game.torpedoes} == {group[0].id, group[3].id}


def test_homing_salvo_uses_configured_interval_without_duplicate_launches():
    game, group = fighting(4, mentor_torpedo_interval=.2)
    game.tick(.2 - 1e-6)
    assert not game.torpedoes
    game.tick(1e-6)
    assert len(game.torpedoes) == len(group)
    game._prepare_mentor_attacks()
    game.tick(0)
    assert len(game.torpedoes) == len(group)
    assert game.mentor_torpedo_timer == pytest.approx(.2)


def test_radial_burst_stays_eight_torpedoes_and_preserves_homing_salvo_timer():
    game, group = fighting(4)
    game.tick(1)
    remaining = game.mentor_torpedo_timer
    hit(game, 240)
    assert len(game.torpedoes) == 8
    assert all(t.target_id is None for t in game.torpedoes)
    assert game.mentor_torpedo_timer == remaining
    game.mentor_torpedo_timer = 0
    game._prepare_mentor_attacks()
    assert len(game.torpedoes) == 12
    assert {t.target_id for t in game.torpedoes if t.target_id is not None} == {p.id for p in group}


def test_homing_turn_is_limited_speed_uses_screen_units_and_lost_target_keeps_course():
    game, (player,) = fighting(mentor_torpedo_speed=36)
    player.x, player.y = 10, 40
    torpedo = g.Torpedo(20, 10, 0, player.id)
    game.torpedoes = [torpedo]
    game._move_torpedoes(.1, {})
    assert torpedo.angle == pytest.approx(.07)
    assert math.hypot(torpedo.x - 20, 2 * (torpedo.y - 10)) == pytest.approx(3.6)
    player.alive = False
    game._move_torpedoes(.1, {})
    assert torpedo.angle == pytest.approx(.07)


def test_torpedo_hits_first_interceptor_once_instead_of_intended_target():
    game, (first, second) = fighting(2, mentor_torpedo_damage=7, mentor_torpedo_speed=200)
    first.x, first.y, second.x, second.y = 40, 10, 80, 10
    game.torpedoes = [g.Torpedo(0, 11, 0, second.id)]
    game._move_torpedoes(.6, {})
    assert first.hp == 93 and second.hp == 100 and not game.torpedoes


def test_torpedo_sweeps_fly_movement_and_passes_through_dash():
    game, (player,) = fighting(mentor_torpedo_damage=1)
    player.x, player.y = 70, 10
    game.torpedoes = [g.Torpedo(50, 11, 0)]
    game._move_torpedoes(.01, {player.id: (30, 10)})
    assert player.hp == 99 and not game.torpedoes
    player.x = 50
    assert game.dash(player.id)
    game.torpedoes = [g.Torpedo(50, 11, 0)]
    game._move_torpedoes(0, {})
    assert player.hp == 99 and game.torpedoes
    player.dash_remaining = 0
    game._move_torpedoes(0, {})
    assert player.hp == 98 and not game.torpedoes


def test_full_torpedo_sprite_is_preserved_when_facing_right():
    torpedo = g.Torpedo(g.TORPEDO_NOSE_X, g.TORPEDO_NOSE_Y, 0)
    expected = {(x, y): glyph for y, line in enumerate(g.TORPEDO_ART)
                for x, glyph in enumerate(line) if glyph != " "}
    assert {(x, y): glyph for x, y, glyph in torpedo.cells()} == expected
    assert "T O R P E D O" in g.TORPEDO_ART[2]
    assert len(g.TORPEDO_ART) == 4 and max(map(len, g.TORPEDO_ART)) == 39


def test_torpedo_hull_can_hit_even_when_nose_is_far_from_player():
    game, (player,) = fighting(mentor_torpedo_damage=1)
    player.x, player.y = 78, 18
    game.torpedoes = [g.Torpedo(110, 20, 0)]
    game._move_torpedoes(0, {})
    assert player.hp == 99 and not game.torpedoes


def test_torpedo_keeps_visible_tail_after_nose_leaves_arena():
    game, (player,) = fighting()
    player.x, player.y = 10, 50
    torpedo = g.Torpedo(g.W + 5, 10, 0)
    game.torpedoes = [torpedo]
    game._move_torpedoes(0, {})
    assert game.torpedoes == [torpedo]
    torpedo.x = g.W + g.TORPEDO_NOSE_X + 1
    game._move_torpedoes(0, {})
    assert not game.torpedoes


def test_torpedo_rotation_sweeps_large_tail_between_frames():
    game, (player,) = fighting(mentor_torpedo_damage=1)
    # At 0.7 rad/s the far tail crosses this fly before reaching its final pose.
    player.x, player.y = 60, 12
    target = game.add_player("Target")
    target.alive = True
    target.x, target.y = 100, 50
    game.torpedoes = [g.Torpedo(100, 20, 0, target.id)]
    game.settings = game.settings.updated({"mentor_torpedo_speed": 1})
    game._move_torpedoes(1, {})
    assert player.hp == 99 and not game.torpedoes


def test_distant_players_do_not_require_intermediate_torpedo_rasters(monkeypatch):
    game, group = fighting(4, mentor_torpedo_damage=1)
    for i, player in enumerate(group):
        player.x, player.y = (5 if i % 2 else 180), (5 if i < 2 else 50)
    torpedo = g.Torpedo(100, 30, 0)
    game.torpedoes = [torpedo]
    calls = []
    original_cells = g.Torpedo.cells

    def counted_cells(self, *args, **kwargs):
        calls.append((args, kwargs))
        return original_cells(self, *args, **kwargs)

    monkeypatch.setattr(g.Torpedo, "cells", counted_cells)
    game._move_torpedoes(g.TICK, {})
    assert all(player.hp == 100 for player in group)
    assert game.torpedoes == [torpedo]
    assert torpedo.x == pytest.approx(101.2)
    # Only the final visible pose is needed; no collision substeps for distant flies.
    assert len(calls) == 1


def test_torpedo_geometry_cache_keeps_positions_angles_and_snapshots_fresh():
    game, _ = fighting()
    torpedo = g.Torpedo(100.9, 30.9, 0)
    game.torpedoes = [torpedo]
    initial = game.snapshot()["mentor"]["torpedoes"][0]
    torpedo.x, torpedo.y = 102.1, 29.1
    moved = game.snapshot()["mentor"]["torpedoes"][0]
    assert moved == [(x + 2, y - 1, glyph) for x, y, glyph in initial]
    torpedo.angle = math.pi / 2
    rotated = torpedo.cells()
    assert (102, 29, "v") in rotated
    assert rotated != moved
    # Neither another instance nor a caller changing a returned list owns the cache.
    rotated.clear()
    assert g.Torpedo(100.9, 30.9, 0).cells() == initial
    assert (102, 29, "v") in game.snapshot()["mentor"]["torpedoes"][0]


@pytest.mark.parametrize("angle", [0, math.pi / 2, math.pi, -math.pi / 2, .37, -2.1])
def test_torpedo_broad_phase_keeps_hull_edge_contacts_at_fractional_positions(angle):
    game, (player,) = fighting(mentor_torpedo_damage=7)
    torpedo = g.Torpedo(100.99, 30.01, angle)
    # Touch a far hull cell with the occupied edge of a fly, away from the nose.
    col, row, _ = max(torpedo.cells(), key=lambda cell: math.hypot(cell[0] - 100, (cell[1] - 30) * 2))
    player.x, player.y = col - g.FLY_W + 1 + .99, row + .01
    game.torpedoes = [torpedo]
    game._move_torpedoes(0, {})
    assert player.hp == 93 and not game.torpedoes


def test_zero_damage_torpedo_is_consumed_by_first_fly():
    game, (player,) = fighting(mentor_torpedo_damage=0)
    player.x, player.y = 78, 18
    game.torpedoes = [g.Torpedo(110, 20, 0)]
    game._move_torpedoes(0, {})
    assert player.hp == 100 and not game.torpedoes


def test_health_bursts_cross_exact_thresholds_once_and_reset_after_restart():
    game, (player,) = fighting(mentor_hp=300)
    for threshold, remaining in enumerate((240, 180, 120, 60), 1):
        hit(game, game.boss_hp - remaining - 1)
        assert game.mentor_bursts == threshold - 1
        game.torpedoes.clear()
        hit(game, 1)
        assert game.mentor_bursts == threshold and len(game.torpedoes) == 8
        assert all(t.target_id is None for t in game.torpedoes)
        directions = {(round(math.cos(t.angle), 5), round(math.sin(t.angle), 5)) for t in game.torpedoes}
        assert len(directions) == 8
        game.tick(0)
        assert game.mentor_bursts == threshold
    hit(game, 60)
    assert game.phase == g.MATCH_OVER and not game.torpedoes and game.mentor_beam_state == "idle"
    assert not game.final_phase and not game.bruno_summoned
    assert game.start(player.id)
    assert game.mentor_bursts == 0 and game.boss_hp == 300


def test_radial_torpedo_speed_and_directions_account_for_tall_cells():
    game, _ = fighting()
    hit(game, 60)
    for torpedo, (dx, dy) in zip(game.torpedoes, g.DIRECTIONS):
        vx = math.cos(torpedo.angle) * game.settings.mentor_torpedo_speed
        vy = math.sin(torpedo.angle) * game.settings.mentor_torpedo_speed / 2
        assert math.hypot(vx, vy * 2) == pytest.approx(36)
        assert vx * dy == pytest.approx(vy * dx)
        cells = torpedo.cells()
        assert any((col, row) == (math.floor(torpedo.x), math.floor(torpedo.y)) for col, row, _ in cells)
        # The full hull extends behind the nose along every firing direction.
        assert max((col - torpedo.x) * math.cos(torpedo.angle) +
                   (row - torpedo.y) * 2 * math.sin(torpedo.angle) for col, row, _ in cells) <= 2


def test_multi_hit_thresholds_in_one_frame_and_defeat_cleanup():
    game, (player,) = fighting(mentor_hp=11)
    hit(game, 9)
    assert game.boss_hp == 2 and game.mentor_bursts == 4 and len(game.torpedoes) == 32
    game._eliminate(player, "down")
    game.tick(0)
    assert game.phase == g.ROUND_OVER and not game.torpedoes and game.mentor_beam_state == "idle"
    assert game.update_settings(player.id, {"boss_type": "timur"}) is None
    assert game.start(player.id)
    assert game.boss_type == "timur" and game.boss_hp == 300
    assert game.mentor_bursts == 0 and not game.torpedoes


@pytest.mark.parametrize("phase", [g.COUNTDOWN, g.CUTSCENE])
def test_mentor_attack_clocks_freeze_outside_playing(phase):
    game, (player,) = fighting(mentor_beam_damage=1, mentor_torpedo_damage=1)
    game.phase, game.scene, game.timer = phase, "bruno_intro" if phase == g.CUTSCENE else "", 10
    game.mentor_beam_state, game.mentor_beam_timer = "active", 5
    player.x, player.y = 49, 14
    game.torpedoes = [g.Torpedo(50, 15, 0)]
    before = game.torpedoes[0].x, game.torpedoes[0].y, game.mentor_torpedo_timer
    game.tick(.5)
    assert player.hp == 100 and game.mentor_beam_timer == 5
    assert (game.torpedoes[0].x, game.torpedoes[0].y, game.mentor_torpedo_timer) == before


@pytest.mark.parametrize("values", [
    {"boss_type": "unknown"}, {"boss_type": True}, {"boss_type": []},
    {"mentor_hp": 0}, {"mentor_hp": 1.5}, {"mentor_beam_thickness": 0},
    {"mentor_beam_thickness": 21}, {"mentor_beam_duration": 0}, {"mentor_beam_cooldown": -1},
    {"mentor_beam_warning": 0}, {"mentor_beam_damage": .5}, {"mentor_torpedo_damage": -1},
    {"mentor_torpedo_interval": 0}, {"mentor_torpedo_speed": 201}, {"mentor_torpedo_speed": math.nan},
    {"mentor_torpedo_damage": True}, {"mentor_beam_duration": "5"},
    {"mentor_money_radius": 0}, {"mentor_money_radius": 81}, {"mentor_money_radius": True},
    {"mentor_money_rate": -1}, {"mentor_money_rate": 11}, {"mentor_money_rate": math.nan},
    {"mentor_money_rate": "1"},
])
def test_invalid_mentor_settings_are_atomic(values):
    game = g.Game()
    host = game.add_player("Host")
    before = game.settings
    assert game.update_settings(host.id, {"boss_hp": 500} | values) == "invalid"
    assert game.settings == before


@pytest.mark.parametrize("high", [False, True])
def test_mentor_setting_endpoints_and_complete_payload_fit(high):
    game = g.Game()
    host = game.add_player("Host")
    values = dict(zip(("mentor_hp", "mentor_beam_thickness", "mentor_beam_duration", "mentor_beam_cooldown",
                       "mentor_beam_warning", "mentor_beam_damage", "mentor_torpedo_interval",
                       "mentor_torpedo_speed", "mentor_torpedo_damage", "mentor_money_radius", "mentor_money_rate"),
                      (10000, 20, 30, 60, 10, 10000, 60, 200, 10000, 80, 10) if high else
                      (1, 1, .1, 0, .1, 0, .1, 1, 0, 1, 0))) | {"boss_type": "mentor"}
    assert game.update_settings(host.id, values) is None
    assert asdict(game.settings) | values == asdict(game.settings)
    assert len(json.dumps({"t": "settings", "settings": asdict(game.settings)}, indent=1)) < MAX_MESSAGE_CHARS


def test_websocket_mentor_selection_syncs_only_in_own_room_and_host_controls_it():
    with TestClient(app) as client:
        code = client.post("/api/rooms").json()["code"]
        other = client.post("/api/rooms").json()["code"]
        with client.websocket_connect(f"/ws/{code}") as ws:
            ws.send_json({"t": "join", "name": "Host"})
            welcome = ws.receive_json()
            ws.send_json({"t": "settings", "settings": {"boss_type": "mentor", "mentor_hp": 17,
                                                         "mentor_money_radius": 42, "mentor_money_rate": 2.5}})
            for _ in range(100):
                state = ws.receive_json()
                if state.get("boss", {}).get("type") == "mentor":
                    break
            assert state["boss"]["hp"] == 17
            assert state["settings"]["mentor_money_radius"] == 42
            assert state["settings"]["mentor_money_rate"] == 2.5
            assert ROOMS[other].game.boss_type == "timur"
            assert ROOMS[other].game.settings.mentor_money_radius == 30
            assert ROOMS[other].game.settings.mentor_money_rate == 1
            game = ROOMS[code].game
            guest = game.add_player("Guest")
            assert game.update_settings(guest.id, {"boss_type": "timur"}) == "host_only"
            assert game.start(welcome["id"])
            assert game.boss_hp == 34
            assert game.update_settings(welcome["id"], {"boss_type": "timur"}) == "in_progress"
        ROOMS[code].task.cancel()
        ROOMS[other].task.cancel()
