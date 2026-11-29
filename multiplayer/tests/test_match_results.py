import random
import sys
from copy import deepcopy
from dataclasses import replace
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).parents[1]))
import game as g
from app import ROOMS, app
from pickups import Effect, UPGRADES
from reward_helpers import choose_rewards


def fighting(mode="mentor"):
    game = g.Game(random.Random(4))
    game.settings = g.RoomSettings(boss_type=mode, mouth_damage=0, tongue_damage=0,
                                 mentor_money_rate=0, mentor_beam_damage=0, mentor_torpedo_damage=0,
                                 zhukov_book_damage=0, zhukov_question_damage=0, zhukov_keyboard_damage=0)
    host, guest = game.add_player("Host"), game.add_player("Guest")
    game.start(host.id)
    game.tick(g.COUNTDOWN_SECONDS)
    game.man_speed = 0
    game.spawn_timer = game.tongue_timer = game.zhukov_question_timer = 10000
    return game, host, guest


def lose(game):
    for player in game.alive():
        game._damage(player, player.max_hp, "down")
    game.tick(0)
    assert game.phase == g.ROUND_OVER
    return game.snapshot()["match_results"]


def test_survival_counts_active_life_excludes_scenes_countdowns_death_and_disconnect():
    game, host, guest = fighting("timur")
    assert host.survival_time == guest.survival_time == 0
    game.tick(.75)
    game._damage(guest, guest.max_hp, "down")
    game.tick(.25)
    assert host.survival_time == pytest.approx(1)
    assert guest.survival_time == pytest.approx(.75)
    game._begin_scene("bruno_intro")
    game.tick(1)
    assert host.survival_time == pytest.approx(1)
    game.phase, game.scene = g.PLAYING, ""
    game.disconnect(host.id)
    game.tick(0)
    results = game.snapshot()["match_results"]
    game.tick(100)
    assert results == game.snapshot()["match_results"]
    assert [row["survival_time"] for row in results["survival_ranking"]] == [1, .75]


def test_survival_and_damage_accumulate_across_waves_and_revival():
    game, host, guest = fighting()
    game.settings = replace(game.settings, boss_type="waves")
    game.tick(.5)
    game._damage_boss("boss", 3, host.id)
    game._damage(guest, guest.max_hp, "down")
    game.tick(.5)
    game._finish_encounter()
    choose_rewards(game)
    assert game.wave == 2 and game.waves_cleared == 1 and guest.alive
    assert host.damage_dealt == 3
    assert game.snapshot()["match_results"] is None
    game.tick(g.COUNTDOWN_SECONDS)
    assert host.survival_time == pytest.approx(1)
    game.tick(.25)
    results = lose(game)
    assert results["waves_cleared"] == 1
    assert [row["survival_time"] for row in results["survival_ranking"]] == [1.25, .75]


@pytest.mark.parametrize("disconnect", [False, True])
def test_real_bullets_credit_owner_after_death_or_disconnect_without_using_color(disconnect):
    game, host, guest = fighting()
    host.color = guest.color
    host.x, host.y = 10, game.man_y + 3
    assert game.attack(host.id, game.man_x + 10, host.y + 2)
    assert game.balls[0].owner_id == host.id
    if disconnect:
        game.disconnect(host.id)
    else:
        game._damage(host, host.max_hp, "down")
    game._move_balls(2)
    assert host.damage_dealt == 1 and guest.damage_dealt == 0


def test_laser_damage_is_credited_once_for_both_eyes():
    game, host, guest = fighting()
    host.effects["eye_laser"] = Effect(game.elapsed + 10)
    host.x, host.y = 10, game.man_y + 3
    for _ in range(20):
        assert game.set_fire(host.id, True, game.man_x + 10, game.man_y + 4)
        game.tick(.05)
    assert host.damage_dealt == 10 and guest.damage_dealt == 0


def test_nuke_credits_actual_health_removed_before_victory():
    game, host, guest = fighting()
    game.boss_hp = 3
    assert UPGRADES["nuke"].collect(game, host)
    assert game.phase == g.MATCH_OVER and host.damage_dealt == 3
    assert guest.damage_dealt == 0


def test_immune_writing_timur_zero_damage_and_cutscenes_do_not_credit_damage():
    game, host, _ = fighting("timur")
    game.bruno_active = True
    game._damage_boss("boss", 999, host.id)
    game._damage_boss("bruno", 0, host.id)
    assert host.damage_dealt == 0
    game._damage_boss("bruno", 4, host.id)
    assert host.damage_dealt == 4
    game._begin_scene("bruno_intro")
    game._damage_boss("bruno", 5, host.id)
    assert host.damage_dealt == 4


