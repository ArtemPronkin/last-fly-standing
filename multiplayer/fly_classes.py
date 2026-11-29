"""Fly archetypes, server-owned skills and shared ASCII protection geometry."""
from __future__ import annotations

import math
from dataclasses import dataclass

CLASS_LIMITS = {
    "ace_run_duration": (0.1, 30),
    "ace_run_attack_bonus": (0, 500),
    "ace_boost_duration": (0.1, 120),
    "ace_boost_cooldown": (0.1, 300),
    "ace_boost_speed_multiplier": (1, 5),
    "ace_boost_dash_cost_multiplier": (0, 1),
    "ace_overload_duration": (0.1, 120),
    "ace_overload_cooldown": (0.1, 300),
    "ace_overload_attack_multiplier": (1, 10),
    "ace_overload_hit_extension": (0, 10),
    "ace_overload_max_duration": (0.1, 300),
    "armored_chitin_regen": (0.1, 300),
    "armored_barrier_duration": (0.1, 120),
    "armored_barrier_cooldown": (0.1, 300),
    "armored_barrier_radius": (1, 40),
    "armored_barrier_angle": (5, 360),
    "armored_rally_duration": (0.1, 120),
    "armored_rally_cooldown": (0.1, 300),
    "armored_rally_radius": (1, 100),
    "queen_brood_max": (1, 10),
    "queen_brood_initial": (0, 10),
    "queen_brood_growth_interval": (0.1, 60),
    "queen_brood_loss": (0, 10),
    "queen_brood_damage": (0, 100),
    "queen_focus_duration": (0.1, 120),
    "queen_focus_cooldown": (0.1, 300),
    "queen_focus_damage_multiplier": (1, 10),
    "queen_swarm_duration": (0.1, 120),
    "queen_swarm_cooldown": (0.1, 300),
    "queen_swarm_radius": (1, 40),
    "queen_swarm_charges_per_companion": (1, 20),
}
CLASS_INTEGER_FIELDS = {"queen_brood_max", "queen_brood_initial", "queen_brood_loss", "queen_swarm_charges_per_companion"}

SKILL_SETTINGS = {
    "ace": {"q": "ace_boost", "e": "ace_overload"},
    "armored": {"q": "armored_barrier", "e": "armored_rally"},
    "queen": {"q": "queen_focus", "e": "queen_swarm"},
}


CLASSES = {
    "ace": {
        "name": "Муха-ас", "symbol": ">>", "role": "Скорость и риск",
        "skills": [("Боевой заход", "~>"), ("Форсаж", ">>"), ("Перегрузка", "!!")],
    },
    "armored": {
        "name": "Панцирная муха", "symbol": "[]", "role": "Защита команды",
        "skills": [("Хитин", "[]"), ("Заслон", ")"), ("Держимся!", "{}")],
    },
    "queen": {
        "name": "Муха-матка", "symbol": "W", "role": "Рой и огневая мощь",
        "skills": [("Выводок", "w"), ("На цель!", ">w"), ("Защитный рой", "(w)")],
    },
}


