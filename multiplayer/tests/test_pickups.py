import json
import random
import sys
from dataclasses import asdict
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[1]))
import game as g
from pickups import Effect, Pickup, Upgrade, UPGRADES, PICKUP_LIFETIME
from zhukov import TheoryQuestion


def fighting(boss="timur", **settings):
    game = g.Game(random.Random(4))
    game.settings = g.RoomSettings(boss_type=boss, mouth_damage=0, tongue_damage=0,
                                 zhukov_speed=0, **settings)
    player = game.add_player("Host")
    game.start(player.id)
    game.tick(g.COUNTDOWN_SECONDS)
    game.man_speed = 0
    game.tongue_timer = game.spawn_timer = game.zhukov_question_timer = 10000
    player.x, player.y = 10, 40
    return game, player


def drop(game, player, kind, x=None, y=None):
    item = Pickup(game.pickups.next_id, kind, player.x + 3 if x is None else x,
                  player.y + 2 if y is None else y, game.elapsed + PICKUP_LIFETIME)
    game.pickups.next_id += 1
    game.pickups.items.append(item)
    return item


def grant(game, player, kind):
    drop(game, player, kind)
    game.tick(g.TICK)


def test_heart_caps_health_and_full_players_leave_it_for_wounded_teammates():
    game, player = fighting()
    guest = game.add_player("Guest")
    guest.alive, guest.hp = True, 1
    guest.x, guest.y = player.x, player.y
    drop(game, player, "heart")
    game.tick(g.TICK)
    assert player.hp == player.max_hp and guest.hp == 2
    assert not game.pickups.items
    grant(game, player, "heart")
    assert guest.hp == 3
    item = drop(game, player, "heart")
    game.tick(g.TICK)
    assert item in game.pickups.items


def test_dash_sweeps_pickup_and_dead_or_disconnected_players_cannot_claim():
    game, player = fighting(dash_distance=80, dash_duration=.1)
    player.hp = 1
    drop(game, player, "heart", player.x + 35, player.y + 2)
    game.set_input(player.id, 1, 0)
    game.dash(player.id)
    game.tick(.1)
    assert player.hp == 2 and not game.pickups.items
    player.alive = False
    item = drop(game, player, "heart")
    game.pickups.tick(game, .01, {})
    assert item in game.pickups.items


def test_spawn_cadence_lifetime_and_no_progress_in_cutscenes():
    game, player = fighting(heart_spawn_interval=.2, upgrade_spawn_min=.3, upgrade_spawn_max=.3)
    game.tick(.19)
    assert not game.pickups.items
    game.tick(.11)
    assert sorted(item.kind == "heart" for item in game.pickups.items) == [False, True]
    timers = game.pickups.heart_timer, game.pickups.upgrade_timer
    game._begin_scene("bruno_intro")
    game.tick(1)
    assert (game.pickups.heart_timer, game.pickups.upgrade_timer) == timers
    assert game.elapsed == pytest.approx(.3)
    game.phase, game.scene = g.PLAYING, ""
    item = game.pickups.items[0]
    item.expires_at = game.elapsed + .01
    game.tick(.02)
    assert item not in game.pickups.items


def test_shield_blocks_fast_arrows_for_other_players_and_respects_expiration():
    game, player = fighting(shield_duration=.1)
    grant(game, player, "shield")
    arrow = g.Arrow(player.x - 20, player.y + 2, speed=1500, dx=1, dy=0)
    game.arrows.append(arrow)
    game.tick(g.TICK)
    assert player.hp == player.max_hp and arrow not in game.arrows
    game.tick(.1)
    game.arrows.append(g.Arrow(player.x - 20, player.y + 2, speed=1500, dx=1, dy=0))
    game.tick(g.TICK)
    assert player.hp == player.max_hp - 1


@pytest.mark.parametrize("reflected", [False, True])
def test_shield_destroys_zhukov_questions_before_damage(reflected):
    game, player = fighting("zhukov")
    grant(game, player, "shield")
    question = TheoryQuestion("JAVA", player.x - 20, player.y + 2, 1500, 0, 30, reflected=reflected)
    result, _ = game._sweep_zhukov_projectile(question, g.TICK, {})
    assert result == "consumed" and player.hp == player.max_hp


