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


ZHUKOV_DEFAULTS = {
    "zhukov_obstacle_count": 3, "zhukov_hp": 300, "zhukov_speed": 18, "zhukov_book_radius": 24,
    "zhukov_book_damage": 1, "zhukov_stun_duration": .5, "zhukov_book_cooldown": 1.5,
    "zhukov_stage_duration": 30, "zhukov_heal_percent": 20,
    "zhukov_question_interval": .8, "zhukov_question_speed": 14,
    "zhukov_question_damage": 1, "zhukov_ricochet_multiplier": 4, "zhukov_keyboard_damage": 1,
}
KRIOS_DEFAULTS = {
    "krios_hp": 300, "krios_speed": 16, "krios_text_interval": 1, "krios_text_speed": 16,
    "krios_text_damage": 1, "krios_hair_interval": 12, "krios_hair_warning": 1,
    "krios_hair_duration": 2.2, "krios_hair_speed": 3, "krios_hair_radius": 30,
    "krios_hair_damage": 1, "krios_drone_interval": 6, "krios_drone_speed": 20,
    "krios_drone_damage": 1, "krios_ult_interval": 8, "krios_ult_count": 3,
    "krios_bruno_interval": 12,
    "krios_frenzy_multiplier": 4, "krios_sword_cooldown": 3,
    "krios_sword_range": 44, "krios_sword_damage": 1,
    "krios_sword_warning": .6, "krios_sword_speed": .9,
}
PICKUP_DEFAULTS = {
    "weak_spot_duration": 10, "weak_spot_mark_duration": 4, "weak_spot_bonus": 50,
    "ghost_duration": 5, "decoy_duration": 6, "decoy_blast_radius": 18,
    "last_chance_duration": 15, "last_chance_damage_multiplier": 5,
    "last_chance_attack_multiplier": 2,
    "mutation_duration": 12, "mutation_angle": 25, "mutation_damage_multiplier": .5,
    "rewind_duration": 30, "rewind_seconds": 3, "rewind_grace": 1,
    "eye_laser_damage_wave_multiplier": 1.2,
    "fire_damage_wave_multiplier": 1.2,
    "burn_damage_wave_multiplier": 1.2,
    "lightning_damage_wave_multiplier": 1.2,
    "lightning_chain_damage_wave_multiplier": 1.2,
    "cryo_damage_wave_multiplier": 1.2,
    "nuke_damage_wave_multiplier": 1.2,
    "heart_heal_wave_multiplier": 1.2,
    "healing_cloud_heal_wave_multiplier": 1.2,
    "revive_heal_wave_multiplier": 1.2,
    "arrow_damage_wave_multiplier": 1.2,
    "tongue_damage_wave_multiplier": 1.2,
    "mouth_damage_wave_multiplier": 1.2,
    "laser_damage_wave_multiplier": 1.2,
    "turnstile_damage_wave_multiplier": 1.2,
    "mentor_beam_damage_wave_multiplier": 1.2,
    "mentor_torpedo_damage_wave_multiplier": 1.2,
    "mentor_money_damage_wave_multiplier": 1.2,
    "zhukov_book_damage_wave_multiplier": 1.2,
    "zhukov_question_damage_wave_multiplier": 1.2,
    "zhukov_keyboard_damage_wave_multiplier": 1.2,
    "heart_lifetime": 3,
    "fire_duration": 10,
    "fire_damage": 1,
    "burn_dps": 3,
    "burn_duration": 3,
    "lightning_duration": 10,
    "lightning_dps": 10,
    "lightning_chain_damage": 2,
    "lightning_chain_interval": 0.5,
    "lightning_chain_radius": 35,
    "healing_cloud_duration": 10,
    "healing_cloud_radius": 16,
    "healing_cloud_regen": 0.5,
    "coffee_duration": 10,
    "coffee_regen_bonus": 100,
    "revive_hp": 1,
    "revive_drop_weight": 0.15,
    "time_slow_duration": 6,
    "time_slow_percent": 50,
    "cryo_duration": 10,
    "cryo_dps": 3,
    "cryo_slow_percent": 90,
    "cryo_slow_duration": 2,
    "heart_spawn_interval": 3, "upgrade_spawn_min": 15, "upgrade_spawn_max": 25,
    "eye_laser_dps": 10, "eye_laser_duration": 10,
    "nuke_damage_percent": 20,
}
CLASS_DEFAULTS = {
    "ace_run_duration": 2,
    "ace_run_attack_bonus": 40,
    "ace_boost_duration": 4,
    "ace_boost_cooldown": 12,
    "ace_boost_speed_multiplier": 1.6,
    "ace_boost_dash_cost_multiplier": 0.5,
    "ace_overload_duration": 4,
    "ace_overload_cooldown": 35,
    "ace_overload_attack_multiplier": 3,
    "ace_overload_hit_extension": 0.2,
    "ace_overload_max_duration": 8,
    "armored_chitin_regen": 10,
    "armored_barrier_duration": 5,
    "armored_barrier_cooldown": 12,
    "armored_barrier_radius": 10,
    "armored_barrier_angle": 120,
    "armored_rally_duration": 8,
    "armored_rally_cooldown": 35,
    "armored_rally_radius": 25,
    "queen_brood_max": 3,
    "queen_brood_initial": 1,
    "queen_brood_growth_interval": 3,
    "queen_brood_loss": 1,
    "queen_brood_damage": 0.5,
    "queen_focus_duration": 6,
    "queen_focus_cooldown": 12,
    "queen_focus_damage_multiplier": 2,
    "queen_swarm_duration": 30,
    "queen_swarm_cooldown": 40,
    "queen_swarm_radius": 12,
    "queen_swarm_charges_per_companion": 3,
}


