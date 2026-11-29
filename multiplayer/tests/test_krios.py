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
from krios import (KRIOS_NAME, KRIOS_PHASES, KRIOS_SWORD_LABEL, KriosDrone, KriosText,
                   KriosGuitar, KriosGift, LINKEDIN_SUBSCRIPTIONS, SWORD_MODES, KRIOS_PRESETS,
                   phase_for_health, JAVA_ADVICE, DEV_QUOTES, TBILISI_PRICES,
                   GEORGIAN_PHRASES, VIM_SHORTCUTS, GO_ADVICE, ARABIC_PHRASES)


def fighting(players=1, **settings):
    game = g.Game(random.Random(17))
    group = [game.add_player(f"P{i}") for i in range(players)]
    defaults = {
        "boss_type": "krios", "player_hp": 100, "krios_speed": 0,
        "krios_text_interval": 10, "krios_text_damage": 0,
        "krios_hair_interval": 100, "krios_hair_warning": .2,
        "krios_hair_duration": 1, "krios_hair_damage": 0,
        "krios_drone_interval": 60, "krios_drone_damage": 0,
        "krios_ult_interval": 60, "krios_ult_count": 2,
        "krios_bruno_interval": 120,
        "krios_sword_cooldown": 30, "krios_sword_damage": 0,
    }
    assert game.update_settings(group[0].id, defaults | settings) is None
    assert game.start(group[0].id)
    game.tick(g.COUNTDOWN_SECONDS)
    return game, group


def hit(game, amount):
    game._damage_boss("boss", amount)


def test_krios_registers_with_its_handle_five_phases_and_scaled_health():
    game, _ = fighting(players=2, krios_hp=100)
    assert game.boss_type == "krios"
    assert game.snapshot()["boss"]["name"] == KRIOS_NAME
    assert (game.snapshot()["boss"]["w"], game.snapshot()["boss"]["h"]) == (g.KRIOS_W, g.KRIOS_H)
    assert game.boss_hp == game.boss_max_hp == 200
    state = game.snapshot()["krios"]
    assert state["phase"] == 1 and state["phases"] == 5
    assert state["name"] == KRIOS_PHASES[1]["name"]
    assert state["chocolate"] is False
    assert not game.arrows and not game.turnstiles and not game.torpedoes
    assert not game.bruno_active and game.tongue_state == "idle"


@pytest.mark.parametrize("hp,maximum,expected", [
    (500, 500, 1), (400, 500, 2), (399, 500, 2), (300, 500, 3),
    (299, 500, 3), (200, 500, 4), (199, 500, 4), (100, 500, 5),
    (1, 5, 5), (0, 500, 0),
])
def test_health_to_phase_thresholds_use_exact_fifths(hp, maximum, expected):
    assert phase_for_health(hp, maximum) == expected


def test_phase_transitions_play_one_scene_each_and_freeze_damage():
    game, _ = fighting(krios_hp=500)
    hit(game, 126)
    assert game.boss_hp == 374
    assert game.krios_phase == 2 and game.scene == "krios_georgia" and game.phase == g.CUTSCENE
    assert game.snapshot()["krios"]["name"] == KRIOS_PHASES[2]["name"]
    frozen = game.boss_hp
    hit(game, 30)  # ignored in a cutscene
    assert game.boss_hp == frozen and game.krios_phase == 2
    game.tick(3)
    assert game.phase == g.PLAYING and game.scene == ""

    hit(game, 76)
    assert game.boss_hp == 298 and game.krios_phase == 3 and game.scene == "krios_go"
    game.tick(3)
    hit(game, 100)
    assert game.boss_hp == 198 and game.krios_phase == 4 and game.scene == "krios_dubai"
    game.tick(3)
    hit(game, 100)
    assert game.boss_hp == 98 and game.krios_phase == 5 and game.scene == "krios_chocolate"
    assert game.snapshot()["krios"]["chocolate"] is True
    game.tick(3)
    assert game.phase == g.PLAYING and game.krios_phase == 5


def test_killing_blow_in_phase_four_does_not_lose_phase_five():
    game, _ = fighting(krios_hp=100)
    game.krios_phase = 4
    game.boss_hp = 1
    hit(game, 1)
    assert game.krios_phase == 5
    assert game.boss_hp == 1
    assert game.scene == "krios_chocolate"
    assert game.krios_chocolate is True


