import random
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[1]))
import game as g
from encounters import Encounter, WaveRotation
from reward_helpers import choose_rewards


def fighting(seed=8, players=2):
    game = g.Game(random.Random(seed))
    group = [game.add_player(f"P{i}") for i in range(players)]
    assert game.settings.boss_type == "waves"
    assert game.update_settings(group[0].id, {"boss_hp": 1, "mentor_hp": 1, "zhukov_hp": 1,
                                            "krios_hp": 1, "mouth_damage": 0}) is None
    assert game.start(group[0].id)
    game.tick(g.COUNTDOWN_SECONDS)
    game.man_speed = 0
    return game, group


def defeat_boss(game):
    finish_boss(game)
    assert game.phase == g.UPGRADING
    choose_rewards(game)


def finish_boss(game):
    width, height = game.boss_size
    if game.boss_type == "krios":
        game._damage_boss("boss", game.boss_hp)
        game._resolve_round()
        game.tick(0)
        return
    def shoot():
        game.balls = [g.Ball(game.man_x + width / 2, game.man_y + height / 2, 1, 0, 0)
                      for _ in range(game.boss_hp + 10)]
        game.tick(0)
    # Timur's internal phases are covered separately below and in test_final_phase.
    if game.boss_type == "timur":
        game.final_phase = True
    shoot()
    if game.scene == "zhukov_vu_intro":
        game.tick(g.VU_INTRO_SECONDS)
        shoot()
    if game.scene == "zhukov_death":
        game.tick(g.DEATH_SECONDS)


def test_many_cycles_each_contain_every_boss_once_and_can_change_order():
    game, _ = fighting()
    order = []
    for number in range(1, 10 * len(g.ENCOUNTERS) + 1):
        order.append(game.boss_type)
        assert game.wave == number and game.waves_cleared == number - 1
        defeat_boss(game)
        assert game.phase == g.COUNTDOWN and game.wave == number + 1
        assert game.waves_cleared == number and not game.balls
        assert game.round == 1
        game.tick(g.COUNTDOWN_SECONDS)
    size = len(g.ENCOUNTERS)
    cycles = [tuple(order[i:i + size]) for i in range(0, len(order), size)]
    assert all(set(cycle) == set(g.ENCOUNTERS) for cycle in cycles)
    assert len(set(cycles)) > 1


def test_revival_includes_dead_late_and_reconnected_players_but_not_disconnected():
    game, (host, guest) = fighting()
    game._eliminate(guest, "down")
    late = game.add_player("Late")
    away = game.add_player("Away")
    game.disconnect(away.id)
    game.disconnect(guest.id)
    assert game.reconnect(guest.token) is guest and not guest.alive
    host.hp = 1
    host.stamina = 0
    host.stunned_until = 100
    host.next_attack_at = 100
    host.dash_remaining = 1
    host.dx = 1
    old_max = game.boss_max_hp
    defeat_boss(game)
    assert old_max == 2 and game.boss_max_hp == 4
    for player in (host, guest, late):
        assert player.alive and player.hp == player.max_hp == game.settings.player_hp
        assert player.stamina == player.max_stamina
        assert player.dx == player.dy == player.dash_remaining == player.stunned_until == 0
        assert player.next_attack_at == player.hit_until == 0
    assert not away.alive and away.hp == 0


def test_wave_countdown_blocks_damage_shots_and_dash_then_resumes():
    game, (host,) = fighting(players=1)
    defeat_boss(game)
    assert game.phase == g.COUNTDOWN
    position = host.x, host.y
    game.set_input(host.id, 1, 0)
    assert not game.attack(host.id, 0, 0) and not game.dash(host.id)
    assert not game._damage(host, 100, "countdown")
    game.tick(g.COUNTDOWN_SECONDS - .1)
    assert (host.x, host.y) == position
    game.tick(.1)
    assert game.phase == g.PLAYING
    game.tick(.1)
    assert host.x > position[0]
    assert game.attack(host.id, 0, 0)


