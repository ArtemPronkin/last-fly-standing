import math
import random
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[1]))
import game as g
from pickups import Effect, Pickup, UPGRADES, UPGRADE_LIMITS
from zhukov import TheoryQuestion


def fighting(boss="timur", **settings):
    game = g.Game(random.Random(19))
    game.settings = g.RoomSettings().updated({
        "boss_type": boss, "boss_hp": 10000, "mentor_hp": 10000, "zhukov_hp": 10000,
        "mouth_damage": 0, "tongue_damage": 0, "arrow_damage": 0,
        "mentor_beam_damage": 0, "mentor_torpedo_damage": 0, "mentor_money_rate": 0,
        "zhukov_speed": 0, "zhukov_book_damage": 0, "zhukov_question_damage": 0,
        "zhukov_keyboard_damage": 0, "heart_spawn_interval": 300,
        "upgrade_spawn_min": 300, "upgrade_spawn_max": 300, **settings,
    })
    player, ally = game.add_player("Host"), game.add_player("Ally")
    game.start(player.id)
    game.tick(g.COUNTDOWN_SECONDS)
    game.man_speed = 0
    game.tongue_timer = game.spawn_timer = game.zhukov_question_timer = 10000
    player.x, player.y = 10, 20
    ally.x, ally.y = 180, 50
    return game, player, ally


def grant(game, player, kind):
    item = Pickup(game.pickups.next_id, kind, *player.center, game.elapsed + 30)
    game.pickups.next_id += 1
    game.pickups.items.append(item)
    game.tick(g.TICK)
    return item


def test_hearts_really_expire_at_three_seconds_and_lifetime_is_configurable():
    game, _, _ = fighting()
    game.pickups.spawn(game, "heart")
    heart = game.pickups.items[0]
    assert heart.expires_at == pytest.approx(game.elapsed + 3)
    game.tick(2.99)
    assert heart in game.pickups.items
    game.tick(.01)
    assert heart not in game.pickups.items
    game.settings = game.settings.updated({"heart_lifetime": .5})
    game.pickups.spawn(game, "heart")
    game.tick(.5)
    assert not game.pickups.items


def test_swarm_fires_three_parallel_owned_shots_and_expires():
    game, player, _ = fighting(swarm_duration=.2, swarm_damage_multiplier=2)
    grant(game, player, "swarm")
    assert len(game.snapshot()["players"][0]["companions"]) == 2
    assert game.attack(player.id, 200, 22)
    assert len(game.balls) == 3
    assert [ball.damage for ball in game.balls] == [1, 2, 2]
    assert all(ball.owner_id == player.id for ball in game.balls)
    assert len({(ball.vx, ball.vy) for ball in game.balls}) == 1
    game.tick(.21)
    assert not game.snapshot()["players"][0]["companions"]


@pytest.mark.parametrize("weapon", ["eye_laser", "lightning", "cryo"])
def test_swarm_duplicates_continuous_weapons_and_credits_owner(weapon):
    game, player, _ = fighting(lightning_chain_damage=0)
    game.man_x, game.man_y = 70, 10
    grant(game, player, "swarm")
    grant(game, player, weapon)
    before = game.boss_hp
    for _ in range(20):
        game.set_fire(player.id, True, 80, 22)
        game.tick(.05)
    dps = getattr(game.settings, {"eye_laser": "eye_laser_dps", "lightning": "lightning_dps", "cryo": "cryo_dps"}[weapon])
    assert before - game.boss_hp == pytest.approx(dps * 3, abs=1)
    assert player.damage_dealt == before - game.boss_hp


def test_fire_changes_projectile_and_refreshes_burning_without_stacking():
    game, player, _ = fighting(burn_dps=4, burn_duration=1)
    grant(game, player, "fire")
    assert game.attack(player.id, 200, 22)
    assert game.balls[0].kind == "fire"
    game.balls.clear()
    game.balls.append(g.Ball(game.man_x - 1, game.man_y + 4, 70, 0, player.color, player.id, "fire", 2))
    game._move_balls(.1)
    assert game.boss_hp == game.boss_max_hp - 2
    game.tick(.5)
    assert player.damage_dealt == 4
    game.pickups.ignite(game, "boss", player.id)
    game.tick(.5)
    assert player.damage_dealt == 6
    assert len(game.pickups.burns) == 1
    game.tick(.5)
    assert player.damage_dealt == 8 and not game.pickups.burns


def test_burning_survives_owner_death_but_cannot_cross_a_cutscene():
    game, player, _ = fighting(burn_dps=10)
    game.pickups.ignite(game, "boss", player.id)
    game._eliminate(player, "down")
    game.tick(.2)
    assert player.damage_dealt == 2
    game._begin_scene("bruno_intro")
    assert not game.pickups.burns
    game.tick(1)
    assert player.damage_dealt == 2


def test_new_weapon_replaces_previous_one_but_keeps_support_and_swarm():
    game, player, _ = fighting(cryo_duration=.1)
    for kind in ("swarm", "shield", "coffee", "fire", "cryo"):
        grant(game, player, kind)
    assert "fire" not in player.effects and "cryo" in player.effects
    assert {"swarm", "shield", "coffee"} <= player.effects.keys()
    game.tick(.11)
    assert game._weapon_kind(player) == "normal"


