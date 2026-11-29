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
from pickups import Effect
from zhukov import (TheoryQuestion, FlyingKeyboard, Coconut, QUESTIONS, ENGLISH_QUESTIONS,
                    ZHUKOV_ART, BOOK_ART, COCONUT_CRACK_SECONDS, glyph_cells)


def fighting(players=1, **settings):
    game = g.Game(random.Random(17))
    group = [game.add_player(f"P{i}") for i in range(players)]
    assert game.update_settings(group[0].id, {"boss_type": "zhukov", "player_hp": 100,
        "zhukov_speed": 0, "zhukov_obstacle_count": 0, "zhukov_question_damage": 0, "zhukov_keyboard_damage": 0} | settings) is None
    assert game.start(group[0].id)
    game.tick(g.COUNTDOWN_SECONDS)
    game.zhukov_question_timer = 1000
    for i, player in enumerate(group):
        player.x, player.y = 10 + i * 10, 50
    return game, group


def hit(game, count):
    game.balls = [g.Ball(game.man_x + g.ZHUKOV_W / 2, game.man_y + g.ZHUKOV_H / 2, 1, 0, 0) for _ in range(count)]
    game.tick(0)


def until_book_hits(game, player):
    for _ in range(60):
        game.tick()
        if player.stunned_until > game.elapsed:
            return
    pytest.fail("Book did not stun the target")


def test_questions_are_full_catalog_and_are_packaged_with_docker():
    data = Path(g.__file__).with_name("java-core-questions.txt")
    assert QUESTIONS == tuple(line for line in data.read_text(encoding="utf-8-sig").splitlines() if line)
    assert len(QUESTIONS) == 64 and "Контракт и свойства equals/hashCode?" in QUESTIONS
    dockerfile = Path(g.__file__).with_name("Dockerfile").read_text()
    assert "zhukov.py" in dockerfile and "krios.py" in dockerfile
    assert "java-core-questions.txt" in dockerfile
    assert "java-core-questions-en.txt" in dockerfile
    assert len(ENGLISH_QUESTIONS) == len(QUESTIONS) and all(q.isascii() for q in ENGLISH_QUESTIONS)
    assert len(ZHUKOV_ART) == 20 and " |    КИРИЛЛ     || |" in ZHUKOV_ART


def test_zhukov_scales_health_once_and_does_not_run_other_boss_attacks():
    game, group = fighting(3)
    assert game.boss_hp == game.boss_max_hp == 900
    assert game.snapshot()["boss"]["type"] == "zhukov"
    game.add_player("Late")
    game.disconnect(group[-1].id)
    assert game.boss_max_hp == 900
    game.tick(1)
    assert not game.arrows and not game.turnstiles and not game.torpedoes and not game.bruno_active
    assert game.tongue_state == "idle"


def test_timed_transitions_and_drink_heals_current_health_with_cap():
    game, _ = fighting()
    hit(game, 200)
    assert game.boss_hp == 100 and game.zhukov_state == "preparation" and game.phase == g.PLAYING
    game.tick(30 - 1e-6)
    assert game.phase == g.PLAYING
    game.tick(1e-6)
    assert game.scene == "zhukov_drink"
    game.tick(g.DRINK_SECONDS / 2)
    assert game.boss_hp == 110
    game.tick(g.DRINK_SECONDS / 2)
    assert game.boss_hp == 120 and game.zhukov_state == "interview"
    assert game.phase == g.PLAYING and game.zhukov_stage_timer == 30
    game.boss_hp = 290
    game.zhukov_state = "preparation"
    game.zhukov_stage_timer = .01
    game.tick(.01)
    game.tick(g.DRINK_SECONDS)
    assert game.boss_hp == 300


def test_drink_is_immune_blocks_controls_and_freezes_questions():
    game, (player,) = fighting(zhukov_stage_duration=1)
    question = TheoryQuestion("GC?", 5, 5, 1, 0, 33)
    game.questions = [question]
    game.tick(1)
    assert game.scene == "zhukov_drink"
    before = question.x, question.y, question.angle, player.x, player.y, player.hp
    assert not game.attack(player.id, 100, 30) and not game.dash(player.id)
    assert not game._damage(player, 1000, "cutscene")
    game.set_input(player.id, 1, 0)
    game.tick(.5)
    assert before == (question.x, question.y, question.angle, player.x, player.y, player.hp)
    assert player.dx == 0


def test_interview_types_without_walking_then_throws_at_farthest_player():
    game, (near, far) = fighting(2, zhukov_stage_duration=1, zhukov_speed=100)
    game.zhukov_state = "interview"
    near.x, near.y, far.x, far.y = 110, 28, 0, 0
    before = game.man_x, game.man_y
    game.tick(.2)
    first = game.snapshot()["zhukov"]["typing"]
    game.tick(.2)
    assert game.snapshot()["zhukov"]["typing"] != first
    game.tick(.6)
    assert (game.man_x, game.man_y) == before and not game.man_moving
    assert game.scene == "zhukov_return" and game.message == "Мы напишем вам позже"
    game.tick(g.RETURN_SECONDS)
    assert game.zhukov_state == "preparation" and game.phase == g.PLAYING
    assert len(game.flying_keyboards) == 1
    keyboard = game.flying_keyboards[0]
    assert keyboard.vx < 0 and keyboard.vy < 0
    assert keyboard.vx * (far.center[1] - keyboard.y) == pytest.approx(keyboard.vy * (far.center[0] - keyboard.x))
    assert math.hypot(keyboard.vx, keyboard.vy * 2) == pytest.approx(60)


@pytest.mark.parametrize("side", ["left", "right", "top", "bottom"])
@pytest.mark.parametrize("dashing", [False, True])
def test_interview_blocks_fly_and_dash_on_every_side(side, dashing):
    game, (player,) = fighting(player_speed=200, dash_distance=100)
    game.zhukov_state = "interview"
    x, y = game.man_x, game.man_y
    positions = {
        "left": (x - g.FLY_W - 2, y + 5, 1, 0, x - g.FLY_W),
        "right": (x + g.ZHUKOV_W + 2, y + 5, -1, 0, x + g.ZHUKOV_W),
        "top": (x + 5, y - g.FLY_H - 2, 0, 1, y - g.FLY_H),
        "bottom": (x + 5, y + g.ZHUKOV_H + 2, 0, -1, y + g.ZHUKOV_H),
    }
    player.x, player.y, dx, dy, boundary = positions[side]
    game.set_input(player.id, dx, dy)
    if dashing:
        assert game.dash(player.id)
    hp = player.hp
    game.tick(.3)
    assert (player.x if dx else player.y) == pytest.approx(boundary)
    assert player.hp == hp


