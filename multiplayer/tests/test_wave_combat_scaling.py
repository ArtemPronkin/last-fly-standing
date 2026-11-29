import math
import random
import sys
from dataclasses import asdict
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[1]))
import game as g
from pickups import Effect, HEART, UPGRADES, WAVE_VALUE_MULTIPLIERS
from zhukov import TheoryQuestion, FlyingKeyboard


def fighting(boss="timur", wave=2, **settings):
    game = g.Game(random.Random(31))
    game.settings = g.RoomSettings().updated({"boss_type": boss, "boss_hp": 10000,
        "mentor_hp": 10000, "zhukov_hp": 10000, "player_hp": 100,
        "zhukov_speed": 0, "mentor_money_rate": 0, "heart_spawn_interval": 300,
        "upgrade_spawn_min": 300, "upgrade_spawn_max": 300, **settings})
    player = game.add_player("Host")
    game.start(player.id)
    game.tick(g.COUNTDOWN_SECONDS)
    game.settings = game.settings.updated({"boss_type": "waves"})
    game.wave = wave
    game.man_speed = 0
    game.spawn_timer = game.tongue_timer = game.zhukov_question_timer = 10000
    player.x, player.y = 10, game.man_y + 3
    return game, player


@pytest.mark.parametrize("source,key", WAVE_VALUE_MULTIPLIERS.items())
def test_independent_wave_growth_starts_at_base_and_compounds_without_rounding(source, key):
    game, _ = fighting()
    assert asdict(g.RoomSettings())[key] == 1.2
    for wave, expected in [(1, 10), (2, 12), (3, 14.4)]:
        game.wave = wave
        assert game.wave_value(10, source) == expected
    game.settings = game.settings.updated({key: 2})
    assert game.wave_value(10, source) == 40
    game.settings = game.settings.updated({key: 1})
    assert game.wave_value(10, source) == 10
    for value in (-1, 11, True, "1.2", math.nan, math.inf):
        with pytest.raises(ValueError):
            game.settings.updated({key: value})


def test_growth_is_safe_at_extreme_waves_and_supports_zero_and_decreasing_values():
    game, _ = fighting(wave=10**1000)
    assert game.wave_value(1, "arrow_damage") == g.MAX_SCALED_BOSS_HP
    game.settings = game.settings.updated({"arrow_damage_wave_multiplier": .5})
    assert game.wave_value(1, "arrow_damage") == 0
    game.settings = game.settings.updated({"arrow_damage_wave_multiplier": 0})
    assert game.wave_value(1, "arrow_damage") == 0
    game.wave = 1
    assert game.wave_value(1, "arrow_damage") == 1
    game.settings = game.settings.updated({"boss_type": "timur"})
    game.wave = 10
    assert game.wave_value(10, "eye_laser_dps") == 10


@pytest.mark.parametrize("source", ["arrow", "tongue", "mouth", "turnstile", "beam", "torpedo", "money", "question", "keyboard", "book", "bruno"])
def test_every_boss_damage_source_uses_its_wave_multiplier(source):
    game, player = fighting("zhukov" if source == "book" else "timur")
    if source == "arrow":
        game.arrows = [g.Arrow(*player.center, 0, 1, 0)]
        game._move_arrows(0)
    elif source == "tongue":
        game.tongue_tip = player.center
        game._tongue_catch()
    elif source == "mouth":
        player.x, player.y = game.mouth[0] - 3, game.mouth[1] - 2
        game._eat_at_mouth(player)
    elif source == "turnstile":
        game.turnstiles = [g.Turnstile(player.x, player.y + 1, 0, 1, 0)]
        game._move_turnstiles(0, {})
    elif source == "beam":
        player.y = 14
        game._damage_mentor_beams({})
    elif source == "torpedo":
        game.torpedoes = [g.Torpedo(*player.center, 0)]
        game._move_torpedoes(0, {})
    elif source == "money":
        game.settings = game.settings.updated({"mentor_money_rate": 1})
        player.x, player.y = game.man_x + 3, game.man_y + 5
        game._drain_mentor_money(1, {}, (game.man_x, game.man_y))
    elif source == "question":
        projectile = TheoryQuestion("?", *player.center, 0, 0, 0)
        game._sweep_zhukov_projectile(projectile, 0, {})
    elif source == "keyboard":
        game._sweep_zhukov_projectile(FlyingKeyboard(*player.center, 0, 0), 0, {})
    elif source == "book":
        player.x, player.y = 108, 28
        for _ in range(60):
            game.tick()
            if player.hp < 100:
                break
    else:
        game.bruno_active = True
        game.bruno_laser_firing = True
        game.bruno_x, game.bruno_y = 70, 0
        game._damage_bruno_lasers((player.center, player.center), {})
    assert player.hp == pytest.approx(100 - (.6 if source == "money" else 1.2))


