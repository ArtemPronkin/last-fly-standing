import random
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[1]))
import game as g
from fly_classes import CLASSES
from pickups import Effect, UPGRADES
from zhukov import TheoryQuestion, FlyingKeyboard


def fighting(class_id="ace", boss="timur", **settings):
    game = g.Game(random.Random(81))
    game.settings = g.RoomSettings(boss_type=boss, player_hp=20, boss_hp=10000,
        mentor_hp=10000, zhukov_hp=10000, zhukov_speed=0, mentor_money_rate=0,
        heart_spawn_interval=300, upgrade_spawn_min=300, upgrade_spawn_max=300)
    if settings:
        game.settings = game.settings.updated(settings)
    player = game.add_player("Host")
    assert game.select_class(player.id, class_id) is None
    game.start(player.id)
    game.tick(g.COUNTDOWN_SECONDS)
    game.man_speed = 0
    game.spawn_timer = game.tongue_timer = game.zhukov_question_timer = 10000
    game.mentor_beam_timer = game.mentor_torpedo_timer = 10000
    player.x, player.y = 40, 40
    return game, player


def test_each_player_chooses_own_class_and_changes_only_between_matches():
    game = g.Game()
    host, guest = game.add_player("Host"), game.add_player("Guest")
    assert game.select_class(guest.id, "queen") is None
    assert guest.class_id == "queen" and host.class_id == "ace"
    for invalid in (None, [], {}, True, "unknown"):
        assert game.select_class(guest.id, invalid) == "invalid"
    game.start(host.id)
    assert game.select_class(guest.id, "armored") == "in_progress"
    game.phase = g.PLAYING
    game._begin_scene("bruno_intro")
    assert game.select_class(guest.id, "armored") == "in_progress"
    game._end_defeat()
    assert game.select_class(guest.id, "armored") is None
    game.start(host.id)
    assert guest.class_id == "armored" and guest.skills.chitin
    game.disconnect(guest.id)
    assert game.reconnect(guest.token).class_id == "armored"
    assert g.Game().add_player("Other room").class_id == "ace"


@pytest.mark.parametrize("class_id", CLASSES)
def test_skills_require_living_connected_unstunned_player_and_server_cooldown(class_id):
    game, p = fighting(class_id)
    for key in (None, "passive", "Q", [], {}):
        assert not game.use_skill(p.id, key)
    for prop, value in (("alive", False), ("connected", False), ("stunned_until", 100)):
        before = getattr(p, prop)
        setattr(p, prop, value)
        assert not game.use_skill(p.id, "q")
        setattr(p, prop, before)
    assert not game.use_skill(p.id, "q", float("nan"), 20)
    assert not game.use_skill(p.id, "q", True, 20)
    assert game.use_skill(p.id, "q", 150, 42)
    assert not game.use_skill(p.id, "q")
    assert game.use_skill(p.id, "e")
    assert not game.use_skill(p.id, "e")
    game._begin_scene("bruno_intro")
    before = game._class_snapshot(p)
    game.tick(1)
    assert game._class_snapshot(p) == before
    assert not game.use_skill(p.id, "q")


def test_forsazh_changes_movement_dash_cost_and_expires_inside_large_tick():
    game, p = fighting()
    game.set_input(p.id, 1, 0)
    assert game.use_skill(p.id, "q")


    game.tick(1)
    assert p.x == pytest.approx(40 + 38 * 1.6)
    assert game.dash(p.id) and p.stamina == 75
    game.tick(.5)
    game.set_input(p.id, 0, 0)
    game.tick(3)
    assert game._class_speed(p) == 38 and game._class_dash_cost(p) == 50
    assert not game.use_skill(p.id, "q")
    game.tick(7.5)
    assert game.use_skill(p.id, "q")


@pytest.mark.parametrize("class_id", CLASSES)
def test_cursor_on_own_fly_does_not_prevent_skill_cast(class_id):
    game, p = fighting(class_id)
    assert game.use_skill(p.id, "q", *p.center)
    assert p.skills.facing == (1, 0)