def test_interview_slides_along_edge_and_preparation_remains_passable():
    game, (player,) = fighting(player_speed=100)
    player.x, player.y = game.man_x - g.FLY_W, game.man_y + 4
    game.zhukov_state = "interview"
    game.set_input(player.id, 1, 1)
    old_y = player.y
    game.tick(.1)
    assert player.x == pytest.approx(game.man_x - g.FLY_W)
    assert player.y > old_y
    game.zhukov_state = "preparation"
    game.set_input(player.id, 1, 0)
    game.tick(.1)
    assert player.x > game.man_x - g.FLY_W


def test_interview_transition_moves_overlapping_flies_to_nearest_available_edge():
    game, (player,) = fighting(zhukov_stage_duration=1, zhukov_book_damage=0)
    player.x, player.y = game.man_x + 1, game.man_y + 5
    hp = player.hp
    game.tick(1)
    assert game.scene == "zhukov_drink"
    game.tick(g.DRINK_SECONDS)
    assert game.zhukov_state == "interview"
    assert player.x == pytest.approx(game.man_x - g.FLY_W)
    assert player.hp == hp


def test_interview_separation_stays_inside_arena_when_boss_is_at_edge():
    game, (player,) = fighting()
    game.man_x, game.man_y = 0, 0
    player.x, player.y = 1, 1
    game._separate_zhukov_fly(player)
    assert player.x == g.ZHUKOV_W and player.y == 1
    assert 0 <= player.x <= g.W - g.FLY_W
    assert 0 <= player.y <= g.H - g.FLY_H


def test_book_stuns_for_exact_duration_blocks_actions_then_movement_resumes():
    game, (player, other) = fighting(2)
    player.x, player.y = 108, 28
    other.x, other.y = 140, 28
    until_book_hits(game, player)
    assert player.hp == 99 and player.stunned_until - game.elapsed == pytest.approx(.5)
    assert game._zhukov_target() is other
    assert not game.attack(player.id, 100, 30) and not game.dash(player.id)
    state = game.snapshot()["players"][0]
    assert state["stunned"] and state["stun_remaining"] == .5
    x = player.x
    game.set_input(player.id, 1, 0)
    game.tick(.5)
    assert player.x == x and not game.snapshot()["players"][0]["stunned"]
    game.tick(.1)
    assert player.x == pytest.approx(x + 3.8)


def test_book_damage_zero_still_stuns_but_dash_prevents_damage_and_stun():
    game, (player,) = fighting(zhukov_book_damage=0)
    player.x, player.y = 108, 28
    until_book_hits(game, player)
    assert player.hp == 100
    game, (player,) = fighting()
    player.x, player.y = 108, 28
    game.tick(0)
    game.tick(.25)
    assert game.dash(player.id)
    game.tick(.25)
    assert player.hp == 100 and player.stunned_until == 0


def test_book_locks_aim_so_fly_can_escape_and_does_not_attack_disconnected_target():
    game, (player, other) = fighting(2)
    player.x, player.y = 108, 28
    game.tick(0)
    assert game.zhukov_book_target == player.id
    player.x, player.y = 0, 0
    game.tick(.6)
    assert player.hp == 100 and player.stunned_until == 0
    game.disconnect(player.id)
    assert game._zhukov_target() is other


def test_book_trigger_radius_sweeps_fast_crossing_and_speed_is_configurable():
    game, (player,) = fighting(zhukov_book_radius=5, zhukov_speed=12)
    player.x, player.y = 150, 50
    old = game.man_x, game.man_y
    game.tick(.1)
    assert math.hypot(game.man_x - old[0], (game.man_y - old[1]) * 2) == pytest.approx(1.2)
    game.man_x, game.man_y = 90, 20
    player.x, player.y = 125, 28
    game._update_zhukov_book(.1, {player.id: (70, 28)}, (90, 20))
    assert game.zhukov_book_target == player.id


@pytest.mark.parametrize("state", ["preparation", "interview"])
def test_questions_embarrass_or_reflect_exactly_opposite_without_damaging_boss(state):
    game, _ = fighting()
    game.zhukov_state = state
    question = TheoryQuestion("?", game.man_x - 5, game.man_y + 5, 14, 0, 123)
    game.questions = [question]
    before = game.boss_hp
    game._move_questions(1, {}, (game.man_x, game.man_y))
    assert game.boss_hp == before
    if state == "preparation":
        assert not game.questions and game.zhukov_blush > 0
    else:
        assert game.questions == [question] and question.reflected
        assert math.hypot(question.vx, question.vy * 2) == pytest.approx(56)
        assert question.vx < 0
        old_velocity = question.vx, question.vy
        game.man_x = 0
        game._move_questions(.1, {}, (0, game.man_y))
        assert (question.vx, question.vy) == old_velocity


def test_spawn_uses_catalog_random_colors_and_horizontal_visible_letters():
    game, _ = fighting()
    for _ in range(20):
        game._spawn_question()
    assert all(q.text in QUESTIONS and 0 <= q.hue < 360 for q in game.questions)
    assert len({q.hue for q in game.questions}) > 1
    assert all(q.angle == 0 and len({row for _, row, _ in q.cells()}) == 1 for q in game.questions)
    game._move_questions(.1, {}, (game.man_x, game.man_y))
    assert all(q.angle == 0 and len({row for _, row, _ in q.cells()}) == 1 for q in game.questions)
    cells = glyph_cells(("JAVA",), 50, 20, math.pi / 2)
    assert len({row for _, row, _ in cells}) > 1
    assert len({col for col, _, _ in cells}) == 1


@pytest.mark.parametrize("state", ["preparation", "interview"])
def test_incoming_question_stays_horizontal_while_approaching_boss(state):
    game, _ = fighting()
    game.zhukov_state = state
    question = TheoryQuestion("JAVA Core?", 20, 10, 0, 0, 42)
    game.questions = [question]
    for _ in range(3):
        before = question.x, question.y
        game._move_questions(.1, {}, (game.man_x, game.man_y))
        assert (question.x, question.y) != before
        assert not question.reflected and question.angle == 0
        assert len({row for _, row, _ in question.cells()}) == 1
        assert game.snapshot()["zhukov"]["questions"][0]["cells"] == question.cells()


def test_question_starts_rotating_only_for_time_after_contact():
    game, _ = fighting()
    game.zhukov_state = "interview"
    game.man_x, game.man_y = 90, 20
    question = TheoryQuestion("JAVA?", 80, 30, 14, 0, 42)
    game.questions = [question]
    # The rightmost glyph first reaches column 90 after moving 7.5 cells.
    # Sweeping in half-cell steps reaches it at t = 15 / 28 of this frame.
    game._move_questions(1, {}, (90, 20))
    assert question.reflected
    assert question.angle == pytest.approx(.9 * (1 - 15 / 28))
    angle = question.angle
    game._move_questions(.2, {}, (90, 20))
    assert question.angle == pytest.approx(angle + .9 * .2)
    assert len({row for _, row, _ in question.cells()}) > 1


def test_keyboard_still_rotates_without_question_reflection():
    game, _ = fighting()
    keyboard = FlyingKeyboard(50, 10, 0, 0)
    result, _ = game._sweep_zhukov_projectile(keyboard, .5, {})
    assert result == "moved" and keyboard.angle == pytest.approx(.45)