DEFAULTS = CLASS_DEFAULTS | ZHUKOV_DEFAULTS | PICKUP_DEFAULTS | KRIOS_DEFAULTS | {
    "boss_type": "waves",
    "wave_boss_hp_growth": 20,
    "mentor_hp": 300,
    "mentor_money_radius": 30,
    "mentor_money_rate": 1,
    "mentor_beam_thickness": 2,
    "mentor_beam_duration": 5,
    "mentor_beam_cooldown": 3,
    "mentor_beam_warning": 1,
    "mentor_beam_damage": 1,
    "mentor_torpedo_interval": 3,
    "mentor_torpedo_speed": 36,
    "mentor_torpedo_damage": 1,
    "tongue_cooldown": 3,
    "player_speed": 38,
    "turnstile_tongue_cooldown": 0.5,
    "turnstile_speed_multiplier": 1,
    "turnstile_interval_multiplier": 1,
    "turnstile_damage": 1,
    "bruno_laser_speed": 36,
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
    "bruno_hp": 150,
    "arrow_speed_multiplier": 2.0,
    "arrow_spawn_multiplier": 2.0,
    "arrow_ramp_seconds": 120,
}
CUSTOM = CLASS_DEFAULTS | ZHUKOV_DEFAULTS | PICKUP_DEFAULTS | KRIOS_DEFAULTS | {
    "boss_type": "timur",
    "wave_boss_hp_growth": 35,
    "mentor_hp": 500,
    "mentor_money_radius": 18,
    "mentor_money_rate": 2.5,
    "mentor_beam_thickness": 4,
    "mentor_beam_duration": 6,
    "mentor_beam_cooldown": 2,
    "mentor_beam_warning": 1.5,
    "mentor_beam_damage": 2,
    "mentor_torpedo_interval": 4,
    "mentor_torpedo_speed": 50,
    "mentor_torpedo_damage": 2,
    "tongue_cooldown": 2,
    "player_speed": 50,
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
    assert game.update_settings(host.id, {"boss_type": "timur"} | settings) is None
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


@pytest.mark.parametrize("key", CLASS_DEFAULTS)
@pytest.mark.parametrize("value", [True, "3", None, -1, 10001, float("nan"), float("inf")])
def test_invalid_class_setting_is_rejected_atomically(key, value):
    game = g.Game()
    host = game.add_player("Host")
    old = game.settings
    assert game.update_settings(host.id, {key: value}) == "invalid"
    assert game.settings is old


@pytest.mark.parametrize("values", [
    {"queen_brood_initial": 4}, {"queen_brood_max": 2, "queen_brood_initial": 3},
    {"queen_brood_max": 2.5}, {"queen_brood_initial": .5}, {"queen_brood_loss": .5},
    {"queen_swarm_charges_per_companion": 2.5},
    {"ace_overload_duration": 9}, {"ace_overload_max_duration": 3},
])
def test_class_setting_counts_and_cross_field_constraints(values):
    with pytest.raises(ValueError):
        g.RoomSettings().updated(values)


def test_class_settings_are_host_only_isolated_and_persist_on_restart():
    first, second = g.Game(), g.Game()
    host, guest = first.add_player("Host"), first.add_player("Guest")
    values = {"queen_brood_max": 4, "queen_brood_initial": 2, "ace_run_attack_bonus": 75}
    assert first.update_settings(guest.id, values) == "host_only"
    assert first.update_settings(host.id, values) is None
    first.select_class(guest.id, "queen")
    assert guest.skills.brood == 2
    classes = first.snapshot()["classes"]
    assert "максимум 4" in classes[2]["skills"][0]["description"]
    assert "+75%" in classes[0]["skills"][0]["description"]
    assert "максимум 3" in second.snapshot()["classes"][2]["skills"][0]["description"]
    first.start(host.id)
    assert first.update_settings(host.id, values) == "in_progress"
    first._end_defeat()
    assert first.update_settings(host.id, {"queen_brood_max": 3}) is None
    first.start(host.id)
    assert first.settings.queen_brood_max == 3 and guest.skills.brood == 2


def test_class_form_bounds_and_types_match_server_limits():
    import re
    from fly_classes import CLASS_LIMITS, CLASS_INTEGER_FIELDS

    html = (Path(__file__).parents[1] / "static" / "index.html").read_text(encoding="utf-8")
    for key, (low, high) in CLASS_LIMITS.items():
        control_id = re.search(rf'{key}: "([^"]+)"', html)[1]
        control = re.search(rf'<input id="{control_id}"[^>]+>', html)[0]
        assert float(re.search(r'min="([^"]+)"', control)[1]) == low
        assert float(re.search(r'max="([^"]+)"', control)[1]) == high
        assert ('step="1"' if key in CLASS_INTEGER_FIELDS else 'step="any"') in control
    all_keys = set(asdict(g.RoomSettings()))
    fields = re.search(r'const SETTING_FIELDS = \{(.*?)\n};', html, re.S)[1]
    assert set(re.findall(r'\b(\w+):', fields, re.M)) == all_keys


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
     "tongue_cooldown": 0, "turnstile_tongue_cooldown": 0, "player_speed": 1,
     "turnstile_speed_multiplier": 0.1, "turnstile_interval_multiplier": 0.1, "turnstile_damage": 0},
    {"attack_cooldown": 10, "boss_hp": 10000, "bruno_hp": 10000, "arrow_speed_multiplier": 10,
     "arrow_spawn_multiplier": 10, "arrow_ramp_seconds": 3600,
     "player_hp": 10000, "arrow_damage": 10000, "tongue_damage": 10000, "mouth_damage": 10000,
     "stamina_max": 10000, "stamina_regen": 10000, "dash_cost": 10000, "dash_duration": 5, "dash_distance": 200,
     "bruno_laser_cooldown": 60, "bruno_laser_duration": 30, "laser_damage": 10000,
     "bruno_laser_speed": 200, "tongue_chase_speed": 200,
     "tongue_cooldown": 60, "turnstile_tongue_cooldown": 60, "player_speed": 200,
     "turnstile_speed_multiplier": 10, "turnstile_interval_multiplier": 10, "turnstile_damage": 10000},
])
def test_settings_accept_allowed_endpoints(values):
    game, host = room()
    assert game.update_settings(host.id, values) is None
    assert asdict(game.settings) == DEFAULTS | values