@pytest.mark.parametrize("class_id,damage", [("ace", 1), ("queen", 4)])
def test_class_projectiles_respect_obstacles_and_only_boss_hits_extend_overload(class_id, damage):
    game, p = fighting(class_id, "zhukov")
    game.man_x, game.man_y = 100, 20
    p.x, p.y = 10, 26
    game.zhukov_obstacles = [{"x": 40, "y": 20, "w": 19, "h": 20, "label": "Skillbox", "style": 0}]
    p.skills.brood = 3
    game.use_skill(p.id, "e" if class_id == "ace" else "q", 180, 28)
    before = game.boss_hp
    game.attack(p.id, 180, 28)
    game._move_balls(2)
    assert not game.balls and game.boss_hp == before and p.damage_dealt == 0
    if class_id == "ace":
        assert p.skills.e_until == 4
    game.zhukov_obstacles.clear()
    p.next_attack_at = 0
    game.attack(p.id, 180, 28)
    game._move_balls(2)
    assert before - game.boss_hp == p.damage_dealt == damage
    if class_id == "ace":
        assert p.skills.e_until == pytest.approx(4.2)


def test_forsazh_and_dash_cannot_cross_zhukov_obstacles():
    game, p = fighting("ace", "zhukov")
    p.x, p.y = 10, 26
    game.zhukov_obstacles = [{"x": 40, "y": 20, "w": 19, "h": 20, "label": "Skillbox", "style": 0}]
    game.use_skill(p.id, "q")
    game.set_input(p.id, 1, 0)
    game._move_flies(1)
    assert p.x == 40 - g.FLY_W
    assert game.dash(p.id)
    game._move_flies(.5)
    assert p.x == 40 - g.FLY_W


def test_learning_blocks_movement_and_dash_without_disabling_class_speed_or_fire():
    game, p = fighting("ace", "zhukov")
    game.zhukov_obstacles = [{"x": 40, "y": 25, "w": 19, "h": 5,
                               "label": "Skillbox", "style": 1}]
    p.x, p.y = 33, 25
    game._teach_fly(p, 0, game.elapsed)
    assert game.use_skill(p.id, "q")
    assert game._class_speed(p) == pytest.approx(38 * 1.6)
    p.stamina = 25
    game.set_input(p.id, -1, 0)
    game._move_flies(.1)
    assert p.x == 33 and not game.dash(p.id)
    assert game.attack(p.id, 180, 27)
    game.elapsed = p.learning_until
    assert game.dash(p.id) and p.stamina == 0
    game._eliminate(p, "out")
    assert p.learning_until == 0 and p.learning_building is None and not p.skills.q_until


def test_moving_obstacle_intercepts_ace_shot_without_extending_overload():
    game, p = fighting("ace", "zhukov")
    assert game.use_skill(p.id, "e")
    game.zhukov_obstacles = [{"x": 40, "y": 35, "w": 19, "h": 5,
                               "label": "Skillbox", "style": 0}]
    game.balls = [g.Ball(50, 27, 0, 0, 0, p.id, "normal", 1, True)]
    hp, overload_until = game.boss_hp, p.skills.e_until
    game._move_balls(.1, previous_obstacles=[(40, 15)])
    assert not game.balls and game.boss_hp == hp and p.skills.e_until == overload_until


def test_umbrella_blocks_bruno_before_consuming_class_protection():
    game, p = fighting("armored")
    game.bruno_active = game.bruno_laser_firing = True
    game.bruno_x, game.bruno_y = p.x - 10.5, 0
    aim = (p.center[0], 59)
    game.use_skill(p.id, "e")
    p.effects["umbrella"] = Effect(game.elapsed + 1)
    game._damage_bruno_lasers((aim, aim), {})
    assert p.skills.chitin and p.skills.guard_until == 8
    assert p.hp == p.max_hp and p.id not in game.bruno_laser_hit_players
    p.effects.clear()
    game._damage_bruno_lasers((aim, aim), {})
    assert p.skills.chitin and p.skills.guard_until == 0
    assert p.hp == p.max_hp and p.id in game.bruno_laser_hit_players