def test_moving_boss_cannot_skip_question_between_frames():
    game, _ = fighting()
    game.man_x, game.man_y = 100, 20
    game.questions = [TheoryQuestion("?", 80, 25, 0, 0, 42)]
    game._move_questions(0, {}, (40, 20))
    assert not game.questions and game.zhukov_blush > 0


def test_reflected_question_sweeps_fast_fly_and_dash_does_not_consume_hit():
    game, (player,) = fighting(zhukov_question_damage=7)
    player.x, player.y = 40, 10
    question = TheoryQuestion("?", 0, 11, 1000, 0, 10, reflected=True)
    game.questions = [question]
    game._move_questions(.1, {}, (game.man_x, game.man_y))
    assert player.hp == 93 and player.id in question.hit_players
    question.x, question.y, question.vx, question.vy = 42, 11, 0, 0
    question.hit_players.clear()
    assert game.dash(player.id)
    game._move_questions(0, {}, (game.man_x, game.man_y))
    assert player.hp == 93 and player.id not in question.hit_players
    player.dash_remaining = 0
    game._move_questions(0, {}, (game.man_x, game.man_y))
    assert player.hp == 86


def test_flying_keyboard_hits_first_player_only():
    game, (first, second) = fighting(2, zhukov_keyboard_damage=9)
    first.x, first.y, second.x, second.y = 40, 10, 80, 10
    keyboard = FlyingKeyboard(0, 11, 1000, 0)
    result, _ = game._sweep_zhukov_projectile(keyboard, .1, {})
    assert result == "consumed" and first.hp == 91 and second.hp == 100


def test_vu_threshold_is_strict_and_existing_questions_switch_language_during_pause():
    game, (player,) = fighting(zhukov_speed=18)
    game.zhukov_state = "interview"
    game.boss_hp = 16
    question = TheoryQuestion(QUESTIONS[0], 50, 20, 20, 0, 123, .4, True, {player.id})
    game.questions = [question]
    hit(game, 1)
    assert game.boss_hp == 15 and game.phase == g.PLAYING
    hit(game, 1)
    assert game.boss_hp == 14 and game.boss_max_hp == 300
    assert game.scene == "zhukov_vu_intro" and game.message == "I will be back"
    assert game.timer == g.VU_INTRO_SECONDS
    assert question.text == ENGLISH_QUESTIONS[0] and question.hit_players == {player.id}
    assert question.reflected and question.hue == 123
    assert not game.attack(player.id, 100, 30) and not game._damage(player, 1000, "pause")
    game.tick(g.VU_INTRO_SECONDS - .01)
    assert (question.x, question.y, question.angle) == (50, 20, .4)
    assert game.scene == "zhukov_vu_intro" and not game.coconuts
    game.tick(.01)
    assert game.zhukov_state == "vu" and game.phase == g.PLAYING
    position = game.man_x, game.man_y
    game.zhukov_question_timer = .1
    game.tick(.4)
    assert (game.man_x, game.man_y) != position
    assert all(q.text in ENGLISH_QUESTIONS for q in game.questions) and len(game.questions) >= 2
    assert len(game.coconuts) == 1 and game.coconuts[0].falling and 3 <= game.coconuts[0].hits <= 5
    assert game.zhukov_stage_timer == 0 and game.phase == g.PLAYING


def test_fractional_damage_remains_credited_when_entering_vu_with_half_hp():
    game, (player,) = fighting(zhukov_hp=11)
    game._damage_boss("boss", 10)
    game._damage_boss("boss", .5, player.id)
    assert game.scene == "zhukov_vu_intro" and game.boss_hp == .5
    assert player.damage_dealt == .5
    game.tick(g.VU_INTRO_SECONDS)
    game._damage_boss("boss", 1, player.id)
    assert game.scene == "zhukov_death" and player.damage_dealt == 1


def enter_vu(game, player):
    game._damage_boss("boss", game.boss_hp, player.id)
    assert game.scene == "zhukov_vu_intro" and game.boss_hp == 1
    game.tick(g.VU_INTRO_SECONDS)
    assert game.zhukov_state == "vu" and game.phase == g.PLAYING
    game.zhukov_coconut_timer = 1000


def test_coconut_falls_then_cracks_for_one_and_a_half_seconds_and_dash_protects_from_ban():
    game, (near, dashing, outside) = fighting(3, player_hp=3)
    enter_vu(game, near)
    near.x, near.y = 48, 20
    dashing.x, dashing.y = 66, 20
    outside.x, outside.y = 55, 33
    coconut = Coconut(58, 20 - g.COCONUT_FALL_SPEED * .1, 20, 4, "ban")
    game.coconuts.append(coconut)
    game.tick(.1)
    landed = game.snapshot()["zhukov"]["coconuts"][0]
    assert not coconut.falling and landed["crack"] == pytest.approx(0) and landed["cells"]
    game.tick(COCONUT_CRACK_SECONDS - .01)
    assert not game.coconut_effects and near.hp == 3
    dashing.dash_remaining = .5
    game.tick(.01)
    assert [p.hp for p in (near, dashing, outside)] == [1, 3, 3]
    assert not game.coconuts and len(game.flying_keyboards) == 1
    assert game.snapshot()["zhukov"]["coconut_effects"][0]["kind"] == "ban"
    game.tick(1)
    assert near.hp == 1 and not game.coconut_effects


def test_mock_interview_pulls_all_nearby_flies_and_throws_one_keyboard():
    game, (left, right, outside) = fighting(3)
    enter_vu(game, left)
    left.x, left.y = 45, 23
    right.x, right.y = 67, 20
    outside.x, outside.y = 80, 30
    right.dash_remaining = .4
    game.coconuts = [Coconut(60, 20, 20, 4, "mock", .01)]
    game.tick(.01)
    x, y = game.coconut_effects[0]["x"], game.coconut_effects[0]["y"]
    assert left.center == pytest.approx((x, y))
    assert right.center == pytest.approx((x, y))
    assert (outside.x, outside.y) == (80, 30)
    assert all(p.hp == 100 for p in (left, right, outside))
    assert not game.coconuts and len(game.flying_keyboards) == 1


def test_mock_interview_pull_stops_at_a_moving_crate():
    game, (player,) = fighting()
    enter_vu(game, player)
    player.x, player.y = 40, 20
    crate = {"x": 49, "y": 20, "w": 12, "h": 5, "style": 0, "label": "Skillbox", "angle": 0}
    game.zhukov_obstacles = [crate]
    game.coconuts = [Coconut(64, 22, 22, 3, "mock", .02)]
    game.tick(.02)
    assert crate["x"] > 49
    assert player.x + g.FLY_W == pytest.approx(crate["x"])
    assert player.learning_until == 0