def test_music_continues_across_waves_but_restarts_with_new_match():
    game, (host,) = fighting(players=1)
    seed, elapsed = game.music_seed, game.music_elapsed
    defeat_boss(game)
    assert game.music_seed == seed and game.music_elapsed >= elapsed
    game.tick(1)
    assert game.music_elapsed >= elapsed + 1
    game._eliminate(host, "down")
    game.tick(0)
    assert game.phase == g.ROUND_OVER
    assert game.start(host.id)
    assert game.music_seed != seed and game.music_elapsed == 0


def test_defeat_keeps_result_settings_do_not_reset_it_new_match_does():
    game, (host,) = fighting(players=1)
    defeat_boss(game)
    game._eliminate(host, "down")
    game.tick(0)
    assert game.phase == g.ROUND_OVER
    state = game.snapshot()
    assert state["wave"] == 2 and state["waves_cleared"] == 1
    for _ in range(3):
        game.tick(100)
    boss_type = game.boss_type
    assert game.update_settings(host.id, {"boss_type": "mentor", "mentor_hp": 9}) is None
    assert game.wave == 2 and game.waves_cleared == 1 and game.boss_type == boss_type
    assert game.update_settings(host.id, {"boss_type": "waves"}) is None
    assert game.start(host.id)
    assert game.wave == 1 and game.waves_cleared == 0
    assert len(game.rotation.remaining) == len(g.ENCOUNTERS) - 1


def test_timur_phases_and_both_final_bosses_are_one_wave():
    game, _ = fighting(seed=1, players=1)
    assert game.boss_type == "timur"
    game.boss_hp = game.boss_max_hp = 4
    game.balls = [g.Ball(game.man_x + 10, game.man_y + 5, 1, 0, 0) for _ in range(2)]
    game.tick(0)
    assert game.scene == "bruno_intro" and game.wave == 1
    game.tick(g.BRUNO_INTRO_SECONDS)
    game.bruno_hp = 0
    game.bruno_active = False
    game._begin_scene("bruno_outro")
    game.tick(g.BRUNO_OUTRO_SECONDS)
    game.tick(g.TURNSTILE_INTRO_SECONDS)
    game.boss_hp = 0
    game._resolve_round()
    assert game.scene == "turnstile_absorb" and game.wave == 1
    game.tick(g.ABSORPTION_SECONDS)
    game.tick(g.FINAL_INTRO_SECONDS)
    game.boss_hp = 0
    game._resolve_round()
    assert game.wave == 1 and game.phase == g.PLAYING
    game.bruno_active = False
    game._resolve_round()
    assert game.phase == g.UPGRADING and game.waves_cleared == 1
    choose_rewards(game)
    assert game.wave == 2 and game.waves_cleared == 1 and game.phase == g.COUNTDOWN
    assert not game.final_phase and not game.bruno_summoned and not game.turnstiles_active


def test_zhukov_death_finishes_once_after_full_animation_even_with_disconnect():
    game, (host, guest) = fighting(seed=4)
    assert game.boss_type == "zhukov"
    game.boss_hp = 0
    game._resolve_round()
    assert game.scene == "zhukov_death"
    game.disconnect(guest.id)
    game.tick(g.DEATH_SECONDS - .01)
    assert game.wave == 1 and game.waves_cleared == 0
    game._resolve_round()
    game.tick(.01)
    assert game.phase == g.UPGRADING
    choose_rewards(game)
    assert game.phase == g.COUNTDOWN and game.wave == 2 and game.waves_cleared == 1
    game._resolve_round()
    assert game.wave == 2 and game.waves_cleared == 1


def test_no_connected_players_cannot_start_a_new_wave_after_death_scene():
    game, (host,) = fighting(seed=4, players=1)
    assert game.boss_type == "zhukov"
    game.boss_hp = 0
    game._resolve_round()
    game.disconnect(host.id)
    game.tick(g.DEATH_SECONDS)
    assert game.phase == g.ROUND_OVER and game.wave == 1