def test_overload_hit_extension_cap_and_no_extension_against_writing_timur():
    game, p = fighting()
    assert game.use_skill(p.id, "e")
    assert game._class_attack_cooldown(p) == pytest.approx(.5 / 3)
    assert game.attack(p.id, 100, 42)
    assert not game.attack(p.id, 100, 42)
    for _ in range(30):
        game.balls = [g.Ball(game.man_x + 2, game.man_y + 2, 1, 0, p.color, p.id, overload=True)]
        game._move_balls(0)
    assert p.skills.e_until == 8
    p.skills.e_until = 4
    game.bruno_active = True
    game.balls = [g.Ball(game.man_x + 2, game.man_y + 2, 1, 0, p.color, p.id, overload=True)]
    game._move_balls(0)
    assert p.skills.e_until == 4
    game.bruno_active = False
    game.tick(4)
    assert game._class_attack_cooldown(p) == .5


def test_attack_run_starts_after_dash_and_expires_at_exact_boundary():
    game, p = fighting()
    assert game.dash(p.id)
    game.tick(.49)
    assert p.skills.haste_until == 0 and game._class_attack_cooldown(p) == .5
    game.tick(.01)
    assert not p.dash_remaining
    assert p.skills.haste_until == pytest.approx(2.5)
    assert game._class_attack_cooldown(p) == pytest.approx(.5 / 1.4)
    assert game.attack(p.id, 180, 20)
    assert p.next_attack_at == pytest.approx(game.elapsed + .5 / 1.4)
    game.tick(1.999)
    assert game._class_attack_cooldown(p) == pytest.approx(.5 / 1.4)
    game.tick(.001)
    assert game._class_attack_cooldown(p) == .5
    assert game._class_snapshot(p)["haste_remaining"] == 0


def test_attack_run_refreshes_without_stacking_and_overload_takes_priority():
    game, p = fighting()
    game.dash(p.id)
    game.tick(.5)
    first = p.skills.haste_until
    game.dash(p.id)
    game.tick(.5)
    assert p.skills.haste_until == pytest.approx(first + .5)
    assert game._class_attack_cooldown(p) == pytest.approx(.5 / 1.4)
    game.use_skill(p.id, "e")
    assert game._class_attack_cooldown(p) == pytest.approx(.5 / 3)
    p.skills.e_until = game.elapsed + .5
    game.tick(.5)
    assert game._class_attack_cooldown(p) == pytest.approx(.5 / 1.4)


def test_attack_run_freezes_in_cutscene_and_resets_on_new_wave():
    game, p = fighting()
    game.dash(p.id)
    game.tick(.5)
    game._begin_scene("bruno_intro")
    game.tick(1)
    assert game._class_snapshot(p)["haste_remaining"] == 2
    game.tick(g.BRUNO_INTRO_SECONDS - 1)
    assert game._class_snapshot(p)["haste_remaining"] == 2
    game._begin_wave()
    assert p.skills.haste_until == 0


@pytest.mark.parametrize("class_id", ["armored", "queen"])
def test_other_classes_do_not_gain_attack_run_after_dash(class_id):
    game, p = fighting(class_id)
    game.dash(p.id)
    game.tick(.5)
    assert p.skills.haste_until == 0 and game._class_attack_cooldown(p) == .5


def test_large_tick_does_not_extend_attack_run_beyond_two_seconds():
    game, p = fighting()
    game.dash(p.id)
    game.tick(3)
    assert p.skills.haste_until == pytest.approx(2.5)
    assert game._class_attack_cooldown(p) == .5


def test_cancelled_dash_does_not_grant_attack_run():
    game, p = fighting()
    game.dash(p.id)
    game._begin_absorption()
    game.tick(1)
    assert not p.dash_remaining and p.skills.haste_until == 0


def test_queen_fully_grown_brood_has_three_companions_and_nine_defense_charges():
    game, p = fighting("queen")
    game.tick(30)
    assert p.skills.brood == 3
    assert len(game._brood_positions(p)) == 3
    assert game._class_snapshot(p)["passive"] == "3 / 3"
    assert game.use_skill(p.id, "e")
    assert p.skills.charges == 9