def test_falling_coconut_sweeps_into_boss_and_heals_only_to_vu_limit():
    game, (player,) = fighting()
    enter_vu(game, player)
    game.man_x, game.man_y = 100, 25
    game.coconuts = [Coconut(110, 23, 50, 3, "ban")]
    game.tick(.1)
    assert game.boss_hp == 4 and not game.coconuts and not game.flying_keyboards
    assert game.coconut_effects[0]["kind"] == "heal"
    game.boss_hp = 13
    game.coconuts = [Coconut(110, 23, 50, 5, "mock")]
    game.tick(.1)
    assert game.boss_hp == 14 and not game.coconuts
    game.boss_hp = 14.5
    game.coconuts = [Coconut(110, 23, 50, 5, "mock")]
    game.tick(.1)
    assert game.boss_hp == 14.5 and not game.coconuts


@pytest.mark.parametrize("hits", [3, 4, 5])
def test_coconut_blocks_shots_and_last_hit_forces_friendly_fire(hits):
    game, (shooter, ally) = fighting(2, player_hp=3)
    enter_vu(game, shooter)
    shooter.x, shooter.y = 5, 40
    ally.x, ally.y = 46, 23
    game.man_x, game.man_y = 80, 20
    coconut = Coconut(50, 25, 55, hits, "mock")
    game.coconuts = [coconut]
    overload_end = shooter.skills.e_until = game.elapsed + 1
    shooter.skills.overload_cap = game.elapsed + 2
    for _ in range(hits - 1):
        game.balls = [g.Ball(0, coconut.y, 3500, 0, 0, shooter.id, "fire", 7)]
        game.tick(g.TICK)
        assert not game.balls and game.boss_hp == 1 and ally.hp == 3 and not game.coconut_effects
    game.balls = [g.Ball(0, coconut.y, 3500, 0, 0, shooter.id, overload=True)]
    game.tick(g.TICK)
    assert game.boss_hp == 1 and ally.hp == 1 and shooter.hp == 3
    assert not game.coconuts and len(game.flying_keyboards) == 1
    assert shooter.skills.e_until == overload_end


def test_electric_beam_neutralizes_coconuts_and_respects_obstacles():
    game, (shooter, ally) = fighting(2)
    enter_vu(game, shooter)
    shooter.x, shooter.y = 5, 18
    ally.x, ally.y = 47, 18
    game.man_x, game.man_y = 110, 30
    game.zhukov_obstacles = [{"x": 24, "y": 17, "w": 12, "h": 6, "style": 0, "label": "Skillbox"}]
    game.coconuts = [Coconut(50, 20, 20, 3, "ban", .25)]
    shooter.effects["lightning"] = Effect(game.elapsed + 1)
    assert game.set_fire(shooter.id, True, 50, 20)
    game.tick(.1)
    assert game.coconuts and not game.coconut_effects
    game.zhukov_obstacles.clear()
    game.tick(.3)
    assert not game.coconuts and not game.flying_keyboards
    assert ally.hp == 100 and game.coconut_effects[0]["kind"] == "lightning"


def test_vu_overkill_then_death_is_immune_and_only_finishes_once():
    game, (player,) = fighting(zhukov_hp=2)
    game._spawn_question()
    game.flying_keyboards = [FlyingKeyboard(50, 10, 10, 0)]
    hit(game, 50)
    assert game.scene == "zhukov_vu_intro" and game.boss_hp == 1 and not game.balls
    game.tick(g.VU_INTRO_SECONDS)
    game.coconuts.append(Coconut(50, 10, 20, 4, "ban"))
    game._damage_boss("boss", 50, player.id)
    assert game.phase == g.CUTSCENE and game.scene == "zhukov_death" and game.timer == g.DEATH_SECONDS
    assert not game.questions and not game.flying_keyboards and not game.balls and not game.coconuts
    assert not game.attack(player.id, 100, 30) and not game._damage(player, 1000, "death scene")
    game.tick(g.DEATH_SECONDS - 1e-6)
    assert game.phase == g.CUTSCENE
    game.tick(1e-6)
    assert game.phase == g.MATCH_OVER and game.message == "Victory! Кирилл Жуков defeated!"
    game._resolve_round()
    assert game.phase == g.MATCH_OVER
    assert game.start(player.id)
    assert game.boss_hp == 2 and not game.zhukov_dead and not player.stunned_until
    assert game.zhukov_state == "preparation" and game.zhukov_stage_timer == 30


def test_defeat_and_new_boss_selection_clear_all_new_state():
    game, (player,) = fighting()
    game._spawn_question()
    game.flying_keyboards = [FlyingKeyboard(50, 10, 10, 0)]
    player.stunned_until = game.elapsed + 2
    game._eliminate(player, "down")
    game.tick(0)
    assert game.phase == g.ROUND_OVER and not game.questions and not game.flying_keyboards
    assert game.update_settings(player.id, {"boss_type": "mentor"}) is None
    assert game.start(player.id)
    assert game.boss_type == "mentor" and not player.stunned_until


def test_disconnect_during_death_does_not_restart_or_interrupt_final_animation():
    game, (player,) = fighting(zhukov_hp=1)
    enter_vu(game, player)
    assert player.damage_dealt == 0
    hit(game, 1)
    game.disconnect(player.id)
    game.tick(1)
    assert game.scene == "zhukov_death" and game.timer == g.DEATH_SECONDS - 1
    game.tick(g.DEATH_SECONDS - 1)
    assert game.phase == g.MATCH_OVER


@pytest.mark.parametrize("high", [False, True])
def test_all_zhukov_setting_boundaries_are_accepted(high):
    values = dict(zip(("zhukov_hp", "zhukov_speed", "zhukov_book_radius", "zhukov_book_damage",
                       "zhukov_stun_duration", "zhukov_book_cooldown", "zhukov_stage_duration",
                       "zhukov_heal_percent", "zhukov_question_interval", "zhukov_question_speed",
                       "zhukov_question_damage", "zhukov_ricochet_multiplier", "zhukov_keyboard_damage"),
                      (10000, 200, 80, 10000, 5, 30, 300, 100, 10, 100, 10000, 10, 10000)
                      if high else (1, 0, 1, 0, 0, .1, 1, 0, .2, 1, 0, 1, 0)))
    game, (player,) = fighting()
    game.phase = g.ROUND_OVER
    assert game.update_settings(player.id, values) is None
    assert asdict(game.settings) | values == asdict(game.settings)


@pytest.mark.parametrize("key,bad", [
    ("zhukov_hp", 0), ("zhukov_hp", 2.5), ("zhukov_speed", -1), ("zhukov_speed", math.nan),
    ("zhukov_book_radius", 0), ("zhukov_book_radius", 81), ("zhukov_book_damage", True),
    ("zhukov_stun_duration", 6), ("zhukov_book_cooldown", 0), ("zhukov_stage_duration", 0),
    ("zhukov_heal_percent", 101), ("zhukov_heal_percent", -1), ("zhukov_question_interval", 0),
    ("zhukov_question_speed", "14"), ("zhukov_question_damage", .1),
    ("zhukov_ricochet_multiplier", .5), ("zhukov_keyboard_damage", -1),
])
def test_invalid_settings_are_atomic(key, bad):
    game, (player,) = fighting()
    game.phase = g.ROUND_OVER
    before = game.settings
    assert game.update_settings(player.id, {"boss_hp": 999, key: bad}) == "invalid"
    assert game.settings == before


