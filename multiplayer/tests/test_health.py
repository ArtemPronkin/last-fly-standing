import random
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[1]))
import game as g


def fighting(settings=None):
    game = g.Game(random.Random(4))
    game.settings = g.RoomSettings(boss_type="timur")
    host = game.add_player("Host")
    guest = game.add_player("Guest")
    if settings:
        assert game.update_settings(host.id, settings) is None
    game.start(host.id)
    game.tick(g.COUNTDOWN_SECONDS)
    game.man_speed = 0
    game.spawn_timer = game.tongue_timer = 10000
    host.x, host.y = 40, 10
    guest.x, guest.y = 10, 45
    return game, host, guest


def hit_arrow(game, player, speed=0.01):
    arrow = g.Arrow(player.x + 2, player.y + 1, speed)
    game.arrows.append(arrow)
    game.tick()
    return arrow


def test_default_three_hp_and_only_third_separate_arrow_eliminates_player():
    game, host, guest = fighting()
    assert host.hp == host.max_hp == guest.hp == guest.max_hp == 3
    hit_arrow(game, host)
    assert host.hp == 2 and host.alive
    hit_arrow(game, host)
    assert host.hp == 1 and host.alive
    hit_arrow(game, host)
    assert host.hp == 0 and not host.alive and guest.alive
    assert game.phase == g.PLAYING and not game.attack(host.id, g.W / 2, g.H / 2)


def test_one_arrow_deals_damage_once_despite_tail_and_many_ticks():
    game, host, _ = fighting()
    arrow = hit_arrow(game, host)
    for _ in range(30):
        game.tick()
    assert host.hp == 2 and arrow.hit_players == {host.id}
    assert game.attack(host.id, g.W / 2, g.H / 2)  # Nonfatal damage leaves controls usable.


def test_one_arrow_can_damage_multiple_players_once_each():
    game, host, guest = fighting()
    guest.x, guest.y = host.x, host.y
    arrow = hit_arrow(game, host)
    for _ in range(10):
        game.tick()
    assert host.hp == guest.hp == 2
    assert arrow.hit_players == {host.id, guest.id}


def test_three_distinct_simultaneous_arrows_are_three_hits():
    game, host, _ = fighting()
    game.arrows = [g.Arrow(host.x + 2, host.y + 1, 0.01) for _ in range(3)]
    game.tick()
    assert host.hp == 0 and not host.alive


def test_single_tongue_strike_only_damages_once_and_next_strike_can_damage_again():
    game, host, _ = fighting()
    game.tongue_tip = host.center
    for _ in range(40):
        game._tongue_catch()
    assert host.hp == 2 and host.alive
    game.tongue_state, game.tongue_timer = "idle", 0
    game._update_tongue(0)
    assert game.tongue_state == "warn"
    game.tongue_tip = host.center
    game._tongue_catch()
    assert host.hp == 1 and host.alive


def test_mouth_damages_once_per_entry_even_when_stationary_inside_it():
    game, host, _ = fighting()
    mx, my = game.mouth
    host.x, host.y = mx - 3, my - 1
    for _ in range(30):
        game.tick()
    assert host.hp == 2 and host.in_mouth and host.alive
    host.x -= 20
    game.tick()
    assert not host.in_mouth
    host.x += 20
    game.tick()
    assert host.hp == 1 and host.alive


def test_nonfatal_mouth_hit_does_not_block_flight_through_timur():
    game, host, _ = fighting()
    mx, my = game.mouth
    host.x, host.y = mx - 20, my - 1
    host.dx = 1
    game.tick(1)
    assert host.x == pytest.approx(mx + 18)
    assert host.hp == 2 and host.alive and not host.in_mouth


@pytest.mark.parametrize("source", ["arrow", "tongue", "mouth"])
@pytest.mark.parametrize("damage,expected", [(0, 5), (2, 3), (10000, 0)])
def test_each_hazard_uses_its_own_room_damage(source, damage, expected):
    game, host, guest = fighting({"player_hp": 5, source + "_damage": damage})
    if source == "arrow":
        hit_arrow(game, host)
    elif source == "tongue":
        game.tongue_tip = host.center
        game._tongue_catch()
    else:
        host.x, host.y = game.mouth[0] - 3, game.mouth[1] - 1
        game.tick()
    assert host.hp == expected and host.alive == (expected > 0)
    assert guest.hp == 5


@pytest.mark.parametrize("key", ["player_hp", "arrow_damage", "tongue_damage", "mouth_damage"])
@pytest.mark.parametrize("value", [True, "3", -1, 10001, 1.5, float("nan"), float("inf")])
def test_health_settings_reject_bad_values(key, value):
    game, host, _ = fighting()
    game.phase = g.MATCH_OVER
    old_settings = game.settings
    assert game.update_settings(host.id, {key: value}) == "invalid"
    assert game.settings == old_settings


def test_player_hp_cannot_be_zero():
    game, host, _ = fighting()
    game.phase = g.MATCH_OVER
    assert game.update_settings(host.id, {"player_hp": 0}) == "invalid"


def test_retry_and_rematch_restore_full_health_and_clear_hit_tracking():
    game, host, guest = fighting({"player_hp": 7})
    hit_arrow(game, host)
    host.in_mouth = True
    game.tongue_hit_players.add(host.id)
    game._eliminate(host, "down")
    game._eliminate(guest, "down")
    game.tick()
    assert game.phase == g.ROUND_OVER
    game.tick(10)
    assert game.phase == g.ROUND_OVER
    assert game.start(host.id)
    assert game.phase == g.COUNTDOWN and host.hp == guest.hp == 7
    assert not host.in_mouth and host.hit_until == 0 and not game.tongue_hit_players
    game.phase = g.MATCH_OVER
    assert game.update_settings(host.id, {"player_hp": 9}) is None
    assert host.hp == 7  # A finished attempt retains its actual state.
    assert game.start(host.id)
    assert host.hp == guest.hp == host.max_hp == 9


def test_reconnect_keeps_health_and_does_not_revive_a_disconnected_player():
    game, host, _ = fighting()
    hit_arrow(game, host)
    game.disconnect(host.id)
    assert host.hp == 0 and not host.alive
    assert game.reconnect(host.token) is host
    assert host.hp == 0 and not host.alive


def test_snapshot_reports_actual_health_and_hit_feedback_then_clears_flash():
    game, host, _ = fighting()
    hit_arrow(game, host)
    state = next(p for p in game.snapshot()["players"] if p["id"] == host.id)
    assert state["hp"] == 2 and state["max_hp"] == 3 and state["hit"]
    for _ in range(10):
        game.tick()
    state = next(p for p in game.snapshot()["players"] if p["id"] == host.id)
    assert state["hp"] == 2 and not state["hit"]


def test_health_survives_both_bruno_scenes_and_damage_is_blocked_on_pause():
    game, host, _ = fighting()
    hit_arrow(game, host)
    for scene, seconds in [("bruno_intro", g.BRUNO_INTRO_SECONDS),
                           ("bruno_outro", g.BRUNO_OUTRO_SECONDS)]:
        game._begin_scene(scene)
        assert not game._damage(host, 1, "paused")
        game.tick(seconds)
        if scene == "bruno_outro":
            assert game.scene == "turnstile_intro"
            game.tick(g.TURNSTILE_INTRO_SECONDS)
        assert host.hp == 2 and host.alive and game.phase == g.PLAYING