def test_partial_update_keeps_other_settings():
    game, host = room()
    assert game.update_settings(host.id, {"boss_hp": 500}) is None
    assert asdict(game.settings) == DEFAULTS | {"boss_hp": 500}


@pytest.mark.parametrize("growth", [0, 20, 12.5, 100])
def test_wave_health_growth_accepts_endpoints_and_fractional_percentages(growth):
    game, host = room()
    assert game.update_settings(host.id, {"wave_boss_hp_growth": growth}) is None
    assert game.snapshot()["settings"]["wave_boss_hp_growth"] == growth


@pytest.mark.parametrize("growth", [True, "20", None, -1, 100.01, math.nan, math.inf])
def test_invalid_wave_health_growth_is_rejected_atomically(growth):
    game, host = room()
    assert game.update_settings(host.id, {"boss_hp": 500, "wave_boss_hp_growth": growth}) == "invalid"
    assert asdict(game.settings) == DEFAULTS


@pytest.mark.parametrize("speed", [1, 38, 76, 200])
@pytest.mark.parametrize("dx,dy", [(1, 0), (0, 1), (1, 1)])
def test_player_speed_applies_to_both_axes_and_preserves_diagonal_movement(speed, dx, dy):
    game, host = fighting({"player_speed": speed})
    host.x, host.y = 50, 40
    game.set_input(host.id, dx, dy)
    game.tick(0.1)
    assert host.x == pytest.approx(50 + dx * speed * 0.1)
    assert host.y == pytest.approx(40 + dy * speed * 0.05)
    assert g.move_fly(50, 40, dx, dy, 0.1, speed) == pytest.approx((host.x, host.y))


@pytest.mark.parametrize("value", [True, "38", 0, -1, 201, math.nan, math.inf])
def test_invalid_player_speed_is_rejected_atomically(value):
    game, host = room()
    assert game.update_settings(host.id, {"player_speed": value, "boss_hp": 500}) == "invalid"
    assert asdict(game.settings) == DEFAULTS