def test_full_settings_payload_fits_and_zhukov_is_isolated_between_rooms():
    with TestClient(app) as client:
        code, other = [client.post("/api/rooms").json()["code"] for _ in range(2)]
        with client.websocket_connect(f"/ws/{code}") as host, client.websocket_connect(f"/ws/{code}") as guest:
            host.send_json({"t": "join", "name": "Host"})
            welcome = host.receive_json()
            guest.send_json({"t": "join", "name": "Guest"})
            guest.receive_json()
            config = asdict(g.RoomSettings().updated({"boss_type": "zhukov", "zhukov_hp": 400}))
            payload = json.dumps({"t": "settings", "settings": config}, indent=1)
            assert len(payload) < MAX_MESSAGE_CHARS
            host.send_text(payload)
            for _ in range(120):
                state = guest.receive_json()
                if state.get("boss", {}).get("type") == "zhukov":
                    break
            assert state["boss"]["hp"] == 400 and state["settings"] == config
            assert ROOMS[other].game.boss_type == "timur"
            assert ROOMS[code].game.start(welcome["id"])
            assert ROOMS[code].game.boss_max_hp == 800
        ROOMS[code].task.cancel()
        ROOMS[other].task.cancel()


@pytest.mark.parametrize("count", [0, 1, 16])
def test_obstacles_are_created_per_zhukov_wave_and_reset(count):
    game = g.Game(random.Random(17))
    players = [game.add_player(str(i)) for i in range(10)]
    assert game.update_settings(players[0].id, {"boss_type": "zhukov", "zhukov_obstacle_count": count}) is None
    assert game.start(players[0].id)
    obstacles = game.snapshot()["zhukov"]["obstacles"]
    assert len(obstacles) == count
    assert len({(o["x"], o["y"]) for o in obstacles}) == count
    for o in obstacles:
        assert o["label"] in g.ZHUKOV_OBSTACLE_LABELS
        assert not game._pickup_position_free(o["x"] + o["w"] / 2, o["y"] + o["h"] / 2)
        for p in players:
            assert not (o["x"] - g.FLY_W < p.x < o["x"] + o["w"] and
                        o["y"] - g.FLY_H < p.y < o["y"] + o["h"])
    game._clear_arena("mentor")
    assert game.snapshot()["zhukov"]["obstacles"] == []


@pytest.mark.parametrize("bad", [-1, 17, 1.5, True])
def test_obstacle_count_rejects_invalid_values(bad):
    game = g.Game()
    player = game.add_player("host")
    assert game.update_settings(player.id, {"zhukov_obstacle_count": bad}) == "invalid"
    assert game.settings.zhukov_obstacle_count == 3


@pytest.mark.parametrize("side", ["left", "right", "top", "bottom"])
@pytest.mark.parametrize("dashing", [False, True])
def test_obstacle_blocks_full_fly_path_during_movement_and_dash(side, dashing):
    game, (player,) = fighting(zhukov_obstacle_count=1, player_speed=200, dash_distance=100)
    o = {"x": 40, "y": 10, "w": 19, "h": 5, "label": "Skillbox", "style": 0}
    game.zhukov_obstacles = [o]
    positions = {
        "left": (o["x"] - g.FLY_W - 2, o["y"], 1, 0, o["x"] - g.FLY_W),
        "right": (o["x"] + o["w"] + 2, o["y"], -1, 0, o["x"] + o["w"]),
        "top": (o["x"], o["y"] - g.FLY_H - 2, 0, 1, o["y"] - g.FLY_H),
        "bottom": (o["x"], o["y"] + o["h"] + 2, 0, -1, o["y"] + o["h"]),
    }
    player.x, player.y, dx, dy, boundary = positions[side]
    game.set_input(player.id, dx, dy)
    if dashing:
        assert game.dash(player.id)
    hp = player.hp
    game._move_flies(.3)
    assert (player.x if dx else player.y) == pytest.approx(boundary)
    assert player.hp == hp


def test_interview_separation_avoids_obstacle_at_nearest_boss_edge():
    game, (player,) = fighting()
    game.man_x, game.man_y = 60, 20
    game.zhukov_obstacles = [{"x": 40, "y": 20, "w": 19, "h": 5, "label": "Skillbox", "style": 0}]
    player.x, player.y = 61, 21
    game._separate_zhukov_fly(player)
    o = game.zhukov_obstacles[0]
    assert not (o["x"] - g.FLY_W < player.x < o["x"] + o["w"] and
                o["y"] - g.FLY_H < player.y < o["y"] + o["h"])
    assert not (game.man_x - g.FLY_W < player.x < game.man_x + g.ZHUKOV_W and
                game.man_y - g.FLY_H < player.y < game.man_y + g.ZHUKOV_H)


@pytest.mark.parametrize("start,vx", [(10, 160), (80, -100), (45, 100)])
def test_player_shots_cannot_tunnel_through_obstacles(start, vx):
    game, _ = fighting()
    game.man_x, game.man_y = 100, 20
    game.zhukov_obstacles = [{"x": 40, "y": 25, "w": 19, "h": 5, "label": "Skillbox", "style": 0}]
    game.balls = [g.Ball(start, 27, vx, 0, 0)]
    game._move_balls(1)
    assert not game.balls
    assert game.boss_hp == game.boss_max_hp


def test_shot_hits_first_boss_before_obstacle_and_can_miss_obstacle():
    game, _ = fighting()
    game.zhukov_obstacles = [{"x": 70, "y": 25, "w": 19, "h": 5, "label": "Skillbox", "style": 0}]
    game.man_x, game.man_y = 40, 20
    game.balls = [g.Ball(10, 27, 150, 0, 0)]
    game._move_balls(1)
    assert game.boss_hp == game.boss_max_hp - 1 and not game.balls
    game.man_x, game.man_y = 120, 20
    game.balls = [g.Ball(10, 24, 150, 0, 0)]
    game._move_balls(1)
    assert game.boss_hp == game.boss_max_hp - 2 and not game.balls


def test_shot_prefers_obstacle_on_equal_contact_with_boss():
    game, _ = fighting()
    game.man_x, game.man_y = 40, 20
    game.zhukov_obstacles = [{"x": 40, "y": 25, "w": 19, "h": 5, "label": "Skillbox", "style": 0}]
    game.balls = [g.Ball(10, 27, 100, 0, 0)]
    game._move_balls(1)
    assert game.boss_hp == game.boss_max_hp and not game.balls