def test_shield_not_in_mentor_drop_pool_and_registry_can_be_extended(monkeypatch):
    game, player = fighting("mentor", upgrade_spawn_min=.1, upgrade_spawn_max=.1)
    monkeypatch.setitem(UPGRADES, "test_upgrade", Upgrade("Test", "⭐"))
    assert not UPGRADES["shield"].available(game)
    kinds = set()
    for _ in range(100):
        game.pickups.upgrade_timer = 0
        game.pickups.tick(game, .001, {})
        kinds.update(item.kind for item in game.pickups.items)
        game.pickups.items.clear()
    assert kinds == {key for key, upgrade in UPGRADES.items() if upgrade.available(game)}


def test_umbrella_spawn_pool_tracks_bruno_including_final():
    game, player = fighting()
    umbrella = UPGRADES["umbrella"]
    assert not umbrella.available(game)
    game.bruno_active = True
    assert umbrella.available(game)
    game.final_phase = True
    assert umbrella.available(game)
    game.bruno_hp = 0
    assert not umbrella.available(game)
    game.bruno_hp = 1
    game.bruno_active = False
    assert not umbrella.available(game)
    game.boss_type = "mentor"
    game.bruno_active = True
    assert not umbrella.available(game)


def test_umbrella_protects_only_owner_from_bruno_lasers_and_refreshes():
    game, player = fighting()
    guest = game.add_player("Guest")
    guest.alive, guest.hp = True, guest.max_hp
    guest.x, guest.y = player.x, player.y
    game.bruno_active = True
    game.bruno_laser_cooldown = 100
    grant(game, player, "umbrella")
    effect = player.effects["umbrella"]
    assert effect.expires_at == pytest.approx(game.elapsed + 15)
    assert game.snapshot()["players"][0]["effects"][0]["icon"] == "☂️"
    aim = player.center
    game._damage_bruno_lasers((aim, aim), {})
    assert player.hp == player.max_hp and guest.hp == guest.max_hp - 1
    assert player.id not in game.bruno_laser_hit_players
    assert game._damage(player, 1, "arrow")
    game.tick(.1)
    grant(game, player, "umbrella")
    assert player.effects["umbrella"].expires_at > effect.expires_at
    game.elapsed = player.effects["umbrella"].expires_at
    game._damage_bruno_lasers((aim, aim), {})
    assert player.hp == player.max_hp - 1
    game.elapsed += .01
    game._damage_bruno_lasers((aim, aim), {})
    assert player.hp == player.max_hp - 2


def test_umbrella_timer_pauses_in_cutscene_and_clears_on_death():
    game, player = fighting()
    grant(game, player, "umbrella")
    remaining = player.effects["umbrella"].expires_at - game.elapsed
    game._begin_scene("bruno_intro")
    game.tick(1)
    assert player.effects["umbrella"].expires_at - game.elapsed == remaining
    game.phase = g.PLAYING
    game._damage(player, player.hp, "test")
    assert not player.effects


def aim_at_boss(game, player):
    player.x, player.y = 10, game.man_y + 3
    return game.man_x + game.boss_size[0] / 2, game.man_y + 4


def test_laser_is_continuous_dps_without_balls_and_stops_on_release():
    game, player = fighting(eye_laser_dps=10)
    grant(game, player, "eye_laser")
    target = aim_at_boss(game, player)
    initial_hp = game.boss_hp
    for _ in range(20):
        assert game.set_fire(player.id, True, *target)
        game.tick(.05)
    assert game.boss_hp == initial_hp - 10 and not game.balls
    assert len(game.snapshot()["players"][0]["laser_rays"]) == 2
    game.set_fire(player.id, False)
    game.tick(.2)
    assert game.boss_hp == initial_hp - 10
    assert not game.snapshot()["players"][0]["laser_rays"]


