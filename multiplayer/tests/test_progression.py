"""Upgrade choices, personal stats and their lifetime across a full attempt."""
import math
import random
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[1]))
import game as g
from pickups import Effect, UPGRADES
from progression import CARDS
import progression
from reward_helpers import choose_rewards


def fighting(class_id="ace", players=2):
    game = g.Game(random.Random(44))
    game.settings = g.RoomSettings(boss_type="waves", player_hp=10, mentor_money_rate=0,
                                 heart_spawn_interval=300, upgrade_spawn_min=300, upgrade_spawn_max=300)
    group = [game.add_player(f"P{i}") for i in range(players)]
    assert game.select_class(group[0].id, class_id) is None
    game.rotation.remaining = ["mentor"]
    game.start(group[0].id)
    game.tick(g.COUNTDOWN_SECONDS)
    return game, group


def offer(game, player, key):
    """Force a particular random offer, then select it via the normal command."""
    rarity = "rare" if CARDS[key].class_id else "common"
    if game.phase != g.UPGRADING:
        game.phase = g.PLAYING
        game._finish_encounter()
    player.reward_offers[rarity] = [key]
    player.reward_choices.pop(rarity, None)
    assert game.choose_reward(player.id, game.waves_cleared, rarity, key) is None


def test_schedule_distinct_offers_and_team_pause_including_third_wave():
    game, group = fighting()
    for wave in range(1, 7):
        assert game.wave == wave
        game._finish_encounter()
        assert game.phase == g.UPGRADING and game.waves_cleared == wave
        expected = {"common", "rare"} if wave % 2 == 0 else {"common"}
        for p in group:
            assert set(p.reward_offers) == expected
            for rarity, ids in p.reward_offers.items():
                assert len(ids) == len(set(ids)) == 3
                assert all(CARDS[key].class_id == (p.class_id if rarity == "rare" else None) for key in ids)
        before = (game.elapsed, group[0].survival_time, group[0].stamina, game.boss_hp)
        assert not game.attack(group[0].id, 10, 10)
        assert not game.use_skill(group[0].id, "q") and not game.dash(group[0].id)
        assert not game._damage(group[0], 100, "pause")
        game.set_input(group[0].id, 1, 1)
        game.tick(120)
        game._resolve_round()
        game._finish_encounter()  # No duplicate rewards or wave counters.
        assert before == (game.elapsed, group[0].survival_time, group[0].stamina, game.boss_hp)
        assert game.waves_cleared == wave and group[0].dx == group[0].dy == 0
        choose_rewards(game)
        assert game.phase == g.COUNTDOWN and game.wave == wave + 1
        game.tick(g.COUNTDOWN_SECONDS)


def test_invalid_duplicate_stale_and_other_player_choices_are_atomic():
    game, (host, guest) = fighting()
    game._finish_encounter()
    card = host.reward_offers["common"][0]
    for wave, rarity, key in [(True, "common", card), (0, "common", card), (1, [], card),
                              (1, "epic", card), (1, "common", {}), (1, "rare", "long_run")]:
        assert game.choose_reward(host.id, wave, rarity, key)
    assert not host.bonuses
    assert game.choose_reward(host.id, 1, "common", card) is None
    assert game.phase == g.UPGRADING and not guest.bonuses
    assert game.choose_reward(host.id, 1, "common", card) == "invalid"
    choose_rewards(game)
    assert game.choose_reward(host.id, 1, "common", card) == "unavailable"
    game.tick(g.COUNTDOWN_SECONDS)
    game._finish_encounter()
    assert game.choose_reward(host.id, 1, "common", card) == "stale"
    assert host.bonuses[card] == 1
    assert game.update_settings(host.id, {"player_hp": 99}) == "in_progress"
    assert game.select_class(host.id, "queen") == "in_progress"


@pytest.mark.parametrize("card,stat,expected", [
    ("heavy_caliber", "normal_damage", 1.1**2), ("quick_feet", "attack_rate", 2 * 1.08**2),
    ("light_wings", "player_speed", g.RoomSettings().player_speed * 1.06**2),
    ("tough_fly", "player_hp", 12), ("second_wind", "stamina_regen", 10 * 1.12**2),
    ("efficient_dash", "dash_cost", 50 * .92**2), ("ballistics", "ball_speed", 70 * 1.15**2),
    ("energy_reserve", "stamina_max", 100 * 1.1**2),
    ("long_run", "ace_run_duration", 4), ("extra_tank", "ace_boost_duration", 7),
    ("overclocked_reactor", "ace_overload_cooldown", 35 * .8**2),
    ("fast_chitin", "armored_chitin_regen", 10 * .8**2),
    ("rally", "armored_rally_radius", 25 * 1.4**2),
    ("big_family", "queen_brood_max", 5), ("fast_brood", "queen_brood_growth_interval", 3 * .9**2),
    ("dense_swarm", "queen_swarm_charges_per_companion", 5),
])
def test_every_stack_uses_personal_room_balance(card, stat, expected):
    game, (host, guest) = fighting(CARDS[card].class_id or "ace")
    base = getattr(game._player_settings(guest), stat)
    offer(game, host, card)
    offer(game, host, card)
    assert getattr(game._player_settings(host), stat) == pytest.approx(expected)
    assert getattr(game._player_settings(guest), stat) == base
    assert host.bonuses[card] == 2