def test_shot_damage_is_credited_only_when_it_reaches_boss():
    game, (player,) = fighting()
    game.man_x, game.man_y = 100, 20
    game.zhukov_obstacles = [{"x": 40, "y": 25, "w": 19, "h": 5, "label": "Skillbox", "style": 0}]
    game.balls = [g.Ball(10, 27, 150, 0, 0, player.id)]
    game._move_balls(1)
    assert player.damage_dealt == 0 and game.boss_hp == game.boss_max_hp

    game.zhukov_obstacles.clear()
    game.balls = [g.Ball(10, 27, 150, 0, 0, player.id)]
    game._move_balls(1)
    assert player.damage_dealt == 1 and game.boss_hp == game.boss_max_hp - 1


def test_fire_projectile_only_burns_and_credits_boss_after_clearing_obstacle():
    game, (player,) = fighting()
    game.man_x, game.man_y = 100, 20
    game.zhukov_obstacles = [{"x": 40, "y": 25, "w": 19, "h": 5, "label": "Skillbox", "style": 0}]
    game.balls = [g.Ball(10, 27, 150, 0, 0, player.id, "fire", 3)]
    game._move_balls(1)
    assert game.boss_hp == game.boss_max_hp and player.damage_dealt == 0
    assert not game.pickups.burns and not game.balls

    game.zhukov_obstacles.clear()
    game.balls = [g.Ball(10, 27, 150, 0, 0, player.id, "fire", 3)]
    game._move_balls(1)
    assert game.boss_hp == game.boss_max_hp - 3 and player.damage_dealt == 3
    assert game.pickups.burns["boss"].owner_id == player.id


@pytest.mark.parametrize("weapon", ["lightning", "cryo"])
def test_queen_beams_stop_at_obstacles_without_companion_duplication(weapon):
    game, (player,) = fighting()
    game.man_x, game.man_y = 100, 20
    game.zhukov_obstacles = [{"x": 40, "y": 20, "w": 19, "h": 20, "label": "Skillbox", "style": 0}]
    player.x, player.y = 10, 26
    player.effects[weapon] = g.Effect(game.elapsed + 10)
    player.class_id = "queen"
    player.skills.brood = 3
    assert game.set_fire(player.id, True, 180, 27)
    rays = game._player_laser_rays(player)
    assert len(rays) == 1
    assert all(end[0] == pytest.approx(40) and target is None for _, end, target in rays)
    game.tick(.2)
    assert game.boss_hp == game.boss_max_hp and player.damage_dealt == 0
    assert not game.pickups.frozen


def test_eye_lasers_stop_at_obstacle_and_do_not_damage_boss_behind_it():
    game, (player,) = fighting(eye_laser_dps=20)
    game.man_x, game.man_y = 100, 20
    game.zhukov_obstacles = [{"x": 40, "y": 25, "w": 19, "h": 5, "label": "Skillbox", "style": 0}]
    player.x, player.y = 10, 26
    player.effects["eye_laser"] = g.Effect(game.elapsed + 10)
    assert game.set_fire(player.id, True, 180, 26.5)
    rays = game._player_laser_rays(player)
    assert all(end == pytest.approx((40, 26.5)) and target is None for _, end, target in rays)
    assert all(end[0] == pytest.approx(40) for _, end in game.snapshot()["players"][0]["laser_rays"])
    game.tick(.2)
    assert game.boss_hp == game.boss_max_hp
    game.zhukov_obstacles.clear()
    assert game.set_fire(player.id, True, 180, 26.5)
    game.tick(.2)
    assert game.boss_hp == game.boss_max_hp - 4


def obstacle(x, y, style=1, angle=0):
    return {"x": x, "y": y, "w": 19, "h": 5, "label": "Skillbox",
            "style": style, "angle": angle, "orbit": 0.0}


def test_crates_and_buildings_move_and_freeze_during_cutscenes():
    game, (player,) = fighting(zhukov_stage_duration=300)
    player.x, player.y = 150, 2
    game.zhukov_obstacles = [obstacle(10, 10, 0), obstacle(30, 45, 1)]
    game.tick(.5)
    box, building = game.zhukov_obstacles
    assert (box["x"], box["y"]) == pytest.approx((14, 10))
    assert building["x"] == pytest.approx(34)
    assert building["y"] == pytest.approx(45)
    game._begin_scene("zhukov_drink")
    positions = [(o["x"], o["y"]) for o in game.zhukov_obstacles]
    game.tick(1)
    assert [(o["x"], o["y"]) for o in game.zhukov_obstacles] == positions


def test_single_crate_gets_a_random_direction_and_moves_in_a_real_wave():
    game, _ = fighting(zhukov_obstacle_count=1, zhukov_stage_duration=300)
    crate = game.zhukov_obstacles[0]
    assert crate["style"] == 0 and crate["angle"] != 0
    start = crate["x"], crate["y"]
    game.tick(.1)
    assert (crate["x"], crate["y"]) != start


@pytest.mark.parametrize("style,min_y", [(0, g.ZHUKOV_CRATE_MIN_Y), (1, g.ZHUKOV_BUILDING_MIN_Y)])
def test_obstacles_reflect_below_hud_without_clipping_labels(style, min_y):
    game, (player,) = fighting(zhukov_stage_duration=300)
    player.x, player.y = 150, 50
    game.zhukov_obstacles = [obstacle(20, min_y, style=style, angle=-math.pi / 2)]
    game.tick(g.TICK)
    moving = game.zhukov_obstacles[0]
    assert moving["y"] == min_y
    game.tick(.5)
    assert moving["y"] > min_y


def test_building_contact_sticks_fly_for_one_second_then_releases_it():
    game, (player,) = fighting(player_speed=100, zhukov_stage_duration=300, zhukov_question_damage=1)
    game.man_x, game.man_y = 120, 10
    game.zhukov_obstacles = [obstacle(40, 25, angle=math.pi / 2)]
    player.x, player.y = 29, 25
    game.set_input(player.id, 1, 0)
    assert game.dash(player.id)
    game.tick(.15)
    assert player.learning_until > game.elapsed
    assert player.learning_building == 0 and player.dash_remaining == 0
    assert not game.dash(player.id)
    assert game.attack(player.id, 180, 25)  # Learning prevents movement, not firing.
    assert game.snapshot()["players"][0]["learning"]
    question = TheoryQuestion("Q", *player.center, 0, 0, 0)
    game._sweep_zhukov_projectile(question, 0, {player.id: (player.x, player.y)})
    assert player.hp == 99  # No dash immunity survives the collision.
    offset = (player.x - game.zhukov_obstacles[0]["x"], player.y - game.zhukov_obstacles[0]["y"])
    game.set_input(player.id, -1, 0)
    game.tick(.2)
    assert (player.x - game.zhukov_obstacles[0]["x"], player.y - game.zhukov_obstacles[0]["y"]) == pytest.approx(offset)
    remaining = player.learning_until - game.elapsed
    game.tick(remaining)
    assert not game.snapshot()["players"][0]["learning"]
    before = player.x
    game.tick(.05)
    assert player.x < before
    assert game.dash(player.id)