def test_player_speed_does_not_change_dash_distance_and_resumes_after_dash():
    game, host = fighting({"player_speed": 100})
    host.x, host.y = 60, 45
    game.set_input(host.id, 1, 0)
    assert game.dash(host.id)
    game.tick(0.5)
    assert host.x == pytest.approx(90)
    game.tick(0.1)
    assert host.x == pytest.approx(100)


@pytest.mark.parametrize("cooldown,ticks", [(0.2, 6), (1.5, 45)])
def test_projectiles_use_room_cooldown(cooldown, ticks):
    game, host = fighting({"attack_cooldown": cooldown})
    assert game.attack(host.id, g.W / 2, g.H / 2)
    for _ in range(ticks - 1):
        game.tick()
    assert not game.attack(host.id, g.W / 2, g.H / 2)
    game.tick()
    assert game.attack(host.id, g.W / 2, g.H / 2)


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


@pytest.mark.parametrize("players,base_hp", [(1, 1), (4, 300), (7, 10000)])
def test_boss_health_scales_once_at_start_without_changing_base_settings(players, base_hp):
    game, host = room()
    for i in range(players - 1):
        game.add_player(f"Guest{i}")
    assert game.update_settings(host.id, {"boss_type": "timur", "boss_hp": base_hp, "bruno_hp": base_hp}) is None
    assert game.start(host.id)
    state = game.snapshot()
    for key in ("boss", "bruno"):
        assert state[key]["hp"] == state[key]["max_hp"] == base_hp * players
    assert state["settings"]["boss_hp"] == state["settings"]["bruno_hp"] == base_hp


def test_boss_health_stays_fixed_through_joins_disconnects_deaths_and_final_revival():
    game, host = room()
    guest = game.add_player("Guest")
    assert game.update_settings(host.id, {"boss_type": "timur", "boss_hp": 300, "bruno_hp": 150}) is None
    assert game.start(host.id)
    late = game.add_player("During countdown")
    game.tick(g.COUNTDOWN_SECONDS)
    assert not late.alive
    game.boss_hp, game.bruno_hp = 511, 123
    game.add_player("During battle")
    game.disconnect(guest.id)
    assert game.reconnect(guest.token) is guest and not guest.alive
    state = game.snapshot()
    assert (state["boss"]["hp"], state["boss"]["max_hp"]) == (511, 600)
    assert (state["bruno"]["hp"], state["bruno"]["max_hp"]) == (123, 300)
    game.turnstiles_active = game.bruno_summoned = True
    game.boss_hp = 0
    game._resolve_round()
    game.add_player("During cutscene")
    game.disconnect(guest.id)
    game.tick(g.ABSORPTION_SECONDS / 2)
    assert game.boss_hp == 300
    game.tick(g.ABSORPTION_SECONDS / 2)
    assert (game.boss_hp, game.bruno_hp) == (600, 300)
    game.tick(g.FINAL_INTRO_SECONDS)
    game._eliminate(host, "down")
    game._resolve_round()
    assert game.phase == g.ROUND_OVER
    assert game.update_settings(host.id, {"boss_type": "timur", "boss_hp": 200, "bruno_hp": 100}) is None
    assert game.start(host.id)
    assert len(game.connected()) == 4 and guest.id not in game.players
    assert (game.boss_hp, game.bruno_hp) == (800, 400)


@pytest.mark.parametrize("players", [1, 3, 4])
def test_bruno_summon_threshold_uses_scaled_health(players):
    game, host = room()
    for i in range(players - 1):
        game.add_player(f"Guest{i}")
    assert game.update_settings(host.id, {"boss_type": "timur", "boss_hp": 3}) is None
    assert game.start(host.id)
    game.tick(g.COUNTDOWN_SECONDS)
    game.boss_hp = game.boss_max_hp // 2 + 1
    game.balls = [g.Ball(game.man_x + g.MAN_W / 2, game.man_y + g.MAN_H / 2, 1, 0, host.color)]
    game.tick(0)
    assert game.phase == g.CUTSCENE and game.scene == "bruno_intro"
    assert game.boss_hp == (3 * players) // 2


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
    from app import MAX_MESSAGE_CHARS
    assert 256 < len(payload) < MAX_MESSAGE_CHARS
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
            assert state["settings"] == CUSTOM
            assert state["boss"]["hp"] == state["boss"]["max_hp"] == 1500
            assert state["bruno"]["hp"] == state["bruno"]["max_hp"] == 500
            state = receive_until(guest, lambda m: m["t"] == "state" and m["phase"] == "countdown")
            assert state["boss"]["max_hp"] == 1500 and state["bruno"]["max_hp"] == 500
        ROOMS[first].task.cancel()
        ROOMS[second].task.cancel()