def test_new_catalog_entry_automatically_joins_rotation_settings_and_snapshot(monkeypatch):
    calls = []
    def tick_test_boss(self, dt):
        calls.append(dt)
        self._move_balls(dt)
        self._resolve_round()
    monkeypatch.setattr(g.Game, "_tick_test_boss", tick_test_boss, raising=False)
    monkeypatch.setitem(g.ENCOUNTERS, "test_boss", Encounter("Test boss", (10, 8), "mentor_hp", "_tick_test_boss"))
    game, (host,) = fighting(players=1)
    seen = set()
    for _ in range(len(g.ENCOUNTERS)):
        seen.add(game.boss_type)
        defeat_boss(game)
        game.tick(g.COUNTDOWN_SECONDS)
    assert seen == set(g.ENCOUNTERS)
    assert game.settings.updated({"boss_type": "test_boss"}).boss_type == "test_boss"
    assert {boss["id"] for boss in game.snapshot()["encounters"]} == seen
    assert game.update_settings(host.id, {"boss_type": "test_boss"}) == "in_progress"
    game._clear_arena("test_boss")
    game.phase = g.PLAYING
    game.tick(.1)
    assert calls and game.boss_size == (10, 8)


@pytest.mark.parametrize("value", [None, [], {}, True, "unknown"])
def test_invalid_boss_id_is_rejected_atomically(value):
    game, (host,) = fighting(players=1)
    game._end_defeat()
    before = game.settings
    assert game.update_settings(host.id, {"player_hp": 7, "boss_type": value}) == "invalid"
    assert game.settings == before


def test_rotation_supports_single_registered_boss():
    rotation = WaveRotation()
    catalog = {"solo": Encounter("Solo", (1, 1), "boss_hp", "tick")}
    assert [rotation.next(random.Random(1), catalog) for _ in range(5)] == ["solo"] * 5


@pytest.mark.parametrize("boss_type", list(g.ENCOUNTERS))
@pytest.mark.parametrize("wave,expected", [(1, 300), (2, 360), (3, 432), (4, 519)])
def test_growth_scales_total_health_for_every_boss_at_each_wave(boss_type, wave, expected):
    game, _ = fighting(players=3)
    game.settings = game.settings.updated({"boss_hp": 100, "mentor_hp": 100,
                                           "zhukov_hp": 100, "krios_hp": 100})
    game.wave = wave - 1
    game.rotation.remaining = [boss_type]
    game._begin_wave()
    state = game.snapshot()
    assert game.boss_hp == state["boss"]["max_hp"] == expected
    assert state["settings"]["wave_boss_hp_growth"] == 20


@pytest.mark.parametrize("growth,wave,base,players,expected", [
    (20, 2, 1, 3, 4),        # Round the total, not each player's contribution.
    (20, 4, 7, 2, 25),       # No compounding of rounded health from prior waves.
    (10, 3, 100, 1, 121),    # Decimal arithmetic avoids ceil(121.00000000000001).
    (12.5, 3, 100, 2, 254),
    (0, 100, 100, 2, 200),
    (100, 3, 100, 2, 800),
])
def test_configured_growth_and_final_rounding(growth, wave, base, players, expected):
    game, _ = fighting(players=players)
    game.settings = game.settings.updated({"wave_boss_hp_growth": growth})
    game.wave = wave
    assert game._wave_boss_hp(base, players) == expected


def test_new_boss_uses_own_base_hp_and_current_wave_instead_of_previous_boss_hp():
    game, _ = fighting(players=2)
    game.settings = game.settings.updated({"boss_hp": 100, "mentor_hp": 25,
                                           "zhukov_hp": 60, "krios_hp": 100})
    game.rotation.remaining = ["mentor"]
    game._begin_wave()
    assert game.wave == 2 and game.boss_type == "mentor" and game.boss_max_hp == 60
    game.rotation.remaining = ["zhukov"]
    game._begin_wave()
    assert game.wave == 3 and game.boss_type == "zhukov" and game.boss_max_hp == 173


def test_growth_remains_fixed_within_wave_and_resets_on_new_match():
    game, group = fighting(players=2)
    game.settings = game.settings.updated({"boss_hp": 100, "mentor_hp": 100,
                                           "zhukov_hp": 100, "krios_hp": 100})
    game.wave = 3
    game._begin_wave()
    assert game.wave == 4 and game.boss_max_hp == 346
    game.add_player("Late")
    game.disconnect(group[1].id)
    assert game.boss_max_hp == 346
    game._end_defeat()
    assert game.start(group[0].id)
    assert game.wave == 1 and game.boss_max_hp == 200