def test_moving_building_can_catch_a_stationary_fly_and_carry_it():
    game, (player,) = fighting(zhukov_stage_duration=300)
    game.man_x, game.man_y = 100, 5
    game.zhukov_obstacles = [obstacle(30, 40)]
    player.x, player.y = 50, 40
    game.tick(.3)
    assert player.learning_building == 0
    assert player.learning_until > game.elapsed
    assert player.x == pytest.approx(game.zhukov_obstacles[0]["x"] + 19)


def test_building_catches_fly_when_contact_occurs_midway_through_a_diagonal_step():
    game, (player,) = fighting(zhukov_stage_duration=300)
    game.man_x, game.man_y = 120, 10
    game.zhukov_obstacles = [obstacle(30, 30, angle=math.pi / 4)]
    player.x, player.y = 49.05, 26.01
    game.tick(g.TICK)
    assert player.learning_building == 0 and player.learning_until > game.elapsed
    building = game.zhukov_obstacles[0]
    assert g.solid_rects_touch((player.x, player.y, g.FLY_W, g.FLY_H),
                               (building["x"], building["y"], building["w"], building["h"]))


def test_box_blocks_fly_without_starting_learning():
    game, (player,) = fighting(player_speed=100, zhukov_stage_duration=300)
    game.man_x, game.man_y = 120, 10
    game.zhukov_obstacles = [obstacle(40, 25, 0)]
    player.x, player.y = 30, 25
    game.set_input(player.id, 1, 0)
    game.tick(.2)
    assert player.x == pytest.approx(game.zhukov_obstacles[0]["x"] - g.FLY_W)
    assert player.learning_until == 0


def test_moving_crate_stops_at_fly_without_starting_learning():
    game, (player,) = fighting(zhukov_stage_duration=300)
    game.man_x, game.man_y = 100, 5
    crate = obstacle(30, 40, style=0)
    game.zhukov_obstacles = [crate]
    player.x, player.y = 50, 40
    game.tick(.3)
    assert crate["x"] + crate["w"] <= player.x + 1e-8
    assert player.learning_until == 0 and player.learning_building is None


def test_zhukov_collides_with_obstacle_gains_temporary_boost_and_faster_attacks():
    game, (player,) = fighting(zhukov_speed=40, zhukov_book_radius=1, zhukov_stage_duration=300)
    game.man_x, game.man_y = 50, 20
    player.x, player.y = 150, 28
    game.zhukov_obstacles = [obstacle(80, 25, 0)]
    game.zhukov_book_cooldown = 1.5
    game.tick(.25)
    crate = game.zhukov_obstacles[0]
    assert (game.man_x + g.ZHUKOV_W <= crate["x"] + 1e-8 or game.man_x >= crate["x"] + crate["w"] - 1e-8 or
            game.man_y + g.ZHUKOV_H <= crate["y"] + 1e-8 or game.man_y >= crate["y"] + crate["h"] - 1e-8)
    assert game.zhukov_boost_until > game.elapsed
    assert game.zhukov_book_cooldown <= game.settings.zhukov_book_cooldown * g.ZHUKOV_BOOST_COOLDOWN
    # Contact is not refreshed indefinitely while the boss remains touching.
    until = game.zhukov_boost_until
    game.settings = g.replace(game.settings, zhukov_speed=0)
    game.tick(1)
    assert game.zhukov_boost_until == until
    game.tick(until - game.elapsed)
    assert game.snapshot()["zhukov"]["boost_remaining"] == 0


def test_building_contacts_zhukov_without_crossing_him_and_triggers_boost():
    game, (player,) = fighting(zhukov_stage_duration=300)
    game.man_x, game.man_y = 80, 20
    player.x, player.y = 160, 50
    game.zhukov_obstacles = [obstacle(60, 25)]
    game.tick(.3)
    building = game.zhukov_obstacles[0]
    assert building["x"] + building["w"] <= game.man_x + 1e-8
    assert game.zhukov_boost_until > game.elapsed


def test_brief_contact_during_a_diagonal_boss_move_still_triggers_boost():
    game, (player,) = fighting(zhukov_speed=40, zhukov_book_radius=1, zhukov_stage_duration=300)
    game.man_x, game.man_y = 57.95, 10
    player.x, player.y = 150, 0
    game.zhukov_obstacles = [obstacle(80, 29.99, 0)]
    game.tick(g.TICK)
    assert game.man_y + g.ZHUKOV_H < 29.99
    assert game.zhukov_boost_until > game.elapsed


def test_attached_fly_is_not_carried_through_another_obstacle():
    game, (player,) = fighting(zhukov_stage_duration=300)
    game.man_x, game.man_y = 120, 10
    game.zhukov_obstacles = [obstacle(30, 30), obstacle(58, 30, 0)]
    player.x, player.y = 49, 30
    game._teach_fly(player, 0, game.elapsed)
    game.tick(1)
    assert player.x + g.FLY_W <= game.zhukov_obstacles[1]["x"] + 1e-8
    assert game.zhukov_obstacles[0]["x"] + 19 <= player.x + 1e-8


def test_boost_doubles_zhukov_speed_and_shortens_book_cooldown():
    game, (player,) = fighting(zhukov_speed=10, zhukov_book_radius=1, zhukov_stage_duration=300)
    game.man_x, game.man_y = 40, 20
    player.x, player.y = 150, 28
    game.zhukov_boost_until = game.elapsed + 3
    game.tick(.5)
    assert game.man_x == pytest.approx(50)
    game.zhukov_book_timer = .01
    game.zhukov_book_target = player.id
    game.zhukov_book_struck = True
    game.tick(.01)
    assert game.zhukov_book_cooldown == pytest.approx(game.settings.zhukov_book_cooldown * .25)


def test_interview_buildings_change_labels_approach_and_orbit_without_crossing_boss():
    game, (player,) = fighting(zhukov_stage_duration=300)
    player.x, player.y = 175, 54
    game.zhukov_obstacles = [obstacle(4, 10, 0), obstacle(4, 21), obstacle(4, 40, 0),
                             obstacle(175, 21), obstacle(65, 53, 0), obstacle(115, 53)]
    original = [o["label"] for o in game.zhukov_obstacles]
    game.zhukov_heal_from = game.boss_hp
    game._begin_scene("zhukov_drink")
    game.tick(g.DRINK_SECONDS)
    labels = [o["label"] for o in game.snapshot()["zhukov"]["obstacles"]]
    assert labels[1::2] == list(g.ZHUKOV_INTERVIEW_LABELS)
    assert labels[0::2] == original[0::2]
    building = game.zhukov_obstacles[1]
    start = building["x"], building["y"]
    start_angle = building["orbit"]
    center = game.man_x + g.ZHUKOV_W / 2, game.man_y + g.ZHUKOV_H / 2
    def distance():
        return math.hypot(building["x"] + building["w"] / 2 - center[0],
                          (building["y"] + building["h"] / 2 - center[1]) * 2)
    initial = distance()
    for _ in range(150):
        game.tick(g.TICK)
        for o in game.zhukov_obstacles:
            assert not (game.man_x < o["x"] + o["w"] and game.man_x + g.ZHUKOV_W > o["x"] and
                        game.man_y < o["y"] + o["h"] and game.man_y + g.ZHUKOV_H > o["y"])
    assert (building["x"], building["y"]) != start
    assert building["orbit"] > start_angle
    assert distance() < initial
    game._begin_scene("zhukov_return")
    game.tick(g.RETURN_SECONDS)
    assert [o["label"] for o in game.snapshot()["zhukov"]["obstacles"]] == original