def test_a_huge_hit_skips_to_the_final_phase_but_a_kill_has_no_scene():
    game, _ = fighting(krios_hp=100)
    hit(game, 90)
    assert game.boss_hp == 10 and game.krios_phase == 5 and game.scene == "krios_chocolate"

    game, _ = fighting(krios_hp=100)
    hit(game, 100)
    assert game.boss_hp == 0 and game.scene == ""
    game._resolve_round()
    assert game.phase == g.MATCH_OVER


def test_hair_warning_is_safe_then_damages_on_a_fixed_hit_interval():
    game, (player,) = fighting(krios_hair_damage=1, player_hp=10)
    game.krios_phase = 2
    player.x = game.man_x + g.KRIOS_W / 2
    player.y = game.man_y + 5
    game.krios_hair_state = "warning"
    game.krios_hair_timer = .2
    game.krios_hair_angle = 0.0
    game.krios_hair_next_hit.clear()
    game.tick(.1)
    assert player.hp == 10 and game.krios_hair_state == "warning"
    assert game.snapshot()["krios"]["hair"]["cells"]
    game.tick(.1)
    assert game.krios_hair_state == "warning"
    game.tick(.01)
    assert game.krios_hair_state == "active"
    assert player.hp == 9
    game.tick(.2)
    assert player.hp == 9  # 0.5 s per player
    game.tick(.3)
    assert player.hp == 8
    assert game.snapshot()["krios"]["hair"]["state"] == "active"


def test_hair_snapshot_cells_are_the_damage_cells_and_a_dash_ignores_them():
    game, (player,) = fighting(krios_hair_damage=1, player_hp=10)
    game.krios_phase = 2
    game.krios_hair_state = "active"
    game.krios_hair_timer = 1
    game.krios_hair_angle = 0.0
    game.krios_hair_next_hit.clear()
    cells = game.snapshot()["krios"]["hair"]["cells"]
    assert cells and all(0 <= x < g.W and 0 <= y < g.H for x, y, _ in cells)
    col, row, _ = cells[0]
    player.x, player.y = col, row
    game.tick(.01)
    assert player.hp < 10

    player.hp = 10
    game.krios_hair_next_hit.clear()
    player.dash_remaining = 1.0
    game.tick(.01)
    assert player.hp == 10


def test_text_projectiles_use_phase_catalogs_and_hit_each_player_once():
    catalogs = {
        1: (set(JAVA_ADVICE), set(DEV_QUOTES)),
        2: (set(TBILISI_PRICES), set(GEORGIAN_PHRASES)),
        3: (set(VIM_SHORTCUTS), set(GO_ADVICE)),
        4: (set(ARABIC_PHRASES),),
        5: (set(JAVA_ADVICE), set(DEV_QUOTES), set(TBILISI_PRICES),
            set(GEORGIAN_PHRASES), set(VIM_SHORTCUTS), set(GO_ADVICE), set(ARABIC_PHRASES)),
    }
    game, _ = fighting()
    for phase, groups in catalogs.items():
        game.krios_phase = phase
        game.krios_texts.clear()
        for _ in range(60):
            game._spawn_krios_text()
        assert {text.kind for text in game.krios_texts} <= {
            "advice", "quote", "price", "georgian", "vim", "go", "arabic"}
        assert all(any(text.text in group for group in groups) for text in game.krios_texts)

    game, (player,) = fighting(krios_text_damage=1, player_hp=10)
    player.x, player.y = 50, 30
    text = KriosText("тест", 50, 30, 0, 0, "advice")
    game.krios_texts = [text]
    game.tick(.01)
    assert player.hp == 9 and player.id in text.hit_players
    game.tick(.01)
    assert player.hp == 9


def test_texts_spawn_over_time_and_fly_across_the_arena():
    game, _ = fighting(krios_text_interval=.2)
    game.krios_phase = 2
    game.krios_text_timer = 0
    game.tick(.01)
    assert game.krios_texts
    text = game.krios_texts[0]
    assert text.cells()
    start = (text.x, text.y)
    for _ in range(30):
        game.tick()
        if text.on_screen():
            break
    assert text.on_screen()
    assert (text.x, text.y) != start
    assert game.snapshot()["krios"]["texts"]