def test_final_bosses_and_healed_health_all_count_as_real_damage():
    game, host, _ = fighting("timur")
    game.bruno_active = game.final_phase = True
    game._damage_boss("boss", 5, host.id)
    game._damage_boss("bruno", 7, host.id)
    game.boss_hp += 5  # A boss restoration does not subtract previously dealt damage.
    game._damage_boss("boss", 5, host.id)
    assert host.damage_dealt == 17


def test_rankings_are_independent_and_equal_scores_have_stable_order():
    game, host, guest = fighting()
    game.tick(.3)
    game._damage_boss("boss", 2, host.id)
    game._damage_boss("boss", 1, guest.id)
    game._damage(host, host.max_hp, "down")
    game.tick(.2)
    results = lose(game)
    assert [row["id"] for row in results["damage_ranking"]] == [host.id, guest.id]
    assert [row["id"] for row in results["survival_ranking"]] == [guest.id, host.id]
    game, host, guest = fighting()
    results = lose(game)
    for key in ("damage_ranking", "survival_ranking"):
        assert [row["id"] for row in results[key]] == [host.id, guest.id]


def test_disconnected_participants_remain_spectators_are_excluded_and_reconnect_preserves_totals():
    game, host, guest = fighting()
    game.tick(.5)
    game._damage_boss("boss", 4, guest.id)
    game.disconnect(guest.id)
    assert game.reconnect(guest.token) is guest and not guest.alive
    spectator = game.add_player("Spectator")
    results = lose(game)
    assert {row["id"] for row in results["damage_ranking"]} == {host.id, guest.id}
    assert results["damage_ranking"][0]["damage"] == 4
    assert not spectator.participated


def test_late_player_joins_rankings_after_first_wave_on_arena():
    game, host, guest = fighting()
    game.settings = replace(game.settings, boss_type="waves")
    late = game.add_player("Late")
    game.tick(.2)
    game._finish_encounter()
    choose_rewards(game)
    game.tick(g.COUNTDOWN_SECONDS)
    game.tick(.1)
    results = lose(game)
    assert late.participated and late.survival_time == pytest.approx(.1)
    assert {row["id"] for row in results["damage_ranking"]} == {host.id, guest.id, late.id}


def test_frozen_results_survive_settings_new_visitors_and_snapshot_mutations_until_restart():
    game, host, guest = fighting()
    game._damage_boss("boss", 8, guest.id)
    expected = deepcopy(lose(game))
    snapshot = game.snapshot()
    snapshot["match_results"]["damage_ranking"][0]["damage"] = 9999
    game.disconnect(guest.id)
    game.add_player("Visitor")
    assert game.update_settings(host.id, {"player_hp": 5}) is None
    game._end_defeat()
    assert game.snapshot()["match_results"] == expected
    assert game.start(host.id)
    assert game.snapshot()["match_results"] is None
    assert all(p.damage_dealt == p.survival_time == 0 for p in game.players.values())
    assert guest.id not in game.players


def test_result_storage_is_private_to_room():
    first, _, _ = fighting()
    second, _, _ = fighting()
    lose(first)
    assert second.snapshot()["match_results"] is None


def test_websocket_sends_identical_results_to_host_guest_and_new_spectator():
    def receive(ws, predicate):
        for _ in range(120):
            message = ws.receive_json()
            if predicate(message):
                return message
        pytest.fail("Expected WebSocket state")

    with TestClient(app) as client:
        code = client.post("/api/rooms").json()["code"]
        with client.websocket_connect(f"/ws/{code}") as host, client.websocket_connect(f"/ws/{code}") as guest:
            host.send_json({"t": "join", "name": "Host"})
            welcome = host.receive_json()
            guest.send_json({"t": "join", "name": "Guest"})
            guest.receive_json()
            game = ROOMS[code].game
            game.start(welcome["id"])
            game.tick(g.COUNTDOWN_SECONDS)
            game._damage_boss("boss", 2, welcome["id"])
            expected = lose(game)
            first = receive(host, lambda m: m.get("phase") == g.ROUND_OVER)
            second = receive(guest, lambda m: m.get("phase") == g.ROUND_OVER)
            assert first["match_results"] == second["match_results"] == expected
            with client.websocket_connect(f"/ws/{code}") as spectator:
                spectator.send_json({"t": "join", "name": "Late"})
                spectator.receive_json()
                state = receive(spectator, lambda m: m.get("phase") == g.ROUND_OVER)
                assert state["match_results"] == expected
            host.send_json({"t": "start", "damage": 9999})
            state = receive(guest, lambda m: m.get("phase") == g.COUNTDOWN)
            assert state["match_results"] is None
        ROOMS[code].task.cancel()
