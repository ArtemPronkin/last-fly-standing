import math
import random
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[1]))
import game as g


def fighting(settings=None):
    game = g.Game(random.Random(17))
    game.settings = g.RoomSettings(boss_type="timur")
    host, guest = game.add_player("Host"), game.add_player("Guest")
    assert game.update_settings(host.id, {"boss_hp": 20, "bruno_hp": 3, "player_hp": 10,
                                          "mouth_damage": 0} | (settings or {})) is None
    assert game.start(host.id)
    game.tick(g.COUNTDOWN_SECONDS)
    game.man_speed = 0
    game.bruno_summoned = game.turnstiles_active = True
    game.bruno_hp = 0
    game.spawn_timer = game.tongue_timer = 10000
    host.x, host.y, guest.x, guest.y = 20, 45, 180, 45
    return game, host, guest


def hit_target(game, count):
    x, y = ((game.bruno_x + g.BRUNO_W / 2, game.bruno_y + g.BRUNO_H / 2)
            if game.bruno_active else (game.man_x + g.MAN_W / 2, game.man_y + g.MAN_H / 2))
    game.balls = [g.Ball(x, y, 1, 0, 0) for _ in range(count)]
    game.tick(0)


def final_fight(settings=None):
    game, host, guest = fighting(settings)
    hit_target(game, game.boss_hp)
    assert game.phase == g.CUTSCENE and game.scene == "turnstile_absorb"
    game.tick(g.ABSORPTION_SECONDS)
    assert game.scene == "final_intro" and game.bruno_active
    game.tick(g.FINAL_INTRO_SECONDS)
    assert game.phase == g.PLAYING and game.final_phase
    return game, host, guest


def test_zero_hp_interrupts_hits_and_freezes_players_but_not_existing_turnstiles():
    game, host, guest = fighting()
    host.x, host.y = 49, 11
    gate = g.Turnstile(50, 10, 20)
    game.turnstiles = [gate, g.Turnstile(-100, 10, 20)]
    assert game.dash(host.id)
    game.set_input(guest.id, 1, 0)
    hit_target(game, game.boss_hp + 10)
    assert game.boss_hp == 0 and game.final_phase and not game.turnstiles_active
    assert game.scene == "turnstile_absorb" and game.turnstiles == [gate]
    assert not game.balls and not game.arrows
    frozen = [(p.x, p.y, p.hp, p.stamina) for p in (host, guest)]
    boss_position = game.man_x, game.man_y
    music = game.music_elapsed
    old_gate_position = gate.x, gate.y, gate.angle
    for _ in range(30):
        for p in (host, guest):
            game.set_input(p.id, 1, -1)
            assert not game.attack(p.id, g.W / 2, g.H / 2) and not game.dash(p.id)
            assert not game._damage(p, 10000, "immune while absorbing")
            assert p.dx == p.dy == p.dash_remaining == 0
        game.tick()
    assert [(p.x, p.y, p.hp, p.stamina) for p in (host, guest)] == frozen
    assert (game.man_x, game.man_y) == boss_position
    assert (gate.x, gate.y, gate.angle) != old_gate_position
    assert 0 < game.boss_hp < game.boss_max_hp
    assert len(game.turnstiles) == 1
    assert game.music_elapsed > music and game.snapshot()["music"]["playing"]


@pytest.mark.parametrize("with_gates", [False, True])
def test_absorption_heals_fully_then_summons_fresh_bruno_even_with_no_gates(with_gates):
    game, host, guest = fighting()
    if with_gates:
        game.turnstiles = [g.Turnstile(130, 20, 20), g.Turnstile(40, 30, 20)]
    hit_target(game, game.boss_hp)
    assert game.snapshot()["boss"]["absorbing"]
    game.tick(g.ABSORPTION_SECONDS / 2)
    assert game.boss_hp == game.boss_max_hp / 2
    game.tick(g.ABSORPTION_SECONDS / 2)
    assert game.scene == "final_intro" and game.message == "НАКОНЕЦ-ТО ПРО МЕНЯ НЕ ЗАБЫЛИ"
    assert game.boss_hp == game.boss_max_hp
    assert game.bruno_hp == game.bruno_max_hp and game.bruno_active
    assert not game.turnstiles and not game.absorption_origins
    assert not game.snapshot()["boss"]["writing"]
    assert not game.attack(host.id, g.W / 2, g.H / 2) and not game.dash(guest.id)
    game.tick(g.FINAL_INTRO_SECONDS)
    assert game.phase == g.PLAYING and game.final_phase and not game.scene
    assert game.tongue_timer == pytest.approx(3)
    assert game.attack(host.id, g.W / 2, g.H / 2) and game.dash(guest.id)


def test_final_bosses_move_and_attack_together_with_arrows_but_no_turnstiles():
    game, host, guest = final_fight()
    game.man_speed = g.MAN_SPEED
    game.bruno_laser_cooldown = 5
    game.set_input(host.id, 1, 0)
    positions = game.man_x, game.man_y, game.bruno_x, host.x
    game.tick(0.1)
    assert (game.man_x, game.man_y) != positions[:2]
    assert game.bruno_x != positions[2] and host.x > positions[3]
    game.bruno_x = (g.W - g.BRUNO_W) / 2
    game.bruno_laser_cooldown = game.tongue_timer = 0
    game.tick(0.7)
    assert game.bruno_laser_firing
    assert game.tongue_state in ("extend", "hold")
    assert game.snapshot()["face"] == "tongue"
    assert game.arrows and not game.turnstiles
    game._spawn_turnstiles(100)
    assert not game.turnstiles
    # Subsequent tongue cycles use the ordinary, configurable cooldown.
    game.tongue_state, game.tongue_timer = "retract", 0
    game._update_tongue(0)
    assert game.tongue_timer == pytest.approx(3)