def test_phase_one_has_text_projectiles():
    game, _ = fighting(krios_text_interval=.2)
    game.krios_text_timer = 0
    game.tick(1)
    assert game.krios_phase == 1
    assert game.krios_texts
    assert game.snapshot()["krios"]["texts"]


def test_lightning_destroys_texts_before_damage():
    game, (player,) = fighting(krios_text_damage=1, player_hp=10)
    player.x, player.y = 50, 30
    player.effects["lightning"] = g.Effect(game.elapsed + 10)
    player.fire_until = game.elapsed + 10
    player.fire_aim = (100, 32)
    text = KriosText("тест", 60, 32, 0, 0, "advice")
    game.krios_texts = [text]
    game.tick(.01)
    assert not game.krios_texts and player.hp == 10


def test_phase_one_ult_winds_up_and_hops_to_the_first_fly():
    game, (player,) = fighting(krios_text_damage=1, player_hp=10)
    game.krios_phase = 1
    game.krios_ult_timer = 0
    start = (game.man_x, game.man_y)
    player.x = game.man_x + g.KRIOS_W + 40
    player.y = game.man_y + 8
    game._prepare_krios_attacks()
    assert game.krios_guitar_state == "warning"
    snap = game.snapshot()["krios"]["guitar"]
    assert snap["cells"] and snap["blink"] >= 0
    ult = game.snapshot()["krios"]["ult"]
    assert ult["state"] == "warning" and ult["timer"] > 0
    game.tick(.31)
    assert (game.man_x, game.man_y) == start
    game.tick(.31)
    assert game.krios_guitar_state == "hop"
    game.tick(.31)
    assert game.krios_guitar_state == "active"
    assert game.snapshot()["krios"]["ult"]["kind"] == "guitar"


def test_phase_one_guitar_swing_hits_each_player_once():
    game, (player,) = fighting(krios_text_damage=1, player_hp=10)
    game.krios_phase = 1
    game.krios_ult_timer = 0
    player.x = game.man_x + g.KRIOS_W - 6
    player.y = game.man_y + 8
    game._prepare_krios_attacks()
    game.tick(.62)
    game.tick(.31)
    assert game.krios_guitar_state == "active"
    game.tick(.28)
    assert player.hp == 9
    game.tick(.1)
    assert player.hp == 9


def test_phase_one_guitar_ult_hits_every_fly():
    game, players = fighting(players=2, krios_text_damage=1, player_hp=10)
    for index, player in enumerate(players):
        player.x, player.y = 40 + index * 80, 30
    game.krios_phase = 1
    game.krios_ult_timer = 0
    game._prepare_krios_attacks()
    game.tick(.62)
    for _ in range(2):
        game.tick(.31)
        game.tick(.36)
    assert all(player.hp < 10 for player in players)
    assert game.krios_guitar_state == "idle"


def test_phase_one_draft_notice_heals_krios_above_max():
    game, _ = fighting()
    game.krios_phase = 1
    game.boss_hp = game.boss_max_hp
    game.krios_gift_timer = 0
    game.tick(.02)
    assert game.krios_gifts and game.krios_gifts[0].kind == "draft"
    gift = game.krios_gifts[0]
    gift.x = game.man_x + g.KRIOS_W / 2
    gift.y = game.man_y + g.KRIOS_H / 2
    game.tick(.02)
    assert not game.krios_gifts
    assert game.boss_hp > game.boss_max_hp
    assert game.snapshot()["krios"]["flash"]["kind"] == "heal"


def test_phase_three_job_offer_heals_krios():
    game, _ = fighting()
    game.krios_phase = 3
    game.boss_hp -= 10
    hp = game.boss_hp
    game.krios_gift_timer = 0
    game.tick(.02)
    assert game.krios_gifts and game.krios_gifts[0].kind == "job"
    gift = game.krios_gifts[0]
    gift.x = game.man_x + g.KRIOS_W / 2
    gift.y = game.man_y + g.KRIOS_H / 2
    game.tick(.02)
    assert not game.krios_gifts
    assert game.boss_hp > hp


def test_krios_flashes_red_on_damage_and_green_on_heal():
    game, _ = fighting()
    hit(game, 5)
    assert game.snapshot()["krios"]["flash"]["kind"] == "damage"
    game._heal_krios(5)
    assert game.snapshot()["krios"]["flash"]["kind"] == "heal"