@pytest.mark.parametrize("style", [0, 1])
def test_moving_obstacle_catches_shot_between_frames(style):
    game, _ = fighting()
    game.zhukov_obstacles = [obstacle(40, 35, style)]
    game.balls = [g.Ball(50, 27, 0, 0, 0)]
    game._move_balls(.1, previous_obstacles=[(40, 15)])
    assert not game.balls
    assert game.boss_hp == game.boss_max_hp


def test_moving_building_blocks_beam_for_the_time_it_crosses_the_path():
    game, (player,) = fighting(eye_laser_dps=10)
    game.man_x, game.man_y = 100, 20
    player.x, player.y = 10, 26
    game.zhukov_obstacles = [obstacle(40, 30)]
    game._previous_obstacles = [(40, 20)]
    game._previous_flies = {player.id: (player.x, player.y)}
    game._previous_bosses = {key: position for key, (_, position, _) in game._boss_shapes().items()}
    player.effects["eye_laser"] = g.Effect(10)
    player.fire_aim, player.fire_until = (180, 26.5), 10
    game.elapsed = 1
    g.UPGRADES["eye_laser"].tick(game, player, player.effects["eye_laser"], 1)
    assert game.boss_hp == game.boss_max_hp - 5


def test_lightning_interception_respects_a_crate_crossing_between_frames():
    game, (player,) = fighting()
    game.man_x, game.man_y = 100, 35
    player.x, player.y = 10, 20
    game.zhukov_obstacles = [obstacle(40, 30, 0)]
    game._previous_obstacles = [(40, 10)]
    player.effects["lightning"] = Effect(game.elapsed + 1)
    assert game.set_fire(player.id, True, 180, 22)
    cells = [(80, 22)]
    assert game._lightning_intercepts(cells, 0)
    assert not game._lightning_intercepts(cells, .5)
    assert game._lightning_intercepts(cells, 1)


def test_zhukov_walks_around_a_box_instead_of_remaining_stuck():
    game, (player,) = fighting(zhukov_speed=40, zhukov_book_radius=1, zhukov_stage_duration=300)
    game.man_x, game.man_y = 50, 20
    player.x, player.y = 150, 28
    game.zhukov_obstacles = [obstacle(80, 25, 0)]
    for _ in range(90):
        game.tick(g.TICK)
        crate = game.zhukov_obstacles[0]
        assert not (game.man_x < crate["x"] + crate["w"] and game.man_x + g.ZHUKOV_W > crate["x"] and
                    game.man_y < crate["y"] + crate["h"] and game.man_y + g.ZHUKOV_H > crate["y"])
    assert game.man_x > crate["x"] + crate["w"]


@pytest.mark.parametrize("style", [0, 1])
def test_obstacle_reaches_and_follows_interview_orbit(style):
    game, (player,) = fighting(zhukov_stage_duration=300)
    player.x, player.y = 0, 0
    game.zhukov_obstacles = [obstacle(4, 30, style)]
    game.zhukov_heal_from = game.boss_hp
    game._begin_scene("zhukov_drink")
    game.tick(g.DRINK_SECONDS)
    if style == 0:
        assert game.snapshot()["zhukov"]["obstacles"][0]["label"] == "Skillbox"
    game.tick(20)
    building = game.zhukov_obstacles[0]
    dx = building["x"] + building["w"] / 2 - game.man_x - g.ZHUKOV_W / 2
    dy = (building["y"] + building["h"] / 2 - game.man_y - g.ZHUKOV_H / 2) * 2
    assert math.hypot(dx, dy) == pytest.approx(g.ZHUKOV_ORBIT_RADIUS, abs=2)
    angle = math.atan2(dy, dx)
    game.tick(5)
    dx = building["x"] + building["w"] / 2 - game.man_x - g.ZHUKOV_W / 2
    dy = (building["y"] + building["h"] / 2 - game.man_y - g.ZHUKOV_H / 2) * 2
    assert (math.atan2(dy, dx) - angle) % math.tau == pytest.approx(5 * g.ZHUKOV_ORBIT_SPEED, abs=.1)
    assert math.hypot(dx, dy) == pytest.approx(g.ZHUKOV_ORBIT_RADIUS, abs=2)


def test_learning_and_boost_freeze_during_cutscene_and_reset_on_new_wave():
    game, (player,) = fighting(zhukov_stage_duration=300)
    game.zhukov_obstacles = [obstacle(40, 25)]
    player.x, player.y = 33, 25
    game._teach_fly(player, 0, game.elapsed)
    game.zhukov_boost_until = game.elapsed + g.ZHUKOV_BOOST_SECONDS
    game.zhukov_heal_from = game.boss_hp
    game._begin_scene("zhukov_drink")
    game.tick(g.DRINK_SECONDS / 2)
    assert player.learning_until - game.elapsed == pytest.approx(1)
    assert game.zhukov_boost_until - game.elapsed == pytest.approx(3)
    game._begin_wave()
    assert player.learning_until == 0 and player.learning_building is None
    assert not player.learning_contacts and game.zhukov_boost_until == 0


def test_obstacle_and_learning_are_shared_only_with_own_room():
    with TestClient(app) as client:
        code, other = [client.post("/api/rooms").json()["code"] for _ in range(2)]
        with client.websocket_connect(f"/ws/{code}") as host, client.websocket_connect(f"/ws/{code}") as guest:
            host.send_json({"t": "join", "name": "Host"})
            welcome = host.receive_json()
            guest.send_json({"t": "join", "name": "Guest"})
            guest.receive_json()
            game = ROOMS[code].game
            game.settings = g.RoomSettings(boss_type="zhukov", zhukov_speed=0)
            assert game.start(welcome["id"])
            game.tick(g.COUNTDOWN_SECONDS)
            game.zhukov_obstacles = [obstacle(40, 25, angle=math.pi / 2)]
            player = game.players[welcome["id"]]
            player.x, player.y = 33, 25
            game._teach_fly(player, 0, game.elapsed)
            for _ in range(120):
                state = guest.receive_json()
                if state.get("t") == "state" and any(p.get("learning") for p in state["players"]):
                    break
            else:
                pytest.fail("Learning state did not reach the guest")
            assert state["zhukov"]["obstacles"][0]["style"] == 1
            assert any(p["id"] == player.id and p["learning"] for p in state["players"])
            assert not ROOMS[other].game.zhukov_obstacles
        ROOMS[code].task.cancel()
        ROOMS[other].task.cancel()