def test_common_stats_drive_real_shots_movement_dash_and_regen_and_companions():
    game, (p,) = fighting("queen", players=1)
    p.bonuses = {key: 2 for key, card in CARDS.items() if card.class_id is None}
    game.rotation.remaining = ["mentor"]
    game._begin_wave()
    game.tick(g.COUNTDOWN_SECONDS)
    p.x, p.y = 20, 40
    game.mentor_beam_timer = game.mentor_torpedo_timer = 100
    p.stamina = 0
    game.set_input(p.id, 1, 0)
    game.tick(.1)
    assert p.x == pytest.approx(20 + game.settings.player_speed * 1.06**2 * .1)
    assert p.stamina == pytest.approx(10 * 1.12**2 * .1)
    assert p.hp == p.max_hp == 12 and p.max_stamina == pytest.approx(121)
    assert game.attack(p.id, 180, 40)
    assert len(game.balls) == 2
    assert game.balls[0].damage == pytest.approx(1.21)
    assert game.balls[1].damage == pytest.approx(1.21 * game.settings.queen_brood_damage)
    assert math.hypot(game.balls[0].vx, game.balls[0].vy * 2) == pytest.approx(70 * 1.15**2)
    assert p.next_attack_at - game.elapsed == pytest.approx(.5 / 1.08**2)
    p.stamina = 100
    assert game.dash(p.id)
    assert p.stamina == pytest.approx(100 - 50 * .92**2)
    p.effects["fire"] = Effect(game.elapsed + 10)
    p.next_attack_at = 0
    assert game.attack(p.id, 180, 40)
    assert game.balls[-2].damage == game.scaled_setting("fire_damage")


def test_rare_upgrades_drive_class_timers_growth_and_charges():
    game, (p,) = fighting(players=1)
    p.bonuses = {"long_run": 2, "extra_tank": 2, "overclocked_reactor": 2}
    game._finish_class_dash(p)
    assert p.skills.haste_until - game.elapsed == 4
    assert game.use_skill(p.id, "q") and p.skills.q_until - game.elapsed == 7
    assert game.use_skill(p.id, "e") and p.skills.e_ready - game.elapsed == pytest.approx(22.4)
    game, (p, ally) = fighting("armored")
    p.bonuses = {"fast_chitin": 2, "rally": 2}
    ally.x, ally.y = p.x + 40, p.y
    assert game.use_skill(p.id, "e")
    assert ally.skills.guard_until - game.elapsed == 12
    p.skills.guard_until = 0
    assert game._damage(p, 1, "blocked")
    assert p.skills.chitin_at - game.elapsed == pytest.approx(6.4)
    game, (p,) = fighting("queen", players=1)
    p.bonuses = {"big_family": 2, "fast_brood": 2, "dense_swarm": 2}
    p.skills = game._new_class_state(game.elapsed, player=p)
    game.elapsed += 4 * 3 * .9**2
    game._tick_classes()
    assert p.skills.brood == 5
    assert game.use_skill(p.id, "e") and p.skills.charges == 25


def test_wide_barrier_first_circle_then_duration_and_collision_behind_player():
    game, (p, guest) = fighting("armored")
    offer(game, p, "wide_barrier")
    assert game._player_settings(p).armored_barrier_angle == 360
    assert game._player_settings(p).armored_barrier_duration == 5
    offer(game, p, "wide_barrier")
    offer(game, p, "wide_barrier")
    assert game._player_settings(p).armored_barrier_duration == 9
    choose_rewards(game)
    game.tick(g.COUNTDOWN_SECONDS)
    p.x, p.y = 70, 30
    assert game.use_skill(p.id, "q", 150, 32)
    assert p.skills.q_until - game.elapsed == 9
    cells = game._barrier_cells(p)
    back = min(cells, key=lambda c: c[0])
    assert back[0] < p.x
    assert game._class_intercepts([back])
    assert game.snapshot()["players"][0]["skills"]["barrier"] == sorted(cells)


def test_preview_excludes_temporary_buffs_and_preserves_selected_before_after():
    game, (host, guest) = fighting()
    host.bonuses["quick_feet"] = 2
    host.skills.e_until = game.elapsed + 10
    game._finish_encounter()
    host.reward_offers["common"] = ["quick_feet", "heavy_caliber", "tough_fly"]
    before = game._rewards_snapshot(host)["groups"][0]["cards"][0]
    assert before["stacks"] == 2
    assert before["stats"][0]["current"] == pytest.approx(2 * 1.08**2)
    assert before["stats"][0]["after"] == pytest.approx(2 * 1.08**3)
    assert game.choose_reward(host.id, 1, "common", "quick_feet") is None
    assert game._rewards_snapshot(host)["groups"][0]["cards"][0] == before