def test_overheal_does_not_revert_the_phase():
    game, _ = fighting()
    game.krios_phase = 3
    game.boss_hp = game.boss_max_hp
    game._heal_krios(game.boss_max_hp)
    game._advance_krios_phase()
    assert game.krios_phase == 3
    assert game.boss_hp > game.boss_max_hp


def test_phase_two_mentor_money_heals_krios():
    game, _ = fighting()
    game.krios_phase = 2
    game.krios_jump_timer = 100
    game.krios_gift_timer = 0
    game.boss_hp -= 10
    hp = game.boss_hp
    game.tick(.02)
    assert game.krios_gifts and game.krios_gifts[0].kind == "money"
    mentor = game.snapshot()["krios"]["mentor"]
    assert mentor["active"] and (mentor["x"], mentor["y"]) == g.KRIOS_MENTOR_POS
    gift = game.krios_gifts[0]
    gift.x = game.man_x + g.KRIOS_W / 2
    gift.y = game.man_y + g.KRIOS_H / 2
    game.tick(.02)
    assert not game.krios_gifts and game.boss_hp > hp


def test_healing_projectiles_are_fast():
    game, _ = fighting()
    game.krios_jump_timer = 100
    game.krios_gifts = [KriosGift(10, 30, "draft", game.elapsed)]
    game.tick(.05)
    gift = game.krios_gifts[0]
    assert math.hypot(gift.x - 10, (gift.y - 30) * 2) > 1.8


def test_gift_healing_percentages_are_increased():
    game, _ = fighting(krios_hp=100)
    game.boss_hp = 50
    game.krios_gifts = [KriosGift(game.man_x + g.KRIOS_W / 2,
                                  game.man_y + g.KRIOS_H / 2,
                                  "draft", game.elapsed)]
    game.tick(.02)
    assert game.boss_hp == 54
    game.krios_phase = 2
    game.krios_gifts = [KriosGift(game.man_x + g.KRIOS_W / 2,
                                  game.man_y + g.KRIOS_H / 2,
                                  "money", game.elapsed)]
    game.tick(.02)
    assert game.boss_hp == 59


def test_bruno_laser_heals_two_by_default():
    game, _ = fighting(krios_bruno_interval=3)
    game.krios_phase = 5
    game.krios_bruno_timer = .01
    game.tick(.02)
    bruno = game.krios_brunos[0]
    bruno.laser_state = "warning"
    bruno.laser_timer = .01
    bruno.fired = True
    game.boss_hp = 10
    game.tick(.02)
    game.tick(.05)
    assert game.boss_hp == 12


def test_phase_five_shield_blocks_the_shielded_side():
    game, _ = fighting()
    game.krios_phase = 5
    game.man_x, game.man_y = 100, 20
    game.krios_shield_side = "left"
    game.krios_shield_timer = 100
    game.krios_jump_timer = 100
    hp = game.boss_hp
    game.balls = [g.Ball(70, 30, 120, 0, 0)]
    game.tick(.3)
    assert game.boss_hp == hp
    assert game.snapshot()["krios"]["shield"]["hit"]


def test_phase_five_shield_leaves_the_open_side_vulnerable():
    game, _ = fighting()
    game.krios_phase = 5
    game.man_x, game.man_y = 100, 20
    game.krios_shield_side = "right"
    game.krios_shield_timer = 100
    game.krios_jump_timer = 100
    hp = game.boss_hp
    game.balls = [g.Ball(70, 30, 120, 0, 0)]
    game.tick(.3)
    assert game.boss_hp < hp


def test_phase_five_shield_turns_toward_the_nearest_fly():
    game, (player,) = fighting()
    game.krios_phase = 5
    game.man_x, game.man_y = 100, 20
    game.krios_shield_side = "right"
    game.krios_shield_timer = .01
    game.krios_jump_timer = 100
    player.x, player.y = 40, 30
    game.tick(.02)
    assert game.krios_shield_side == "left"


def test_draft_notice_can_be_shot_down_before_it_heals():
    game, _ = fighting()
    game.boss_hp -= 10
    hp = game.boss_hp
    game.krios_gifts = [KriosGift(50, 30, "draft", game.elapsed)]
    game.balls = [g.Ball(45, 31, 70, 0, 0)]
    game.tick(.12)
    assert not game.krios_gifts
    assert game.boss_hp == hp
    assert game.krios_explosions