def test_umbrella_keeps_its_duration_when_switching_weapons():
    game, player, _ = fighting()
    grant(game, player, "umbrella")
    expires_at = player.effects["umbrella"].expires_at
    assert expires_at == pytest.approx(game.elapsed + 15)
    grant(game, player, "fire")
    grant(game, player, "cryo")
    assert player.effects["umbrella"].expires_at == expires_at
    assert "cryo" in player.effects and "fire" not in player.effects


def test_cloud_heals_allies_in_half_hearts_caps_health_and_does_not_stack():
    game, player, ally = fighting()
    ally.x, ally.y = player.x + 5, player.y
    player.hp, ally.hp = 1, 2
    grant(game, player, "healing_cloud")
    game.tick(1)
    assert player.hp == 1.5 and ally.hp == 2.5
    grant(game, ally, "healing_cloud")
    game.tick(1)
    assert player.hp == 2 and ally.hp == 3
    player.hp = 2.75
    game.tick(1)
    assert player.hp == 3
    game._eliminate(ally, "down")
    game.tick(1)
    assert ally.hp == 0 and not ally.alive


def test_fast_fly_crossing_cloud_receives_only_time_spent_inside():
    game, player, ally = fighting(healing_cloud_radius=4, healing_cloud_regen=25, player_speed=200)
    player.x, player.y = 90, 20
    ally.x, ally.y, ally.hp = 70, 20, 1
    grant(game, player, "healing_cloud")
    game.set_input(ally.id, 1, 0)
    game.tick(.2)
    assert .5 <= ally.hp - 1 <= 1.5


def test_coffee_refills_stamina_and_doubles_only_configured_regen_for_exact_duration():
    game, player, _ = fighting(coffee_duration=.15)
    player.stamina = 0
    grant(game, player, "coffee")
    assert player.stamina == player.max_stamina
    player.stamina = 0
    game.tick(.15)
    assert player.stamina == pytest.approx(3)
    game.tick(.05)
    assert player.stamina == pytest.approx(3.5)


def test_reanimation_only_offers_dead_connected_participants_and_uses_random_choice():
    game, player, ally = fighting()
    spectator = game.add_player("Spectator")
    assert not UPGRADES["revive"].available(game)
    game._eliminate(ally, "down")
    assert UPGRADES["revive"].available(game)
    grant(game, player, "revive")
    assert ally.alive and ally.hp == 1
    assert not spectator.alive and not UPGRADES["revive"].available(game)
    game.disconnect(ally.id)
    assert not UPGRADES["revive"].available(game)


def test_reanimation_randomly_chooses_between_dead_allies_and_removes_stale_drops():
    game, player, ally = fighting()
    other = game.add_player("Other")
    other.participated = True
    chosen = set()
    for _ in range(20):
        game._eliminate(ally, "down")
        game._eliminate(other, "down")
        UPGRADES["revive"].collect(game, player)
        chosen.update(p.id for p in (ally, other) if p.alive)
    assert chosen == {ally.id, other.id}
    ally.alive = other.alive = True
    item = Pickup(999, "revive", 150, 0, game.elapsed + 30)
    game.pickups.items.append(item)
    game.tick(g.TICK)
    assert item not in game.pickups.items


def test_global_slow_halves_projectiles_and_boss_movement_but_not_players():
    game, player, _ = fighting()
    grant(game, player, "time_slow")
    arrow = g.Arrow(0, 0, 20, 1, 0)
    game.arrows.append(arrow)
    game._move_arrows(.2)
    assert arrow.x == pytest.approx(2)
    question = TheoryQuestion("JAVA", 0, 5, 20, 0, 0)
    game._sweep_zhukov_projectile(question, .2, {})
    assert question.x == pytest.approx(2)
    torpedo = g.Torpedo(30, 0, 0)
    game.torpedoes.append(torpedo)
    game._move_torpedoes(.2, {})
    assert torpedo.x == pytest.approx(33.6)
    game.man_speed = 9
    before = game.man_x, game.man_y
    game._move_man(.2)
    assert math.hypot(game.man_x - before[0], (game.man_y - before[1]) * 2) == pytest.approx(.9)
    x = player.x
    game.set_input(player.id, 1, 0)
    game._move_flies(.2)
    assert player.x - x == pytest.approx(7.6)


def test_global_slow_outlives_collector_and_expires_between_ticks():
    game, player, _ = fighting(time_slow_duration=.1)
    grant(game, player, "time_slow")
    game._eliminate(player, "down")
    game.tick(.05)
    assert game.snapshot()["world_effects"]
    game.tick(.06)
    assert not game.snapshot()["world_effects"]


@pytest.mark.parametrize("boss,speed", [("timur", 9), ("mentor", 9), ("zhukov", 18)])
def test_time_slow_changes_movement_in_every_encounter(boss, speed):
    game, player, _ = fighting(boss, zhukov_speed=18)
    grant(game, player, "time_slow")
    game.man_speed = 9
    before = game.man_x, game.man_y
    game.tick(.1)
    distance = math.hypot(game.man_x - before[0], (game.man_y - before[1]) * 2)
    assert distance == pytest.approx(speed * .1 * .5)