@pytest.mark.parametrize("elapsed", [0, 30, 120, 10000])
@pytest.mark.parametrize("speed,frequency", [(1, 1), (3, 4), (10, 10)])
def test_final_arrows_use_configured_maxima_immediately_without_ramp_or_jitter(elapsed, speed, frequency):
    game, _, _ = final_fight({"arrow_speed_multiplier": speed, "arrow_spawn_multiplier": frequency,
                              "arrow_ramp_seconds": 3600})
    game.elapsed = elapsed
    gap = g.ARROW_START_GAP / frequency
    assert game.spawn_timer == pytest.approx(gap)
    game.tick(gap - 1e-6)
    assert not game.arrows
    game.tick(2e-6)
    assert len(game.arrows) == 1 and game.arrows[0].speed == pytest.approx(g.ARROW_START_SPEED * speed)
    assert game.spawn_timer == pytest.approx(gap - 1e-6)
    game.tick(gap)
    assert len(game.arrows) == 2
    assert all(arrow.speed == pytest.approx(g.ARROW_START_SPEED * speed) for arrow in game.arrows)
    assert game.spawn_timer == pytest.approx(gap - 1e-6)


@pytest.mark.parametrize("scene", ["turnstile_absorb", "final_intro"])
def test_final_arrows_do_not_spawn_during_cutscenes(scene):
    game, _, _ = fighting()
    hit_target(game, game.boss_hp)
    if scene == "final_intro":
        game.tick(g.ABSORPTION_SECONDS)
    game.spawn_timer = 0
    game._spawn_arrows(100)
    game.tick(0.1)
    assert game.scene == scene and not game.arrows


def test_final_arrows_continue_after_bruno_is_defeated_and_dash_blocks_their_damage():
    game, host, _ = final_fight({"arrow_damage": 2})
    hit_target(game, game.bruno_hp)
    game.tick(g.ARROW_START_GAP)
    assert game.phase == g.PLAYING and not game.bruno_active and game.arrows
    arrow = g.Arrow(host.x + 2, host.y + 1, 0)
    game.arrows = [arrow]
    assert game.dash(host.id)
    game.tick(0)
    assert host.hp == 10 and not arrow.hit_players
    host.dash_remaining = 0
    game.tick(0)
    assert host.hp == 8 and host.id in arrow.hit_players


def test_final_bruno_death_keeps_timur_fight_running_then_final_victory_does_not_revive_again():
    game, host, _ = final_fight()
    hit_target(game, game.bruno_hp)
    assert game.phase == g.PLAYING and not game.bruno_active and not game.scene
    assert game.boss_hp == game.boss_max_hp and not game.bruno_laser_firing
    hit_target(game, game.boss_hp + 10)
    assert game.phase == g.MATCH_OVER and game.boss_hp == 0 and not game.balls
    assert not game.snapshot()["music"]["playing"]
    assert game.start(host.id)
    assert not game.final_phase and not game.bruno_active and not game.turnstiles_active
    assert not game.absorption_origins and game.boss_hp == game.boss_max_hp


def test_defeating_timur_first_still_requires_finishing_bruno():
    game, host, _ = final_fight()
    game.boss_hp = 0
    game._resolve_round()
    assert game.phase == g.PLAYING and game.bruno_active
    assert game.attack(host.id, g.W / 2, g.H / 2)
    hit_target(game, game.bruno_hp)
    assert game.phase == g.MATCH_OVER


@pytest.mark.parametrize("scene", ["turnstile_absorb", "final_intro"])
def test_disconnect_during_final_scenes_ends_attempt_without_false_victory(scene):
    game, host, guest = fighting()
    hit_target(game, game.boss_hp)
    if scene == "final_intro":
        game.tick(g.ABSORPTION_SECONDS)
    game.disconnect(host.id)
    game.disconnect(guest.id)
    game.tick()
    assert game.phase == g.ROUND_OVER and not game.scene
    assert not game.turnstiles and not game.absorption_origins
    assert game.reconnect(host.token) is host
    assert game.start(host.id)
    assert not game.final_phase and not game.bruno_active


@pytest.mark.parametrize("key", ["tongue_cooldown", "turnstile_tongue_cooldown"])
@pytest.mark.parametrize("value", [True, "1", -1, 61, math.nan, math.inf])
def test_invalid_tongue_cooldowns_are_rejected_atomically(key, value):
    game = g.Game()
    game.settings = g.RoomSettings(boss_type="timur")
    host = game.add_player("Host")
    settings = game.settings
    assert game.update_settings(host.id, {key: value, "boss_hp": 100}) == "invalid"
    assert game.settings == settings


def test_fixed_tongue_cooldown_and_phase_specific_settings():
    game = g.Game()
    game.settings = g.RoomSettings(boss_type="timur")
    host = game.add_player("Host")
    assert game.update_settings(host.id, {"tongue_cooldown": 2,
                                          "turnstile_tongue_cooldown": 0.1}) is None
    assert game._tongue_wait() == 2
    game.turnstiles_active = True
    assert game._tongue_wait() == 0.1
    game.turnstiles_active = False
    game.final_phase = True
    assert game._tongue_wait() == 2