def test_chitin_blocks_full_hit_consumes_attack_and_regenerates_after_ten_seconds():
    game, p = fighting("armored")
    arrow = g.Arrow(p.x + 2, p.y + 1, speed=0)
    game.arrows = [arrow]
    game.tick(.1)
    assert p.hp == p.max_hp and not p.skills.chitin and p.id in arrow.hit_players
    game.tick(9)
    assert p.hp == p.max_hp and not p.skills.chitin
    game._damage(p, 1, "another")
    game.tick(9.9)
    assert not p.skills.chitin
    game.tick(.1)
    assert p.skills.chitin
    assert game._damage(p, 999, "huge") and p.hp == p.max_hp - 1


def test_dash_does_not_consume_chitin_or_team_protection():
    game, p = fighting("armored")
    game.use_skill(p.id, "e")
    game.dash(p.id)
    assert not game._damage(p, 10, "dash")
    assert p.skills.chitin and p.skills.guard_until > 0


def test_team_protection_range_single_charge_and_no_stacking():
    game, p = fighting("armored")
    close, far = game.add_player("Close"), game.add_player("Far")
    close.alive = far.alive = True
    close.x, close.y, far.x, far.y = 45, 40, 100, 40
    game.use_skill(p.id, "e")
    assert close.skills.guard_until == 8 and far.skills.guard_until == 0
    assert game._damage(close, 999, "hit") and close.hp == close.max_hp
    assert close.skills.guard_until == 0
    game._damage(close, 1, "second")
    assert close.hp == close.max_hp - 1
    game._damage(p, 999, "guard first")
    assert p.skills.chitin
    game._damage(p, 999, "chitin second")
    assert not p.skills.chitin and p.alive


def test_barrier_blocks_fast_front_projectiles_for_allies_but_not_back_or_beams():
    game, p = fighting("armored")
    p.skills.chitin = False
    p.skills.chitin_at = 100
    game.use_skill(p.id, "q", 0, 42)
    ally = game.add_player("Ally")
    ally.alive = True
    ally.x, ally.y = p.x, p.y
    arrow = g.Arrow(10, 42, 1500, dx=1, dy=0)
    game.arrows = [arrow]
    game.tick(g.TICK)
    assert not game.arrows and p.hp == p.max_hp and ally.hp == ally.max_hp
    game.arrows = [g.Arrow(65, 42, 1500, dx=-1, dy=0)]
    game.tick(g.TICK)
    assert p.hp == p.max_hp - 1 and ally.hp == ally.max_hp - 1
    game.bruno_active = game.bruno_laser_firing = True
    game.bruno_x, game.bruno_y = p.x - 10.5, 0
    game._damage_bruno_lasers(((p.center[0], 59), (p.center[0], 59)), {})
    assert p.hp == p.max_hp - 2


@pytest.mark.parametrize("kind", ["question", "keyboard", "torpedo", "turnstile"])
def test_barrier_intercepts_all_flying_hazard_types(kind):
    game, p = fighting("armored")
    game.use_skill(p.id, "q", 0, 42)
    if kind in ("question", "keyboard"):
        hazard = TheoryQuestion("JAVA", 10, 42, 1500, 0, 30) if kind == "question" else FlyingKeyboard(10, 42, 1500, 0)
        assert game._sweep_zhukov_projectile(hazard, g.TICK, {})[0] == "consumed"
    elif kind == "torpedo":
        game.torpedoes = [g.Torpedo(10, 42, 0, p.id)]
        game.settings = game.settings.updated({"mentor_torpedo_speed": 200})
        game._move_torpedoes(.2, {})
        assert not game.torpedoes
    else:
        game.turnstiles = [g.Turnstile(10, 41, 1500, dx=1, dy=0)]
        game._move_turnstiles(g.TICK, {})
        assert not game.turnstiles
    assert p.hp == p.max_hp and p.skills.chitin