def test_job_offer_can_be_shot_down_before_it_heals():
    game, _ = fighting()
    game.krios_phase = 3
    game.boss_hp -= 10
    hp = game.boss_hp
    game.krios_gifts = [KriosGift(50, 30, "job", game.elapsed)]
    game.balls = [g.Ball(45, 31, 70, 0, 0)]
    game.tick(.12)
    assert not game.krios_gifts
    assert game.boss_hp == hp


def test_draft_notice_is_destroyed_by_a_beam():
    game, (player,) = fighting()
    player.x, player.y = 50, 30
    player.effects["lightning"] = g.Effect(game.elapsed + 10)
    player.fire_until = game.elapsed + 10
    player.fire_aim = (100, 32)
    game.krios_gifts = [KriosGift(60, 32, "draft", game.elapsed)]
    game.tick(.01)
    assert not game.krios_gifts
    assert game.krios_explosions


def test_krios_brunos_can_be_shot_down_and_stop_healing():
    game, _ = fighting(krios_bruno_interval=3)
    game.krios_phase = 5
    game.krios_bruno_timer = .01
    game.tick(.02)
    assert len(game.krios_brunos) == 4
    bruno = game.krios_brunos[0]
    bruno.x, bruno.y = 50, 30
    bruno.hp = 1
    hp = game.boss_hp
    game.balls = [g.Ball(48, 30, 70, 0, 0)]
    game.tick(.05)
    assert bruno not in game.krios_brunos
    assert game.krios_explosions
    assert game.boss_hp == hp


def test_phase_two_ult_spins_hair_and_other_phases_do_not():
    game, _ = fighting()
    game.krios_phase = 1
    game.krios_hair_state = "active"
    game.krios_hair_timer = 1
    game.krios_hair_angle = 0
    assert game.snapshot()["krios"]["ult"]["kind"] == "guitar"
    assert not game.snapshot()["krios"]["hair"]["cells"]

    game.krios_phase = 2
    game.krios_hair_state = "active"
    game.krios_hair_timer = 1
    game.krios_hair_angle = 0
    assert game.snapshot()["krios"]["ult"]["kind"] == "hair"
    assert game.snapshot()["krios"]["hair"]["cells"]


def test_phase_three_ult_throws_linkedin_subscriptions():
    game, _ = fighting()
    game.krios_phase = 3
    game.krios_ult_state = "warning"
    game.krios_ult_timer = 0
    game._prepare_krios_attacks()
    linked = [text for text in game.krios_texts if text.kind == "linkedin"]
    assert len(linked) == 2
    assert all(text.text in LINKEDIN_SUBSCRIPTIONS for text in linked)
    assert game.snapshot()["krios"]["ult"]["kind"] == "linkedin"


def test_phase_four_ult_launches_gerans_and_shaheds():
    game, _ = fighting(krios_ult_count=3)
    game.krios_phase = 4
    game.krios_ult_state = "warning"
    game.krios_ult_timer = 0
    game._prepare_krios_attacks()
    kinds = [drone.kind for drone in game.krios_drones]
    assert kinds.count("geran") == 3
    assert kinds.count("shahed") == 6
    assert all(any(0 <= col < g.W and 0 <= row < g.H
                   for col, row, _ in drone.cells())
               for drone in game.krios_drones if drone.kind == "shahed")
    assert game.snapshot()["krios"]["ult"]["kind"] == "drones"


def test_phase_five_sword_is_long_and_uses_several_attack_modes():
    game, (player,) = fighting(krios_sword_damage=0)
    assert game.settings.krios_sword_range >= 40
    game.krios_phase = 5
    for mode in SWORD_MODES:
        game.krios_sword_mode = mode
        game.krios_sword_state = "active"
        game.krios_sword_start_angle = 0
        game.krios_sword_angle = 0
        game.krios_sword_timer = .2
        game.krios_sword_hit_players.clear()
        game.tick(.01)
        assert game.snapshot()["krios"]["sword"]["mode"] == mode
        assert game.snapshot()["krios"]["sword"]["cells"]


def test_linkedin_cards_damage_each_player_once():
    game, (player,) = fighting(krios_text_damage=1, player_hp=10)
    player.x, player.y = 50, 30
    game.krios_texts = [KriosText("in: подписка", 50, 30, 0, 0, "linkedin")]
    game.tick(.01)
    assert player.hp == 9
    game.tick(.01)
    assert player.hp == 9