def test_bruno_and_final_revivals_use_same_scaled_maxima_without_another_growth():
    game, _ = fighting(players=2)
    game.settings = game.settings.updated({"boss_hp": 100, "bruno_hp": 50})
    game.wave = 3
    game.rotation.remaining = ["timur"]
    game._begin_wave()
    assert (game.boss_max_hp, game.bruno_max_hp) == (346, 173)
    game.tick(g.COUNTDOWN_SECONDS)
    game.boss_hp = 0
    game.turnstiles_active = True
    game._resolve_round()
    assert game.scene == "turnstile_absorb"
    game.tick(g.ABSORPTION_SECONDS)
    assert (game.boss_hp, game.bruno_hp) == (346, 173)
    assert game.wave == 4


def test_distant_waves_keep_health_finite_and_exact_for_browser():
    game, _ = fighting(players=1)
    game.wave = 1000000
    assert game._wave_boss_hp(10000, 3) == 2**53 - 1
    game.settings = game.settings.updated({"boss_type": "mentor"})
    assert game._wave_boss_hp(10000, 3) == 30000


def test_websocket_clients_share_waves_and_restart_while_other_room_is_isolated():
    from fastapi.testclient import TestClient
    from app import ROOMS, app

    def receive(ws, predicate):
        for _ in range(120):
            state = ws.receive_json()
            if predicate(state):
                return state
        pytest.fail("Expected room state was not received")

    with TestClient(app) as client:
        code = client.post("/api/rooms").json()["code"]
        other = client.post("/api/rooms").json()["code"]
        with client.websocket_connect(f"/ws/{code}") as host, client.websocket_connect(f"/ws/{code}") as guest:
            host.send_json({"t": "join", "name": "Host"})
            host_id = receive(host, lambda s: s["t"] == "welcome")["id"]
            guest.send_json({"t": "join", "name": "Guest"})
            receive(guest, lambda s: s["t"] == "welcome")
            host.send_json({"t": "start"})
            receive(host, lambda s: s["t"] == "state" and s["wave"] == 1)
            game = ROOMS[code].game
            game.tick(g.COUNTDOWN_SECONDS)
            game.boss_hp = 0
            game.final_phase = True
            game._resolve_round()
            if game.scene == "zhukov_death":
                game.tick(g.DEATH_SECONDS)
            for ws in (host, guest):
                state = receive(ws, lambda s: s.get("phase") == g.UPGRADING)
                player_id = host_id if ws is host else next(p.id for p in game.connected() if p.id != host_id)
                offer = next(p for p in state["players"] if p["id"] == player_id)["rewards"]
                for group in offer["groups"]:
                    ws.send_json({"t": "choose_reward", "wave": offer["wave"], "rarity": group["rarity"],
                                  "card_id": group["cards"][0]["id"], "id": host_id})
                    assert receive(ws, lambda s: s["t"] == "reward_result")["ok"]
            for ws in (host, guest):
                state = receive(ws, lambda s: s["t"] == "state" and s["wave"] == 2)
                assert state["waves_cleared"] == 1 and all(p["alive"] for p in state["players"])
            assert ROOMS[other].game.wave == 0 and ROOMS[other].game.waves_cleared == 0
            host.send_json({"t": "settings", "settings": {"boss_type": "mentor"}})
            reply = receive(host, lambda s: s["t"] == "settings_result")
            assert reply["reason"] == "in_progress"
            for player in game.alive():
                game._eliminate(player, "down")
            game.tick(0)
            receive(host, lambda s: s["t"] == "state" and s["phase"] == g.ROUND_OVER)
            guest.send_json({"t": "start"})
            guest.send_json({"t": "settings", "settings": {"boss_type": "mentor"}})
            reply = receive(guest, lambda s: s["t"] == "settings_result")
            assert reply["reason"] == "host_only" and game.wave == 2
            host.send_json({"t": "start"})
            for ws in (host, guest):
                state = receive(ws, lambda s: s["t"] == "state" and s["phase"] == g.COUNTDOWN and s["wave"] == 1)
                assert state["waves_cleared"] == 0 and state["host"] == host_id
        ROOMS[code].task.cancel()
        ROOMS[other].task.cancel()