def test_queen_brood_growth_cap_and_damage_removes_hp_and_one_companion():
    game, p = fighting("queen")
    assert p.skills.brood == 1
    game.tick(2.99)
    assert p.skills.brood == 1
    game.tick(.01)
    assert p.skills.brood == 2
    game.tick(18)
    assert p.skills.brood == 3
    game._damage(p, .5, "money")
    assert p.hp == 19.5 and p.skills.brood == 2
    game.tick(2.99)
    assert p.skills.brood == 2
    game.tick(.01)
    assert p.skills.brood == 3
    for _ in range(8):
        game._damage(p, .5, "hit")
    assert p.skills.brood == 0 and p.hp == 15.5
    assert not game.use_skill(p.id, "e")


def test_queen_parallel_owned_normal_shots_formation_and_pickup_weapons():
    game, p = fighting("queen")
    p.skills.brood = 3
    game.use_skill(p.id, "q", 100, 42)
    assert game.attack(p.id, 100, 42)
    assert len(game.balls) == 4
    assert all(b.owner_id == p.id for b in game.balls)
    assert [b.damage for b in game.balls] == [1] * 4
    assert len({(b.vx, b.vy) for b in game.balls}) == 1
    game.balls.clear()
    p.next_attack_at = 0
    p.effects["fire"] = Effect(game.elapsed + 10)
    assert game.attack(p.id, 100, 42) and len(game.balls) == 4
    assert all(b.kind == "fire" for b in game.balls)
    game.balls.clear()
    p.effects.clear()
    p.next_attack_at = 0
    game.use_skill(p.id, "e")
    assert game.attack(p.id, 100, 42) and len(game.balls) == 1


def test_queen_defense_counts_whole_projectiles_and_ends_on_charges_or_thirty_seconds():
    game, p = fighting("queen")
    p.skills.brood = 2
    assert game.use_skill(p.id, "e") and p.skills.charges == 6
    game.arrows = [g.Arrow(p.x + 10, p.y + 2, 0) for _ in range(6)]
    game._move_arrows(.01)
    assert not game.arrows and p.skills.charges == 0 and not game._queen_defending(p)
    assert p.hp == p.max_hp
    p.skills.e_ready = 0
    game.use_skill(p.id, "e")
    p.skills.brood = 3
    assert p.skills.charges == 6  # New brood does not refill this cast.
    game.tick(30)
    assert not game._queen_defending(p)


def test_class_effects_clear_on_death_and_new_wave_but_class_stays():
    game, p = fighting("queen")
    game.use_skill(p.id, "q")
    game.use_skill(p.id, "e")
    game._eliminate(p, "out")
    assert not p.skills.charges and not p.skills.q_until and not p.skills.e_until
    game._begin_wave()
    assert p.class_id == "queen" and p.skills.brood == 1 and p.skills.e_ready == 0
    assert p.alive


def test_removed_items_have_no_settings_or_drop_catalog_entries():
    assert "shield" not in UPGRADES and "swarm" not in UPGRADES
    game, _ = fighting()
    snapshot = game.snapshot()
    assert {c["id"] for c in snapshot["classes"]} == set(CLASSES)
    assert not any(key.startswith(("shield_", "swarm_")) for key in snapshot["settings"])


@pytest.mark.parametrize("class_id,key,prefix", [
    ("ace", "q", "ace_boost"), ("ace", "e", "ace_overload"),
    ("armored", "q", "armored_barrier"), ("armored", "e", "armored_rally"),
    ("queen", "q", "queen_focus"), ("queen", "e", "queen_swarm"),
])
def test_configured_skill_duration_cooldown_and_catalog(class_id, key, prefix):
    game, p = fighting(class_id, **{prefix + "_duration": .5, prefix + "_cooldown": 2})
    assert game.use_skill(p.id, key)
    assert getattr(p.skills, key + "_until") == .5
    assert getattr(p.skills, key + "_ready") == 2
    game.tick(.5)
    assert game._class_snapshot(p)[key + "_remaining"] == 0
    assert not game.use_skill(p.id, key)
    game.tick(1.5)
    assert game.use_skill(p.id, key)
    hero = next(c for c in game.snapshot()["classes"] if c["id"] == class_id)
    skill = next(s for s in hero["skills"] if s["key"] == key)
    assert skill["duration"] == .5 and skill["cooldown"] == 2
    assert "0.5" in skill["description"] and "2 с" in skill["description"]