def test_bruno_has_independent_cold_and_obeys_global_slow():
    game, player, _ = fighting()
    grant(game, player, "time_slow")
    game.bruno_x = 10
    game._move_bruno(.1)
    assert game.bruno_x == pytest.approx(11.1)
    game.pickups.frozen["bruno"] = game.elapsed + 2
    game._move_bruno(.1)
    assert game.bruno_x == pytest.approx(11.32)
    assert game._boss_slow("boss") == .5


def test_zero_reanimation_weight_prevents_spawning_even_with_dead_ally():
    game, player, ally = fighting(revive_drop_weight=0)
    game._eliminate(ally, "down")
    assert UPGRADES["revive"].available(game)
    for _ in range(200):
        game.pickups.upgrade_timer = 0
        game.pickups.tick(game, .001, {})
        assert all(item.kind != "revive" for item in game.pickups.items)
        game.pickups.items.clear()


def test_burning_crossing_stage_threshold_stops_rest_of_large_tick():
    game, player, _ = fighting(burn_dps=60)
    game.boss_hp = game.boss_max_hp // 2 + 1
    game.pickups.ignite(game, "boss", player.id)
    game.tick(1)
    assert game.phase == g.CUTSCENE and game.scene == "bruno_intro"
    assert player.damage_dealt == 2 and not game.pickups.burns
    hp = game.boss_hp
    game.tick(1)
    assert game.boss_hp == hp


def test_cryo_slows_boss_by_ninety_percent_and_does_not_multiply_global_slow():
    game, player, _ = fighting()
    grant(game, player, "cryo")
    assert game.set_fire(player.id, True, game.man_x + 10, game.man_y + 4)
    game.tick(.1)
    assert "boss" in game.pickups.frozen and game.snapshot()["boss"]["frozen"]
    game.set_fire(player.id, False)
    grant(game, player, "time_slow")
    assert game._boss_slow() == pytest.approx(.1)
    game.man_speed = 9
    before = game.man_x, game.man_y
    game.tick(.2)
    assert math.hypot(game.man_x - before[0], (game.man_y - before[1]) * 2) == pytest.approx(.18)


@pytest.mark.parametrize("kind", ["arrow", "question", "torpedo"])
def test_lightning_sweeps_and_destroys_projectiles_even_far_from_player(kind):
    game, player, _ = fighting(lightning_chain_damage=0, lightning_dps=0)
    game.man_x, game.man_y = 90, 40
    grant(game, player, "lightning")
    assert game.set_fire(player.id, True, 200, 22)
    if kind == "arrow":
        projectile = g.Arrow(40, 16, 400, 0, 1)
        game.arrows.append(projectile)
        game._move_arrows(.1)
        assert projectile not in game.arrows
    elif kind == "question":
        projectile = TheoryQuestion("JAVA", 50, 18, 0, 100, 0)
        assert game._sweep_zhukov_projectile(projectile, .1, {})[0] == "consumed"
    else:
        projectile = g.Torpedo(50, 18, math.pi / 2)
        game.torpedoes.append(projectile)
        game._move_torpedoes(.3, {})
        assert projectile not in game.torpedoes


def test_chain_jumps_to_second_final_boss_only_within_configured_range():
    game, player, _ = fighting(lightning_chain_radius=50, lightning_chain_damage=7)
    game.bruno_active = game.final_phase = True
    game.man_x, game.man_y, game.bruno_x, game.bruno_y = 90, 20, 110, 20
    hp = game.bruno_hp
    game._chain_lightning(player, "boss")
    assert game.bruno_hp == hp - 7 and player.damage_dealt == 7
    assert game.pickups.arcs
    game.bruno_x = 180
    game._chain_lightning(player, "boss")
    assert game.bruno_hp == hp - 7


def test_effects_and_shared_timers_freeze_in_scenes_and_reset_on_new_wave():
    game, player, _ = fighting()
    for kind in ("swarm", "coffee", "healing_cloud", "time_slow", "lightning"):
        grant(game, player, kind)
    remaining = {key: effect.expires_at - game.elapsed for key, effect in player.effects.items()}
    slow = game.pickups.slow_until - game.elapsed
    game._begin_scene("bruno_intro")
    game.tick(1)
    assert {key: effect.expires_at - game.elapsed for key, effect in player.effects.items()} == remaining
    assert game.pickups.slow_until - game.elapsed == slow
    assert not game.set_fire(player.id, True, 100, 20)
    game._begin_wave()
    assert not player.effects and game.pickups.slow_until == 0 and not game.pickups.burns


@pytest.mark.parametrize("key", UPGRADE_LIMITS)
def test_new_setting_boundaries_reject_invalid_values_atomically(key):
    settings = g.RoomSettings()
    low, high = UPGRADE_LIMITS[key]
    for invalid in (low - 1, high + 1, True, "1", math.nan):
        with pytest.raises(ValueError):
            settings.updated({key: invalid})
    settings.updated({key: low})
    settings.updated({key: high})
