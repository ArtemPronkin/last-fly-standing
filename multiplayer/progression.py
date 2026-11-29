"""Persistent, server-owned upgrades chosen between endless waves."""
from __future__ import annotations

from dataclasses import dataclass
from functools import cached_property

from fly_classes import class_catalog

UPGRADING = "upgrading"
BALL_SPEED = 70.0


@dataclass(frozen=True)
class Card:
    name: str
    description: str
    stats: tuple[tuple[str, str, str], ...]
    class_id: str | None = None


CARDS = {
    "heavy_caliber": Card("Тяжёлый калибр", "+10% к урону обычных снарядов.", (("normal_damage", "Урон обычного снаряда", "ХП"),)),
    "quick_feet": Card("Быстрые лапки", "+8% к частоте стрельбы.", (("attack_rate", "Скорость атаки", "выстрела / сек"),)),
    "light_wings": Card("Лёгкие крылья", "+6% к скорости передвижения.", (("player_speed", "Скорость передвижения", "ед. / сек"),)),
    "tough_fly": Card("Живучая зараза", "+1 к максимальному здоровью.", (("player_hp", "Максимальное здоровье", "ХП"),)),
    "second_wind": Card("Второе дыхание", "+12% к восстановлению стамины.", (("stamina_regen", "Восстановление стамины", "ед. / сек"),)),
    "efficient_dash": Card("Экономный манёвр", "−8% к стоимости дэша.", (("dash_cost", "Стоимость дэша", "стамины"),)),
    "ballistics": Card("Баллистика", "+15% к скорости полёта снарядов.", (("ball_speed", "Скорость снарядов", "ед. / сек"),)),
    "energy_reserve": Card("Запас энергии", "+10% к максимальной стамине.", (("stamina_max", "Максимальная стамина", "ед."),)),
    "long_run": Card("Длинный заход", "Боевой заход после дэша действует на 1 с дольше.", (("ace_run_duration", "Длительность Боевого захода", "с"),), "ace"),
    "extra_tank": Card("Дополнительный бак", "Форсаж действует на 1,5 с дольше.", (("ace_boost_duration", "Длительность Форсажа", "с"),), "ace"),
    "overclocked_reactor": Card("Разогнанный реактор", "−20% к перезарядке Перегрузки.", (("ace_overload_cooldown", "Перезарядка Перегрузки", "с"),), "ace"),
    "fast_chitin": Card("Быстрый хитин", "−20% ко времени восстановления панциря.", (("armored_chitin_regen", "Восстановление панциря", "с"),), "armored"),
    "wide_barrier": Card("Широкий заслон", "Заслон становится кругом 360°. Повторы: +2 с длительности.", (("armored_barrier_angle", "Угол Заслона", "°"), ("armored_barrier_duration", "Длительность Заслона", "с")), "armored"),
    "rally": Card("Общий сбор", "+40% к радиусу Держимся! и +2 с длительности.", (("armored_rally_radius", "Радиус Держимся!", "ед."), ("armored_rally_duration", "Длительность Держимся!", "с")), "armored"),
    "big_family": Card("Большая семья", "+1 к максимальному числу спутников.", (("queen_brood_max", "Максимум спутников", "шт."),), "queen"),
    "fast_brood": Card("Ускоренное выведение", "−10% ко времени появления нового спутника.", (("queen_brood_growth_interval", "Появление спутника", "с"),), "queen"),
    "dense_swarm": Card("Плотный рой", "+1 заряд Защитного роя за каждого спутника.", (("queen_swarm_charges_per_companion", "Зарядов за спутника", "шт."),), "queen"),
}

# Percent changes compound per selection; flat changes add per selection.
MULTIPLIERS = {
    "normal_damage": ("heavy_caliber", 1.10), "attack_rate": ("quick_feet", 1.08),
    "player_speed": ("light_wings", 1.06), "stamina_regen": ("second_wind", 1.12),
    "dash_cost": ("efficient_dash", .92), "ball_speed": ("ballistics", 1.15),
    "stamina_max": ("energy_reserve", 1.10), "ace_overload_cooldown": ("overclocked_reactor", .8),
    "armored_chitin_regen": ("fast_chitin", .8), "armored_rally_radius": ("rally", 1.4),
    "queen_brood_growth_interval": ("fast_brood", .9),
}
ADDITIONS = {
    "player_hp": ("tough_fly", 1), "ace_run_duration": ("long_run", 1),
    "ace_boost_duration": ("extra_tank", 1.5), "armored_rally_duration": ("rally", 2),
    "queen_brood_max": ("big_family", 1), "queen_swarm_charges_per_companion": ("dense_swarm", 1),
}