def test_configured_ace_passive_can_exceed_overload_and_boost_uses_room_values():
    game, p = fighting(ace_run_duration=1, ace_run_attack_bonus=300,
        ace_overload_attack_multiplier=2, ace_boost_speed_multiplier=2.5,
        ace_boost_dash_cost_multiplier=.2)
    game.use_skill(p.id, "q")
    assert game._class_speed(p) == 38 * 2.5
    assert game._class_dash_cost(p) == 10
    game.dash(p.id)
    game.tick(.5)
    assert p.skills.haste_until == 1.5
    game.use_skill(p.id, "e")
    assert game._class_attack_cooldown(p) == .5 / 4
    assert game._class_snapshot(p)["passive"] == "+300% · 1с"
    game.tick(1)
    assert game._class_attack_cooldown(p) == .5 / 2


def test_configured_overload_hit_extension_and_cap():
    game, p = fighting(ace_overload_duration=1, ace_overload_hit_extension=.75,
                       ace_overload_max_duration=2)
    game.use_skill(p.id, "e")
    for expected in (1.75, 2, 2):
        game.balls = [g.Ball(game.man_x + 2, game.man_y + 2, 1, 0, p.color, p.id, overload=True)]
        game._move_balls(0)
        assert p.skills.e_until == expected


def test_configured_chitin_timer_and_rally_screen_distance():
    game, p = fighting("armored", armored_chitin_regen=.75, armored_rally_radius=6)
    inside, outside = game.add_player("Inside"), game.add_player("Outside")
    inside.alive = outside.alive = True
    inside.x = outside.x = p.x
    inside.y, outside.y = p.y + 3, p.y + 4
    game.use_skill(p.id, "e")
    assert inside.skills.guard_until == 8 and outside.skills.guard_until == 0
    game._damage(p, 1, "guard")
    game._damage(p, 1, "chitin")
    game.tick(.5)
    assert not p.skills.chitin
    game._damage(p, 1, "damage restarts timer")
    game.tick(.749)
    assert not p.skills.chitin
    game.tick(.001)
    assert p.skills.chitin


def test_configured_barrier_radius_and_angle_are_used_by_turnstile_culling():
    game, p = fighting("armored", armored_barrier_radius=30, armored_barrier_angle=360)
    game.use_skill(p.id, "q")
    cells = game._barrier_cells(p)
    assert (73, 42) in cells and (13, 42) in cells
    assert game._class_snapshot(p)["barrier"] == sorted(cells)
    # This gate never approaches the old radius-10 bounds or the owner's body.
    game.turnstiles = [g.Turnstile(67, 41, 0)]
    game._move_turnstiles(0, {})
    assert not game.turnstiles and p.hp == p.max_hp


def test_configured_brood_initial_growth_loss_damage_and_wave_reset():
    game, p = fighting("queen", queen_brood_initial=2, queen_brood_max=4,
        queen_brood_growth_interval=.5, queen_brood_loss=2, queen_brood_damage=1.25,
        queen_focus_damage_multiplier=3)
    assert p.skills.brood == 2
    game.tick(.499)
    assert p.skills.brood == 2
    game.tick(.001)
    assert p.skills.brood == 3
    game.tick(3)
    assert p.skills.brood == 4 and game._class_snapshot(p)["passive"] == "4 / 4"
    game._damage(p, 1, "hit")
    assert p.skills.brood == 2
    game.tick(.499)
    assert p.skills.brood == 2
    game.tick(.001)
    assert p.skills.brood == 3
    game.attack(p.id, 100, 42)
    assert [b.damage for b in game.balls] == [1, 1.25, 1.25, 1.25]
    game.balls.clear()
    p.next_attack_at = 0
    game.use_skill(p.id, "q")
    game.attack(p.id, 100, 42)
    assert [b.damage for b in game.balls] == [1, 3.75, 3.75, 3.75]
    game._begin_wave()
    assert p.skills.brood == 2 and p.skills.brood_at == .5