def test_bonuses_survive_death_item_revive_reconnect_wave_but_reset_on_restart():
    game, (host, guest) = fighting("queen")
    host.bonuses = {"tough_fly": 2, "energy_reserve": 2, "fast_brood": 2}
    game.rotation.remaining = ["mentor"]
    game._begin_wave()
    game.tick(g.COUNTDOWN_SECONDS)
    game._eliminate(host, "down")
    assert UPGRADES["revive"].collect(game, guest)
    assert host.max_hp == 12 and host.stamina == pytest.approx(121)
    assert host.skills.brood_at - game.elapsed == pytest.approx(3 * .9**2)
    game.disconnect(host.id)
    assert game.reconnect(host.token) is host
    game._finish_encounter()
    assert host.bonuses["tough_fly"] == 2
    choose_rewards(game)
    assert host.alive and host.hp == 12 and host.stamina == pytest.approx(121)
    game._end_defeat()
    assert game.start(game.host_id)
    assert host.bonuses == {} and host.max_hp == 10 and host.max_stamina == 100


def test_disconnect_does_not_block_team_and_late_join_waits_without_reward():
    game, (host, guest) = fighting()
    game._finish_encounter()
    old_offers = dict(guest.reward_offers)
    game.disconnect(guest.id)
    assert game.reconnect(guest.token) is guest and guest.reward_offers == old_offers
    game.disconnect(guest.id)
    late = game.add_player("Late")
    assert game._rewards_snapshot(late)["groups"] == []
    choose_rewards(game)
    assert game.phase == g.COUNTDOWN and late.alive and not guest.alive
    game, group = fighting()
    game._finish_encounter()
    for p in group:
        game.disconnect(p.id)
    assert game.phase == g.ROUND_OVER


def test_training_has_no_cards_and_room_balance_stays_unchanged():
    game, (p,) = fighting(players=1)
    game.settings = game.settings.updated({"boss_type": "mentor", "attack_cooldown": .25})
    p.bonuses["quick_feet"] = 1
    assert game._class_attack_cooldown(p) == pytest.approx(.25 / 1.08)
    assert game.settings.attack_cooldown == .25
    game.phase = g.PLAYING
    game._finish_encounter()
    assert game.phase == g.MATCH_OVER and game._rewards_snapshot(p) is None


def test_combat_reuses_class_descriptions_and_refreshes_only_changed_player(monkeypatch):
    game, (host, guest) = fighting()
    builds = []
    original = progression.class_catalog

    def catalog(settings):
        builds.append(settings)
        return original(settings)

    monkeypatch.setattr(progression, "class_catalog", catalog)
    before = game.snapshot()
    for _ in range(30):
        game.attack(host.id, game.man_x + 5, game.man_y + 5)
        game.tick(g.TICK)
        assert game.snapshot()["players"][0]["class_info"] == before["players"][0]["class_info"]
    assert len(builds) == 2, "unchanged descriptions must not be rebuilt at 30 Hz"

    host.bonuses["long_run"] = 1
    host.bonuses["heavy_caliber"] = 2
    after = game.snapshot()
    assert len(builds) == 3
    assert after["players"][0]["class_info"] != before["players"][0]["class_info"]
    assert after["players"][1]["class_info"] == before["players"][1]["class_info"]
    assert game._player_settings(host).normal_damage == pytest.approx(1.21)
    assert game._player_settings(guest).normal_damage == 1


def test_personal_cache_tracks_room_settings_class_changes_and_new_attempt():
    game, (host,) = fighting(players=1)
    host.bonuses.update(heavy_caliber=2, quick_feet=1, long_run=2)
    old = game.snapshot()["players"][0]
    game._end_defeat()
    assert game.update_settings(host.id, {"attack_cooldown": .25, "ace_run_duration": 7}) is None
    updated = game.snapshot()["players"][0]
    assert updated["attack_cooldown"] == pytest.approx(.25 / 1.08)
    assert updated["class_info"] != old["class_info"]
    assert game._player_settings(host).ace_run_duration == 9
    assert game.select_class(host.id, "queen") is None
    assert game.snapshot()["players"][0]["class_info"]["id"] == "queen"
    assert game.start(host.id)
    assert game._player_settings(host).normal_damage == 1
    assert game._player_settings(host).ace_run_duration == 7
    assert game.snapshot()["players"][0]["attack_cooldown"] == .25

    other, (outsider,) = fighting(players=1)
    assert other._player_settings(outsider).attack_rate == 2
    assert other._player_settings(outsider).ace_run_duration == g.RoomSettings().ace_run_duration