def test_laser_lease_duration_and_refresh_have_exact_boundaries():
    game, player = fighting(eye_laser_duration=.15, eye_laser_dps=20)
    grant(game, player, "eye_laser")
    target = aim_at_boss(game, player)
    game.set_fire(player.id, True, *target)
    game.tick(.5)
    assert game.boss_hp == game.boss_max_hp - 3
    assert not game.snapshot()["players"][0]["effects"]
    game, player = fighting(eye_laser_dps=20)
    grant(game, player, "eye_laser")
    game.set_fire(player.id, True, *aim_at_boss(game, player))
    game.tick(1)
    assert game.boss_hp == game.boss_max_hp - 5
    old = player.effects["eye_laser"].expires_at
    grant(game, player, "eye_laser")
    assert player.effects["eye_laser"].expires_at > old
    assert len(player.effects) == 1


def test_laser_first_boss_blocks_and_writing_timur_is_immune():
    game, player = fighting()
    grant(game, player, "eye_laser")
    game.bruno_active = game.bruno_summoned = True
    game.man_x, game.man_y, game.bruno_x, game.bruno_y = 40, 20, 100, 24
    player.x, player.y = 0, 26
    game.set_fire(player.id, True, 190, 26.5)
    assert {target for _, _, target in game._player_laser_rays(player)} == {"boss"}
    game.tick(.2)
    assert game.boss_hp == game.boss_max_hp and game.bruno_hp == game.bruno_max_hp
    game.final_phase = True
    game.set_fire(player.id, True, 190, 26.5)
    game.tick(.2)
    assert game.boss_hp == game.boss_max_hp - 2


def test_laser_pauses_for_stun_cutscene_and_cannot_resume_without_intent():
    game, player = fighting()
    grant(game, player, "eye_laser")
    target = aim_at_boss(game, player)
    game.set_fire(player.id, True, *target)
    player.stunned_until = game.elapsed + .1
    game.tick(.1)
    assert game.boss_hp == game.boss_max_hp
    remaining = player.effects["eye_laser"].expires_at - game.elapsed
    game._begin_scene("bruno_intro")
    game.tick(1)
    assert player.effects["eye_laser"].expires_at - game.elapsed == remaining
    assert player.fire_until == 0
    assert not game.set_fire(player.id, True, *target)


def test_laser_sweeps_boss_crossing_ray_between_frames():
    game, player = fighting(eye_laser_dps=100)
    grant(game, player, "eye_laser")
    player.x, player.y = 10, 19.5
    game.set_fire(player.id, True, 200, 20)
    game.man_x, game.man_y = 70, 25
    game._previous_flies = {player.id: (player.x, player.y)}
    game._previous_bosses = {"boss": (70, 0), "bruno": (game.bruno_x, game.bruno_y)}
    assert all(target is None for _, _, target in game._player_laser_rays(player))
    game.elapsed += .1
    UPGRADES["eye_laser"].tick(game, player, player.effects["eye_laser"], .1)
    assert game.boss_hp < game.boss_max_hp


@pytest.mark.parametrize("boss", ["timur", "mentor", "zhukov"])
def test_nuke_uses_scaled_max_hp_and_normal_scene_hooks(boss):
    game, player = fighting(boss, nuke_damage_percent=20)
    game.boss_max_hp = 1000
    game.boss_hp = 250
    grant(game, player, "nuke")
    assert game.boss_hp == 50
    if boss == "timur":
        assert game.phase == g.CUTSCENE and game.scene == "bruno_intro"
    assert not game.pickups.items


def test_nuke_targets_bruno_while_timur_writes_and_nearest_in_final():
    game, player = fighting()
    game.bruno_active = game.bruno_summoned = True
    grant(game, player, "nuke")
    assert game.bruno_hp == 120 and game.boss_hp == 300
    game.final_phase = True
    player.x, player.y = game.man_x + 4, game.man_y + 10
    grant(game, player, "nuke")
    assert game.boss_hp == 240 and game.bruno_hp == 120


@pytest.mark.parametrize("boss,scene", [("timur", "turnstile_absorb"), ("zhukov", "zhukov_death")])
def test_multiple_nukes_stop_after_first_cutscene(boss, scene):
    game, player = fighting(boss, nuke_damage_percent=100)
    game.turnstiles_active = boss == "timur"
    first = drop(game, player, "nuke")
    second = drop(game, player, "nuke")
    game.tick(g.TICK)
    assert game.scene == scene and game.phase == g.CUTSCENE
    assert first not in game.pickups.items and second in game.pickups.items