def class_catalog(s):
    """Descriptions and cast timings always use this room's balance."""
    descriptions = {
        "ace": [
            f"После окончания дэша: частота стрельбы снарядами +{s.ace_run_attack_bonus:g}% на {s.ace_run_duration:g} с. Повторный дэш обновляет время. С Перегрузкой действует больший бонус без перемножения.",
            f"{s.ace_boost_duration:g} с: скорость полёта ×{s.ace_boost_speed_multiplier:g}, стоимость дэша ×{s.ace_boost_dash_cost_multiplier:g}. Перезарядка {s.ace_boost_cooldown:g} с.",
            f"{s.ace_overload_duration:g} с: стрельба снарядами ×{s.ace_overload_attack_multiplier:g}. Попадания продлевают эффект на {s.ace_overload_hit_extension:g} с, максимум до {s.ace_overload_max_duration:g} с от применения. Перезарядка {s.ace_overload_cooldown:g} с.",
        ],
        "armored": [
            f"Полностью поглощает одно попадание. Восстанавливается через {s.armored_chitin_regen:g} с без получения урона или поглощения попадания.",
            f"{s.armored_barrier_duration:g} с: дуга {s.armored_barrier_angle:g}° радиусом {s.armored_barrier_radius:g} к курсору перехватывает снаряды, турникеты и контактные атаки. Лучи проходят насквозь. Перезарядка {s.armored_barrier_cooldown:g} с.",
            f"На {s.armored_rally_duration:g} с даёт себе и союзникам в радиусе {s.armored_rally_radius:g} защиту от одного попадания, включая лучи. Защиты не складываются. Перезарядка {s.armored_rally_cooldown:g} с.",
        ],
        "queen": [
            f"Спутников в начале: {s.queen_brood_initial}. Каждые {s.queen_brood_growth_interval:g} с без урона +1, максимум {s.queen_brood_max}. При получении урона теряет ХП; потеря спутников: {s.queen_brood_loss}. Спутники копируют оружие и модификаторы атаки с коэффициентом урона {s.queen_brood_damage:g}.",
            f"{s.queen_focus_duration:g} с: атакующая формация к курсору, урон спутников ×{s.queen_focus_damage_multiplier:g}. Перезарядка {s.queen_focus_cooldown:g} с.",
            f"Спутники не стреляют и перехватывают снаряды в радиусе {s.queen_swarm_radius:g}. Заряды: {s.queen_swarm_charges_per_companion} × число спутников при применении. Длится до {s.queen_swarm_duration:g} с или до исчерпания зарядов. Перезарядка {s.queen_swarm_cooldown:g} с.",
        ],
    }
    catalog = []
    for class_id, hero in CLASSES.items():
        skills = []
        for index, (name, symbol) in enumerate(hero["skills"]):
            key = ("passive", "q", "e")[index]
            skill = {"key": key, "name": name, "symbol": symbol, "description": descriptions[class_id][index]}
            if key != "passive":
                prefix = SKILL_SETTINGS[class_id][key]
                skill.update(cooldown=getattr(s, prefix + "_cooldown"), duration=getattr(s, prefix + "_duration"))
            skills.append(skill)
        catalog.append({**hero, "id": class_id, "skills": skills})
    return catalog


@dataclass
class ClassState:
    q_ready: float = 0.0
    e_ready: float = 0.0
    q_until: float = 0.0
    e_until: float = 0.0
    overload_cap: float = 0.0
    haste_until: float = 0.0
    chitin: bool = True
    chitin_at: float = 0.0
    guard_until: float = 0.0
    brood: int = 1
    brood_at: float = 3.0
    charges: int = 0
    facing: tuple[float, float] = (1.0, 0.0)