class PlayerSettings:
    """A personal view over room settings; never mutates the shared balance."""
    def __init__(self, base, ranks):
        self.base, self.ranks = base, dict(ranks)

    @cached_property
    def classes(self):
        return {hero["id"]: hero for hero in class_catalog(self)}

    def __getattr__(self, key):
        if key.startswith("_"):
            raise AttributeError(key)
        if key == "normal_damage":
            value = 1
        elif key == "attack_rate":
            value = 1 / self.base.attack_cooldown
        elif key == "ball_speed":
            value = BALL_SPEED
        else:
            value = getattr(self.base, key)
        if key in MULTIPLIERS:
            card, factor = MULTIPLIERS[key]
            value *= factor ** self.ranks.get(card, 0)
        if key in ADDITIONS:
            card, amount = ADDITIONS[key]
            value += amount * self.ranks.get(card, 0)
        if key == "armored_barrier_angle" and self.ranks.get("wide_barrier", 0):
            value = 360
        if key == "armored_barrier_duration":
            value += 2 * max(0, self.ranks.get("wide_barrier", 0) - 1)
        setattr(self, key, value)
        return value


class ProgressionRules:
    def _player_settings(self, player):
        cached = player._settings_cache
        # RoomSettings is immutable. Bonuses also change through reset/fixtures,
        # so compare their contents rather than relying on choose_reward alone.
        if cached is None or cached.base is not self.settings or cached.ranks != player.bonuses:
            cached = player._settings_cache = PlayerSettings(self.settings, player.bonuses)
        return cached

    def _card_snapshot(self, player, card_id):
        card = CARDS[card_id]
        ranks = dict(player.bonuses)
        # Preserve the offer's before/after preview once a group is selected.
        for selected in player.reward_choices.values():
            ranks[selected] -= 1
        current = PlayerSettings(self.settings, ranks)
        stacks = ranks.get(card_id, 0)
        after = PlayerSettings(self.settings, {**ranks, card_id: stacks + 1})
        description = card.description
        if card_id == "wide_barrier":
            description = "+2 с длительности Заслона." if stacks else "Заслон становится полным кругом 360°."
        return {"id": card_id, "name": card.name, "description": description,
                "stacks": stacks,
                "stats": [{"label": label, "unit": unit, "current": getattr(current, key),
                           "after": getattr(after, key)} for key, label, unit in card.stats]}

    def _begin_rewards(self):
        self.phase = UPGRADING
        self.timer = 0
        self.scene = self.message = ""
        self._stop_pickups()
        for p in self.players.values():
            p.dx = p.dy = 0
            p.fire_until = 0
            p.dash_remaining = p.dash_vx = p.dash_vy = 0
            p.reward_offers.clear()
            p.reward_choices.clear()
            if not p.connected:
                continue
            p.reward_offers["common"] = self.rng.sample([key for key, c in CARDS.items() if c.class_id is None], 3)
            if self.waves_cleared % 2 == 0:
                p.reward_offers["rare"] = self.rng.sample([key for key, c in CARDS.items() if c.class_id == p.class_id], 3)

    def choose_reward(self, pid, wave, rarity, card_id):
        p = self.players.get(pid)
        if self.phase != UPGRADING or p is None or not p.connected:
            return "unavailable"
        if type(wave) is not int or wave != self.waves_cleared:
            return "stale"
        if (not isinstance(rarity, str) or not isinstance(card_id, str) or
                rarity in p.reward_choices or card_id not in p.reward_offers.get(rarity, ())):
            return "invalid"
        p.bonuses[card_id] = p.bonuses.get(card_id, 0) + 1
        p.reward_choices[rarity] = card_id
        s = self._player_settings(p)
        p.max_hp, p.max_stamina = s.player_hp, s.stamina_max
        self._resume_after_rewards()
        return None

    def _resume_after_rewards(self):
        if self.phase != UPGRADING:
            return
        connected = self.connected()
        if not connected:
            self._end_defeat()
        elif all(len(p.reward_choices) == len(p.reward_offers) for p in connected):
            self._begin_wave()

    def _rewards_snapshot(self, p):
        if self.phase != UPGRADING:
            return None
        return {"wave": self.waves_cleared,
                "groups": [{"rarity": rarity, "selected": p.reward_choices.get(rarity),
                            "cards": [self._card_snapshot(p, key) for key in ids]}
                           for rarity, ids in p.reward_offers.items()],
                "waiting": [q.name for q in self.connected() if len(q.reward_choices) < len(q.reward_offers)]}