def test_wave_and_retry_clear_drops_buffs_and_fire_intent():
    game, player = fighting("mentor")
    grant(game, player, "shield")
    drop(game, player, "heart", 80, 50)
    player.fire_until = 100
    game._end_defeat()
    assert not player.effects and not game.pickups.items and player.fire_until == 0
    game.start(player.id)
    assert not player.effects and not game.pickups.items


def test_lethal_nuke_finishes_training_and_clears_visual_effects():
    game, player = fighting("mentor", nuke_damage_percent=100)
    grant(game, player, "nuke")
    assert game.phase == g.MATCH_OVER
    assert not game.pickups.items and not game.pickups.explosions
    assert game.snapshot()["explosions"] == []


@pytest.mark.parametrize("values", [
    {"heart_spawn_interval": 0}, {"shield_duration": 121}, {"eye_laser_dps": -1},
    {"eye_laser_duration": True}, {"nuke_damage_percent": 101},
    {"upgrade_spawn_min": 26}, {"upgrade_spawn_max": 14}, {"upgrade_spawn_min": float("nan")},
])
def test_invalid_settings_are_atomic(values):
    game = g.Game()
    player = game.add_player("Host")
    before = game.settings
    assert game.update_settings(player.id, values) == "invalid"
    assert game.settings == before


def test_full_settings_message_fits_wire_limit():
    from app import MAX_MESSAGE_CHARS
    assert len(json.dumps({"t": "settings", "settings": asdict(g.RoomSettings())})) <= MAX_MESSAGE_CHARS


@pytest.mark.parametrize("active,x,y", [(True, None, 2), (True, "20", 2), (True, True, 2),
                                      (True, float("nan"), 2), (True, 201, 2), (1, 20, 2)])
def test_invalid_laser_intents_cannot_start_beam(active, x, y):
    game, player = fighting()
    grant(game, player, "eye_laser")
    assert not game.set_fire(player.id, active, x, y)
    assert player.fire_until == 0


def test_websocket_broadcasts_pickups_effects_beam_and_stop_without_client_damage():
    from fastapi.testclient import TestClient
    from app import ROOMS, app

    def receive(ws, predicate):
        for _ in range(120):
            message = ws.receive_json()
            if predicate(message):
                return message
        pytest.fail("Expected snapshot was not received")

    with TestClient(app) as client:
        code = client.post("/api/rooms").json()["code"]
        other = client.post("/api/rooms").json()["code"]
        with client.websocket_connect(f"/ws/{code}") as host, client.websocket_connect(f"/ws/{code}") as guest:
            host.send_json({"t": "join", "name": "Host"})
            welcome = host.receive_json()
            guest.send_json({"t": "join", "name": "Guest"})
            guest.receive_json()
            game = ROOMS[code].game
            game.settings = g.RoomSettings(boss_type="timur", mouth_damage=0, tongue_damage=0)
            game.start(welcome["id"])
            game.tick(g.COUNTDOWN_SECONDS)
            game.man_speed = 0
            game.spawn_timer = game.tongue_timer = 10000
            player = game.players[welcome["id"]]
            player.x, player.y = 10, game.man_y + 3
            grant(game, player, "eye_laser")
            drop(game, player, "heart", 80, 50)
            target = game.man_x + 10, game.man_y + 4
            host.send_json({"t": "fire", "active": True, "x": target[0], "y": target[1], "damage": 9999})
            state = receive(guest, lambda s: bool(s.get("players", [{}])[0].get("laser_rays")))
            assert state["players"][0]["effects"][0]["id"] == "eye_laser"
            assert state["pickups"][0]["icon"] == "❤️"
            assert state["boss"]["hp"] >= state["boss"]["max_hp"] - 3
            host.send_json({"t": "fire", "active": False})
            receive(guest, lambda s: s.get("t") == "state" and not s["players"][0]["laser_rays"])
            assert not ROOMS[other].game.pickups.items
            assert not ROOMS[other].game.players
        ROOMS[code].task.cancel()
        ROOMS[other].task.cancel()