def test_zero_initial_brood_grows_and_custom_defense_radius_and_charges():
    game, p = fighting("queen", queen_brood_initial=0, queen_brood_growth_interval=.5,
                       queen_swarm_radius=16, queen_swarm_charges_per_companion=4)
    assert p.skills.brood == 0 and not game.use_skill(p.id, "e")
    game.tick(1)
    assert p.skills.brood == 2
    assert game.use_skill(p.id, "e") and p.skills.charges == 8
    assert not game._class_intercepts([(60, 42)])
    assert game._class_intercepts([(58, 42)]) and p.skills.charges == 7


def test_revive_uses_configured_initial_brood_and_passive_timers():
    game, p = fighting("queen", queen_brood_initial=2, queen_brood_growth_interval=.7,
                       armored_chitin_regen=2)
    ally = game.add_player("Medic")
    ally.alive = True
    game.use_skill(p.id, "e")
    ready = p.skills.e_ready
    game._eliminate(p, "out")
    game.elapsed = 5
    assert UPGRADES["revive"].collect(game, ally)
    assert p.skills.brood == 2 and p.skills.brood_at == 5.7
    assert not p.skills.chitin and p.skills.chitin_at == 7
    assert not p.skills.e_until and not p.skills.charges and p.skills.e_ready == ready


def test_companion_hits_credit_owner_and_transition_discards_remaining_shots():
    game, p = fighting("queen")
    p.x, p.y = 10, game.man_y + 6
    p.skills.brood = 3
    game.use_skill(p.id, "q", 150, p.center[1])
    game.attack(p.id, 150, p.center[1])
    before = game.boss_hp
    game._move_balls(2)
    assert before - game.boss_hp == p.damage_dealt == 4
    p.next_attack_at = 0
    game.boss_hp = 5001
    game.attack(p.id, 150, p.center[1])
    game._move_balls(2)
    assert game.phase == g.CUTSCENE and game.boss_hp == 5000 and not game.balls


def test_websocket_classes_are_personal_and_skills_cannot_impersonate_other_players():
    from fastapi.testclient import TestClient
    from app import app, ROOMS

    def receive(ws, predicate):
        for _ in range(120):
            message = ws.receive_json()
            if predicate(message):
                return message
        pytest.fail("Expected room state was not received")

    with TestClient(app) as client:
        code = client.post("/api/rooms").json()["code"]
        other = client.post("/api/rooms").json()["code"]
        with client.websocket_connect(f"/ws/{code}") as host, client.websocket_connect(f"/ws/{code}") as guest:
            host.send_json({"t": "join", "name": "Host"})
            host_id = receive(host, lambda m: m["t"] == "welcome")["id"]
            guest.send_json({"t": "join", "name": "Guest"})
            guest_id = receive(guest, lambda m: m["t"] == "welcome")["id"]
            host.send_json({"t": "class", "class_id": "queen", "id": guest_id})
            assert receive(host, lambda m: m["t"] == "class_result")["ok"]
            guest.send_json({"t": "class", "class_id": "armored"})
            assert receive(guest, lambda m: m["t"] == "class_result")["ok"]
            game = ROOMS[code].game
            assert game.players[host_id].class_id == "queen"
            assert game.players[guest_id].class_id == "armored"
            host.send_json({"t": "start"})
            receive(host, lambda m: m["t"] == "state" and m["phase"] == "countdown")
            guest.send_json({"t": "class", "class_id": "ace"})
            assert receive(guest, lambda m: m["t"] == "class_result")["reason"] == "in_progress"
            game.tick(g.COUNTDOWN_SECONDS)
            guest.send_json({"t": "skill", "key": "q", "id": host_id})
            snapshot = receive(guest, lambda m: m["t"] == "state" and any(p["id"] == guest_id and p["skills"]["q_remaining"] > 0 for p in m["players"]))
            assert next(p for p in snapshot["players"] if p["id"] == host_id)["skills"]["q_remaining"] == 0
            assert not ROOMS[other].game.players