@pytest.mark.parametrize("kind,dps", [("eye_laser", 10), ("lightning", 10), ("cryo", 3)])
@pytest.mark.parametrize("wave,multiplier", [(2, 1.2), (3, 1.44)])
def test_beam_dps_and_damage_statistics_retain_fractional_growth(kind, dps, wave, multiplier):
    game, player = fighting(wave=wave, lightning_chain_damage=0)
    player.effects[kind] = Effect(game.elapsed + 10)
    before = game.boss_hp
    for _ in range(20):
        game.set_fire(player.id, True, game.man_x + 10, game.man_y + 4)
        game.tick(.05)
    assert before - game.boss_hp == pytest.approx(dps * multiplier)
    assert player.damage_dealt == pytest.approx(dps * multiplier)


def test_fire_burning_chain_and_nuke_each_apply_own_growth():
    game, player = fighting()
    player.effects["fire"] = Effect(game.elapsed + 10)
    game.attack(player.id, 200, player.center[1])
    assert [ball.damage for ball in game.balls] == [1.2]
    game.balls = [g.Ball(game.man_x - 1, game.man_y + 4, 70, 0, player.color, player.id, "fire", 1.2)]
    game._move_balls(.1)
    game.tick(1)
    assert player.damage_dealt == pytest.approx(1.2 + 3.6)
    before = game.boss_hp
    game._chain_lightning(player, "boss")
    assert before - game.boss_hp == pytest.approx(2.4)
    game.pickups.burns.clear()
    before = game.boss_hp
    UPGRADES["nuke"].collect(game, player)
    assert before - game.boss_hp == pytest.approx(2400)


def test_hearts_cloud_and_reanimation_scale_healing_and_cap_at_max_health():
    game, player = fighting()
    player.hp = 90
    HEART.collect(game, player)
    assert player.hp == 91.2
    player.effects["healing_cloud"] = Effect(game.elapsed + 10)
    game.tick(1)
    assert player.hp == 91.8
    player.hp = 99.5
    HEART.collect(game, player)
    assert player.hp == 100
    ally = game.add_player("Ally")
    ally.participated = True
    assert UPGRADES["revive"].collect(game, player)
    assert ally.alive and ally.hp == 1.2
    game._eliminate(ally, "down")
    game.settings = game.settings.updated({"revive_heal_wave_multiplier": 0})
    assert not UPGRADES["revive"].available(game)
    assert not UPGRADES["revive"].collect(game, player)


def lightning(game, player, aim):
    player.effects["lightning"] = Effect(game.elapsed + 10)
    assert game.set_fire(player.id, True, *aim)


def test_lightning_destroys_fast_turnstile_before_it_can_damage_player():
    game, player = fighting()
    player.y = 20
    lightning(game, player, (200, 22))
    gate = g.Turnstile(40, 12, 1000, 0, 1)
    game.turnstiles = [gate]
    game._move_turnstiles(.04, {})
    assert not game.turnstiles and player.hp == 100


def test_lightning_checks_visible_turnstile_parts_and_keeps_hollow_center_empty():
    game, player = fighting()
    player.x, player.y = 53, 19.5
    lightning(game, player, (56, 60))
    gate = g.Turnstile(50, 20, 0, 1, 0)
    game.turnstiles = [gate]
    game._move_turnstiles(0, {})
    assert gate in game.turnstiles
    assert game.set_fire(player.id, True, 50, 21.5)
    game._move_turnstiles(0, {})
    assert gate not in game.turnstiles


def test_extra_lightning_discharge_can_destroy_a_nearby_turnstile():
    game, player = fighting(lightning_chain_radius=100)
    gate = g.Turnstile(game.man_x + 23, game.man_y, 0, 1, 0)
    game.turnstiles = [gate]
    game._chain_lightning(player, "boss")
    assert gate not in game.turnstiles and game.pickups.arcs


def test_rotating_turnstile_sweeps_into_lightning_while_button_is_held():
    game, player = fighting()
    player.x, player.y = 53, 19.5
    game.turnstiles_active = True
    gate = g.Turnstile(50, 20, 0, 1, 0)
    game.turnstiles = [gate]
    lightning(game, player, (56, 60))
    game._move_turnstiles(0, {})
    assert gate in game.turnstiles
    for _ in range(30):
        game.set_fire(player.id, True, 56, 60)
        game.tick(.05)
        if gate not in game.turnstiles:
            break
    assert gate not in game.turnstiles


def test_turnstile_cannot_be_intercepted_by_a_player_it_already_killed():
    game, player = fighting()
    player.x, player.y, player.hp = 53, 19.5, 1
    lightning(game, player, (56, 60))
    gate = g.Turnstile(50, 20, 0, 1, 0)
    game.turnstiles = [gate]
    game._move_turnstiles(1, {})
    assert not player.alive and gate in game.turnstiles


def test_growth_resets_on_new_match_and_snapshot_stays_numeric():
    game, player = fighting(wave=3)
    assert game.scaled_setting("eye_laser_dps") == 14.4
    game._damage(player, player.max_hp, "down")
    game._resolve_round()
    assert game.start(player.id) and game.wave == 1
    assert game.scaled_setting("eye_laser_dps") == 10
    assert isinstance(game.snapshot()["settings"]["eye_laser_damage_wave_multiplier"], float)