def test_drone_is_destroyed_by_lightning_without_damage():
    game, (player,) = fighting(krios_drone_damage=1, player_hp=10)
    player.x, player.y = 50, 30
    player.effects["lightning"] = g.Effect(game.elapsed + 10)
    player.fire_until = game.elapsed + 10
    player.fire_aim = (100, 32)
    game.krios_drones = [KriosDrone(60, 32, 0, player.id, game.elapsed)]
    game.tick(.01)
    assert player.hp == 10 and not game.krios_drones
    assert game.krios_explosions


def test_drone_is_destroyed_by_a_normal_shot():
    game, _ = fighting()
    game.krios_phase = 4
    game.krios_drones = [KriosDrone(50, 30, 0, None, game.elapsed)]
    game.balls = [g.Ball(43, 30, 70, 0, 0)]
    game.tick(.12)
    assert not game.krios_drones
    assert game.krios_explosions


def test_krios_jumps_to_a_random_fly():
    game, (player,) = fighting()
    player.x, player.y = 150, 30
    game.krios_jump_timer = 0
    game.tick(.01)
    assert game.krios_jump_remaining > 0
    game.tick(.45)
    assert abs((game.man_x + g.KRIOS_W / 2) - player.center[0]) < 1
    assert abs((game.man_y + g.KRIOS_H / 2) - player.center[1]) < 1


def test_krios_body_does_not_block_a_dash():
    game, (player,) = fighting()
    player.x = game.man_x - g.FLY_W - 1
    player.y = game.man_y + 5
    player.dash_vx = 100
    player.dash_vy = 0
    player.dash_remaining = .5
    game.tick(.5)
    assert player.x > game.man_x + g.KRIOS_W


def test_phase_five_spawns_four_brunos_one_per_edge_and_lasers_heal_krios():
    game, (player,) = fighting(krios_bruno_interval=3, player_hp=10)
    game.krios_phase = 5
    game.krios_bruno_timer = .01
    game.tick(.02)
    assert len(game.krios_brunos) == 4
    assert {bruno.side for bruno in game.krios_brunos} == {"left", "right", "top", "bottom"}
    assert len(game.snapshot()["krios"]["brunos"]) == 4
    assert all(bruno["heal"] for bruno in game.snapshot()["krios"]["brunos"])

    bruno = game.krios_brunos[0]
    bruno.laser_state = "warning"
    bruno.laser_timer = .01
    bruno.fired = True
    hp = game.boss_hp
    game.tick(.02)
    game.tick(.05)
    assert game.boss_hp > hp
    assert player.hp == 10
    assert game.snapshot()["krios"]["flash"]["kind"] == "heal"

    game.krios_brunos.clear()
    game.krios_bruno_timer = 3
    game.tick(1)
    assert game.krios_bruno_timer == pytest.approx(2, abs=.05)


def test_krios_body_is_passable_for_flies():
    game, (player,) = fighting()
    player.x = game.man_x + 5
    player.y = game.man_y + 5
    game.tick(.01)
    assert player.x == game.man_x + 5


def test_drones_damage_on_contact_and_expire():
    game, (player,) = fighting(krios_drone_damage=1, player_hp=10)
    player.x, player.y = 50, 30
    game.krios_phase = 4
    game.krios_drones = [KriosDrone(50, 30, 0, player.id, game.elapsed)]
    game.tick(.01)
    assert player.hp == 9 and not game.krios_drones

    game, (player,) = fighting(krios_drone_damage=1, player_hp=10)
    player.x, player.y = 50, 30
    game.krios_phase = 4
    game.krios_drones = [KriosDrone(50, 30, 0, player.id, game.elapsed - 20)]
    game.tick(.01)
    assert player.hp == 10 and not game.krios_drones


