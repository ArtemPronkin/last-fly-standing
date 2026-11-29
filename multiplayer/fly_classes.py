"""Fly archetypes, server-owned skills and shared ASCII protection geometry."""
from __future__ import annotations

import math
from dataclasses import dataclass, field


CLASSES = {
    "ace": {
        "name": "Муха-ас", "symbol": ">>", "role": "Скорость и риск",
        "skills": [
            {"key": "passive", "name": "На волоске", "symbol": "~>",
             "description": "После выхода из опасной близости: стрельба ×1,5 на 3 с. Каждая опасность даёт бонус один раз; получение урона отменяет пролёт."},
            {"key": "q", "name": "Форсаж", "symbol": ">>", "cooldown": 12, "duration": 4,
             "description": "4 с: скорость полёта ×1,6, стоимость дэша вдвое меньше. Перезарядка 12 с."},
            {"key": "e", "name": "Перегрузка", "symbol": "!!", "cooldown": 35, "duration": 4,
             "description": "4 с: стрельба снарядами ×3. Попадания снарядов продлевают эффект на 0,2 с, максимум до 8 с от применения. Перезарядка 35 с."},
        ],
    },
    "armored": {
        "name": "Панцирная муха", "symbol": "[]", "role": "Защита команды",
        "skills": [
            {"key": "passive", "name": "Хитин", "symbol": "[]",
             "description": "Полностью поглощает одно попадание. Восстанавливается через 10 с без получения урона или поглощения попадания."},
            {"key": "q", "name": "Заслон", "symbol": ")", "cooldown": 12, "duration": 5,
             "description": "5 с: дуга перед мухой в направлении курсора перехватывает снаряды, турникеты и контактные атаки. Лучи проходят насквозь. Перезарядка 12 с."},
            {"key": "e", "name": "Держимся!", "symbol": "{}", "cooldown": 35, "duration": 8,
             "description": "На 8 с даёт себе и союзникам в радиусе 25 защиту от одного попадания, включая лучи. Защиты не складываются. Перезарядка 35 с."},
        ],
    },
    "queen": {
        "name": "Муха-матка", "symbol": "W", "role": "Рой и огневая мощь",
        "skills": [
            {"key": "passive", "name": "Выводок", "symbol": "w",
             "description": "Начинает с 1 спутником. Каждые 3 с без урона +1, максимум 7. Получение урона снимает ХП и одного спутника. Спутники повторяют обычные выстрелы с уроном 0,5."},
            {"key": "q", "name": "На цель!", "symbol": ">w", "cooldown": 12, "duration": 6,
             "description": "6 с: атакующая формация к курсору, урон спутников ×2. Перезарядка 12 с."},
            {"key": "e", "name": "Защитный рой", "symbol": "(w)", "cooldown": 40, "duration": 30,
             "description": "Спутники не стреляют и перехватывают снаряды рядом с владельцем. Заряды: 3 × число спутников при применении. Длится до 30 с или до исчерпания зарядов. Перезарядка 40 с."},
        ],
    },
}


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
    damaged_at: float = -1.0
    # Keep object references: Python may reuse ids after projectiles disappear.
    near: dict = field(default_factory=dict)