class FlyClassRules:
    def _new_class_state(self, at=0.0, player=None):
        settings = self._player_settings(player) if player is not None else self.settings
        return ClassState(brood=settings.queen_brood_initial,
                          brood_at=at + settings.queen_brood_growth_interval)

    def select_class(self, pid, class_id):
        p = self.players.get(pid)
        if p is None or not p.connected:
            return "not_connected"
        if self.phase not in ("lobby", "round_over", "match_over"):
            return "in_progress"
        if not isinstance(class_id, str) or class_id not in CLASSES:
            return "invalid"
        p.class_id = class_id
        p.skills = self._new_class_state(self.elapsed)
        return None

    def class_aim(self, pid, x, y):
        p = self.players.get(pid)
        if self.phase != "playing" or p is None or not p.alive or not p.connected or self.elapsed < p.stunned_until:
            return False
        if any(type(v) not in (int, float) or not 0 <= v <= limit for v, limit in ((x, 200), (y, 60))):
            return False
        dx, dy = x - p.center[0], (y - p.center[1]) * 2
        length = math.hypot(dx, dy)
        if length <= 1e-9:
            return False
        p.skills.facing = dx / length, dy / length
        return True

    def use_skill(self, pid, key, x=None, y=None):
        p = self.players.get(pid)
        if (self.phase != "playing" or p is None or not p.alive or not p.connected or
                self.elapsed < p.stunned_until or key not in ("q", "e")):
            return False
        s = p.skills
        if getattr(s, key + "_ready") > self.elapsed + 1e-9:
            return False
        if p.class_id == "queen" and key == "e" and s.brood <= 0:
            return False
        if x is not None or y is not None:
            if any(type(v) not in (int, float) or not 0 <= v <= limit for v, limit in ((x, 200), (y, 60))):
                return False
            self.class_aim(pid, x, y)  # A cursor on the fly keeps its previous facing.
        prefix = SKILL_SETTINGS[p.class_id][key]
        setattr(s, key + "_ready", self.elapsed + getattr(self._player_settings(p), prefix + "_cooldown"))
        setattr(s, key + "_until", self.elapsed + getattr(self._player_settings(p), prefix + "_duration"))
        if p.class_id == "ace" and key == "e":
            s.overload_cap = self.elapsed + self._player_settings(p).ace_overload_max_duration
            p.next_attack_at = min(p.next_attack_at, self.elapsed + self._class_attack_cooldown(p))
        elif p.class_id == "armored" and key == "e":
            for ally in self.alive():
                if ally.connected and math.hypot(ally.center[0] - p.center[0], (ally.center[1] - p.center[1]) * 2) <= self._player_settings(p).armored_rally_radius:
                    ally.skills.guard_until = max(ally.skills.guard_until, s.e_until)
        elif p.class_id == "queen" and key == "e":
            s.charges = self._player_settings(p).queen_swarm_charges_per_companion * s.brood
        return True

    def _class_attack_cooldown(self, p):
        speed = 1
        if p.class_id == "ace":
            if p.skills.e_until > self.elapsed + 1e-9:
                speed = self._player_settings(p).ace_overload_attack_multiplier
            if p.skills.haste_until > self.elapsed + 1e-9:
                speed = max(speed, 1 + self._player_settings(p).ace_run_attack_bonus / 100)
        if self._has_effect(p, "last_chance") and p.hp <= 1:
            speed *= self._player_settings(p).last_chance_attack_multiplier
        return 1 / (self._player_settings(p).attack_rate * speed)

    def _finish_class_dash(self, p):
        if self.phase == "playing" and p.alive and p.connected and p.class_id == "ace":
            p.skills.haste_until = self.elapsed + self._player_settings(p).ace_run_duration
            p.next_attack_at = min(p.next_attack_at, self.elapsed + self._class_attack_cooldown(p))

    def _class_speed(self, p, at=None):
        at = self.elapsed if at is None else at
        return self._player_settings(p).player_speed * (self._player_settings(p).ace_boost_speed_multiplier if p.class_id == "ace" and p.skills.q_until > max(0, at) + 1e-9 else 1)

    def _class_dash_cost(self, p):
        return self._player_settings(p).dash_cost * (self._player_settings(p).ace_boost_dash_cost_multiplier if p.class_id == "ace" and p.skills.q_until > self.elapsed + 1e-9 else 1)

    def _queen_defending(self, p, at=None):
        return (p.class_id == "queen" and p.skills.charges > 0 and
                p.skills.e_until > (self.elapsed if at is None else at) + 1e-9)

    def _brood_positions(self, p, position=None, at=None):
        if p.class_id != "queen":
            return []
        at = self.elapsed if at is None else at
        x, y = position if position is not None else (p.x, p.y)
        s = p.skills
        positions = []
        for i in range(s.brood):
            if s.q_until > at + 1e-9 and not self._queen_defending(p, at):
                # A short line perpendicular to the cursor, ahead of the queen.
                dx, dy = s.facing
                offset = (i - (s.brood - 1) / 2) * 3
                sx, sy = x + 3 + dx * 9 - dy * offset, y + 2 + (dy * 9 + dx * offset) / 2
            else:
                angle = at * 2 + i * math.tau / max(1, s.brood)
                sx, sy = x + 3 + math.cos(angle) * 10, y + 2 + math.sin(angle) * 5
            positions.append((max(1.5, min(198.5, sx)), max(1, min(58.5, sy))))
        return positions

    def _barrier_cells(self, p, position=None):
        x, y = position if position is not None else (p.x, p.y)
        angle = math.atan2(p.skills.facing[1], p.skills.facing[0])
        # Rasterize exactly the cells rendered by the client, one row = two columns.
        span = math.radians(self._player_settings(p).armored_barrier_angle)
        radius = self._player_settings(p).armored_barrier_radius
        steps = max(1, math.ceil(self._player_settings(p).armored_barrier_angle / 5 * radius / 10))
        return {(math.floor(x + 3 + math.cos(angle - span / 2 + i * span / steps) * radius),
                 math.floor(y + 2 + math.sin(angle - span / 2 + i * span / steps) * radius / 2))
                for i in range(steps + 1)}

    def _class_intercepts(self, cells, fraction=1.0, previous=None, *, projectile=True, players=None):
        cells = set(cells)
        if not cells or self.phase != "playing":
            return False
        previous = previous if previous is not None else getattr(self, "_previous_flies", {})
        start = getattr(self, "_step_started_at", self.elapsed)
        at = start + (self.elapsed - start) * fraction
        for p in self.alive() if players is None else players:
            if not p.connected:
                continue
            px, py = previous.get(p.id, (p.x, p.y))
            position = px + (p.x - px) * fraction, py + (p.y - py) * fraction
            if p.class_id == "armored" and p.skills.q_until > at + 1e-9:
                if cells & self._barrier_cells(p, position):
                    return True
            if projectile and self._queen_defending(p, at):
                cx, cy = position[0] + 3, position[1] + 2
                if any(math.hypot(c + .5 - cx, (r + .5 - cy) * 2) <= self._player_settings(p).queen_swarm_radius for c, r in cells):
                    p.skills.charges -= 1
                    if p.skills.charges == 0:
                        p.skills.e_until = self.elapsed
                    return True
        return False

    def _tick_classes(self):
        for p in self.alive():
            s = p.skills
            if p.class_id == "armored" and not s.chitin and self.elapsed + 1e-9 >= s.chitin_at:
                s.chitin = True
            if p.class_id == "queen" and self.elapsed + 1e-9 >= s.brood_at:
                interval = self._player_settings(p).queen_brood_growth_interval
                count = 1 + math.floor(max(0, self.elapsed - s.brood_at) / interval)
                s.brood = min(self._player_settings(p).queen_brood_max, s.brood + count)
                s.brood_at += count * interval

    def _class_absorbs(self, p):
        s = p.skills
        if s.guard_until > self.elapsed + 1e-9:
            s.guard_until = 0
        elif p.class_id == "armored" and s.chitin:
            s.chitin = False
        else:
            return False
        s.chitin_at = self.elapsed + self._player_settings(p).armored_chitin_regen
        return True

    def _class_snapshot(self, p):
        s = p.skills
        remaining = lambda until: round(max(0, until - self.elapsed), 3)
        usable = self.phase in ("playing", "cutscene") and p.alive and p.connected
        if p.class_id == "ace":
            passive = f"+{self._player_settings(p).ace_run_attack_bonus:g}% · {remaining(s.haste_until):g}с" if s.haste_until > self.elapsed else "После дэша"
        elif p.class_id == "armored":
            passive = "Готов" if s.chitin else f"{remaining(s.chitin_at):g}с"
        else:
            passive = f"{s.brood} / {self._player_settings(p).queen_brood_max}"
        return {"passive": passive, "q_cooldown": remaining(s.q_ready), "e_cooldown": remaining(s.e_ready),
                "q_remaining": remaining(s.q_until) if usable else 0,
                "e_remaining": remaining(s.e_until) if usable else 0,
                "haste_remaining": remaining(s.haste_until) if usable else 0,
                "chitin": usable and p.class_id == "armored" and s.chitin,
                "guard_remaining": remaining(s.guard_until) if usable else 0,
                "brood": s.brood if p.class_id == "queen" else 0,
                "charges": s.charges if self._queen_defending(p) and usable else 0,
                "defending": usable and self._queen_defending(p),
                "barrier": sorted(self._barrier_cells(p)) if usable and p.class_id == "armored" and s.q_until > self.elapsed else [],
                "companions": self._brood_positions(p) if usable else []}