def test_sword_appears_only_in_the_final_phase_and_hits_like_a_hitbox():
    game, (player,) = fighting(krios_sword_damage=1, player_hp=10)
    player.x, player.y = game.man_x + g.KRIOS_W - 4 + 4, game.man_y + 8
    game.krios_phase = 4
    game.krios_sword_cooldown = 0
    game._prepare_krios_attacks()
    assert game.krios_sword_state == "idle"

    game.krios_phase = 5
    game.krios_sword_cooldown = 0
    game._prepare_krios_attacks()
    assert game.krios_sword_state == "warning"
    assert game.snapshot()["krios"]["sword"]["label"] == KRIOS_SWORD_LABEL
    game.tick(game.settings.krios_sword_warning + .01)
    assert game.krios_sword_state == "active"
    game.tick(.05)
    assert player.hp < 10
    assert game.snapshot()["krios"]["sword"]["cells"]

    player.hp = 10
    player.dash_remaining = 1
    game.krios_sword_hit_players.clear()
    game.tick(.01)
    assert player.hp == 10


def test_final_frenzy_changes_tempo_but_not_damage_setting():
    game, _ = fighting(krios_text_interval=1,
                       krios_frenzy_multiplier=1, krios_hair_interval=100)
    game.krios_phase = 5
    game.krios_text_timer = 0
    game._prepare_krios_attacks()
    slow = game.krios_text_timer

    game.settings = game.settings.updated({"krios_frenzy_multiplier": 5})
    game.krios_text_timer = 0
    game._prepare_krios_attacks()
    fast = game.krios_text_timer
    assert slow == pytest.approx(2.5)
    assert fast == pytest.approx(.5)
    assert game.snapshot()["krios"]["frenzy"] == 5


def test_new_wave_and_defeat_clear_every_krios_attack_and_chocolate():
    game, _ = fighting(krios_hp=500)
    game.krios_phase = 5
    game.krios_chocolate = True
    game.krios_texts = [KriosText("x", 1, 1, 0, 0, "advice")]
    game.krios_drones = [KriosDrone(1, 1, 0, None, game.elapsed)]
    game.krios_guitars = [KriosGuitar(1, 1, 0, 0, 0, game.elapsed)]
    game.krios_ult_state = "warning"
    game.krios_hair_state = "active"
    game.krios_sword_state = "warning"
    game._end_defeat()
    assert not game.krios_texts and not game.krios_drones and not game.krios_guitars
    assert game.krios_hair_state == "idle" and game.krios_sword_state == "idle"
    assert game.krios_ult_state == "idle"

    game._clear_arena("krios")
    assert game.krios_phase == 1 and game.krios_chocolate is False
    assert not game.krios_texts and not game.krios_drones and not game.krios_guitars


def test_ten_presets_validate_and_medium_matches_the_default_experience():
    assert len(KRIOS_PRESETS) == 10
    assert [preset["id"] for preset in KRIOS_PRESETS] == [str(i) for i in range(1, 11)]
    assert KRIOS_PRESETS[4]["name"].startswith("5")
    game = g.Game(random.Random(1))
    for preset in KRIOS_PRESETS:
        updated = game.settings.updated(preset["settings"])
        assert updated.krios_hp == preset["settings"]["krios_hp"]
    medium = KRIOS_PRESETS[4]["settings"]
    assert medium["krios_hp"] == g.RoomSettings().krios_hp
    assert medium["krios_sword_range"] == g.RoomSettings().krios_sword_range
    assert medium["krios_sword_warning"] == g.RoomSettings().krios_sword_warning
    assert medium["krios_sword_speed"] == g.RoomSettings().krios_sword_speed
    response = TestClient(app).get("/api/krios-presets")
    assert response.status_code == 200
    assert len(response.json()["presets"]) == 10


def test_krios_settings_reject_bad_values_atomically_and_fit_the_websocket():
    game = g.Game(random.Random(1))
    host = game.add_player("Host")
    defaults = asdict(game.settings)
    for values in ({"krios_hp": 0}, {"krios_hp": True}, {"krios_hp": 3.5},
                   {"krios_text_interval": 20}, {"krios_frenzy_multiplier": 0},
                   {"krios_ult_count": 0}, {"krios_ult_interval": 61},
                   {"krios_sword_range": 121}, {"krios_hair_damage": "1"}):
        assert game.update_settings(host.id, values) == "invalid"
        assert asdict(game.settings) == defaults

    assert game.update_settings(host.id, {"boss_type": "krios", "krios_hp": 1,
                                          "krios_frenzy_multiplier": 10}) is None
    payload = json.dumps({"t": "settings", "settings": asdict(game.settings)},
                         separators=(",", ":"), ensure_ascii=False)
    assert 256 < len(payload) < MAX_MESSAGE_CHARS