class FlyClassRules:
    def select_class(self, pid, class_id):
        p = self.players.get(pid)
        if p is None or not p.connected:
            return "not_connected"
        if self.phase not in ("lobby", "round_over", "match_over"):
            return "in_progress"
        if not isinstance(class_id, str) or class_id not in CLASSES:
            return "invalid"
        p.class_id = class_id
        p.skills = ClassState()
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
        skill = CLASSES[p.class_id]["skills"][1 if key == "q" else 2]
        setattr(s, key + "_ready", self.elapsed + skill["cooldown"])
        setattr(s, key + "_until", self.elapsed + skill["duration"])
        if p.class_id == "ace" and key == "e":
            s.overload_cap = self.elapsed + 8
            p.next_attack_at = min(p.next_attack_at, self.elapsed + self._class_attack_cooldown(p))
        elif p.class_id == "armored" and key == "e":
            for ally in self.alive():
                if ally.connected and math.hypot(ally.center[0] - p.center[0], (ally.center[1] - p.center[1]) * 2) <= 25:
                    ally.skills.guard_until = max(ally.skills.guard_until, s.e_until)
        elif p.class_id == "queen" and key == "e":
            s.charges = 3 * s.brood
        return True

    def _class_attack_cooldown(self, p):
        speed = 1
        if p.class_id == "ace":
            if p.skills.e_until > self.elapsed + 1e-9:
                speed = 3
            elif p.skills.haste_until > self.elapsed + 1e-9:
                speed = 1.5
        return self.settings.attack_cooldown / speed

    def _class_speed(self, p, at=None):
        at = self.elapsed if at is None else at
        return self.settings.player_speed * (1.6 if p.class_id == "ace" and p.skills.q_until > max(0, at) + 1e-9 else 1)

    def _class_dash_cost(self, p):
        return self.settings.dash_cost * (.5 if p.class_id == "ace" and p.skills.q_until > self.elapsed + 1e-9 else 1)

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
        return {(math.floor(x + 3 + math.cos(angle - math.pi / 3 + i * math.pi / 36) * 10),
                 math.floor(y + 2 + math.sin(angle - math.pi / 3 + i * math.pi / 36) * 5)) for i in range(25)}

    def _class_intercepts(self, cells, fraction=1.0, previous=None, *, projectile=True):
        cells = set(cells)
        if not cells or self.phase != "playing":
            return False
        previous = previous if previous is not None else getattr(self, "_previous_flies", {})
        start = getattr(self, "_step_started_at", self.elapsed)
        at = start + (self.elapsed - start) * fraction
        for p in self.alive():
            if not p.connected:
                continue
            px, py = previous.get(p.id, (p.x, p.y))
            position = px + (p.x - px) * fraction, py + (p.y - py) * fraction
            if p.class_id == "armored" and p.skills.q_until > at + 1e-9:
                if cells & self._barrier_cells(p, position):
                    return True
            if projectile and self._queen_defending(p, at):
                cx, cy = position[0] + 3, position[1] + 2
                if any(math.hypot(c + .5 - cx, (r + .5 - cy) * 2) <= 12 for c, r in cells):
                    p.skills.charges -= 1
                    if p.skills.charges == 0:
                        p.skills.e_until = self.elapsed
                    return True
        return False

    def _observe_near(self, hazard, cells, fraction=1.0, previous=None):
        cells = tuple(cells)
        previous = previous if previous is not None else getattr(self, "_previous_flies", {})
        for p in self.alive():
            if p.class_id != "ace" or not p.connected:
                continue
            px, py = previous.get(p.id, (p.x, p.y))
            cx = px + (p.x - px) * fraction + 3
            cy = py + (p.y - py) * fraction + 2
            if any(abs(c + .5 - cx) <= 8 and abs((r + .5 - cy) * 2) <= 8 for c, r in cells):
                self._mark_near(p, hazard)
            elif id(hazard) in p.skills.near:
                p.skills.near[id(hazard)]["inside"] = False

    def _mark_near(self, p, hazard):
        record = p.skills.near.setdefault(id(hazard), {"hazard": hazard, "seen": self.elapsed,
            "invalid": p.skills.damaged_at >= self.elapsed - 1e-9,
            "awarded": False})
        record["seen"] = self.elapsed
        record["inside"] = True

    def _observe_class_ray(self, hazard, start, end, fraction=1.0, previous=None):
        previous = previous if previous is not None else getattr(self, "_previous_flies", {})
        dx, dy = end[0] - start[0], (end[1] - start[1]) * 2
        length2 = dx * dx + dy * dy
        for p in self.alive():
            if p.class_id != "ace" or not p.connected:
                continue
            px, py = previous.get(p.id, (p.x, p.y))
            x = px + (p.x - px) * fraction + 3 - start[0]
            y = (py + (p.y - py) * fraction + 2 - start[1]) * 2
            t = max(0, min(1, (x * dx + y * dy) / length2)) if length2 else 0
            if math.hypot(x - dx * t, y - dy * t) <= 9:
                self._mark_near(p, hazard)
            elif id(hazard) in p.skills.near:
                p.skills.near[id(hazard)]["inside"] = False

    def _tick_classes(self):
        active = {id(o) for o in [*self.arrows, *self.turnstiles, *self.questions, *self.flying_keyboards, *self.torpedoes]}
        active.update(id(o) for o in (self._tongue_hazard, self._book_hazard, self._bruno_hazard, self._mentor_hazard, self._mouth_hazard))
        for p in self.alive():
            s = p.skills
            if p.class_id == "armored" and not s.chitin and self.elapsed + 1e-9 >= s.chitin_at:
                s.chitin = True
            if p.class_id == "queen" and self.elapsed + 1e-9 >= s.brood_at:
                count = 1 + math.floor(max(0, self.elapsed - s.brood_at) / 3)
                s.brood = min(7, s.brood + count)
                s.brood_at += count * 3
            for key, record in list(s.near.items()):
                if not record["inside"] or record["seen"] < self.elapsed - 1e-9 or key not in active:
                    if not record["invalid"] and not record["awarded"]:
                        record["awarded"] = True
                        s.haste_until = self.elapsed + 3
                        p.next_attack_at = min(p.next_attack_at, self.elapsed + self._class_attack_cooldown(p))
                    if key not in active:
                        del s.near[key]

    def _class_absorbs(self, p):
        s = p.skills
        if s.guard_until > self.elapsed + 1e-9:
            s.guard_until = 0
        elif p.class_id == "armored" and s.chitin:
            s.chitin = False
        else:
            return False
        s.chitin_at = self.elapsed + 10
        for record in s.near.values():
            record["invalid"] = True
        return True

    def _class_snapshot(self, p):
        s = p.skills
        remaining = lambda until: round(max(0, until - self.elapsed), 3)
        usable = self.phase in ("playing", "cutscene") and p.alive and p.connected
        if p.class_id == "ace":
            passive = f"Бонус {remaining(s.haste_until):g}с" if s.haste_until > self.elapsed else "Ждёт пролёта"
        elif p.class_id == "armored":
            passive = "Готов" if s.chitin else f"{remaining(s.chitin_at):g}с"
        else:
            passive = f"{s.brood} / 7"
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
