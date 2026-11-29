"""Server-owned drops and extensible upgrades. No room or transport dependencies."""
from __future__ import annotations

import math
from dataclasses import dataclass, field

PICKUP_RADIUS = 2.0
PICKUP_LIFETIME = 30.0
MAX_PICKUPS = 64
FIRE_LEASE = .25
BEAM_WEAPONS = ("eye_laser", "lightning", "cryo")
WEAPON_UPGRADES = (*BEAM_WEAPONS, "fire")

# Source-specific growth; bases remain first-wave settings, never previous-wave totals.
WAVE_VALUE_MULTIPLIERS = {
    "eye_laser_dps": "eye_laser_damage_wave_multiplier",
    "fire_damage": "fire_damage_wave_multiplier",
    "burn_dps": "burn_damage_wave_multiplier",
    "lightning_dps": "lightning_damage_wave_multiplier",
    "lightning_chain_damage": "lightning_chain_damage_wave_multiplier",
    "cryo_dps": "cryo_damage_wave_multiplier",
    "nuke_damage_percent": "nuke_damage_wave_multiplier",
    "heart_heal": "heart_heal_wave_multiplier",
    "healing_cloud_regen": "healing_cloud_heal_wave_multiplier",
    "revive_hp": "revive_heal_wave_multiplier",
    "arrow_damage": "arrow_damage_wave_multiplier",
    "tongue_damage": "tongue_damage_wave_multiplier",
    "mouth_damage": "mouth_damage_wave_multiplier",
    "laser_damage": "laser_damage_wave_multiplier",
    "turnstile_damage": "turnstile_damage_wave_multiplier",
    "mentor_beam_damage": "mentor_beam_damage_wave_multiplier",
    "mentor_torpedo_damage": "mentor_torpedo_damage_wave_multiplier",
    "mentor_money_damage": "mentor_money_damage_wave_multiplier",
    "zhukov_book_damage": "zhukov_book_damage_wave_multiplier",
    "zhukov_question_damage": "zhukov_question_damage_wave_multiplier",
    "zhukov_keyboard_damage": "zhukov_keyboard_damage_wave_multiplier",
}

# Shared numeric limits; RoomSettings owns defaults, the client exposes every field.
UPGRADE_LIMITS = {
    "weak_spot_duration": (.1, 120), "weak_spot_mark_duration": (.1, 60),
    "weak_spot_bonus": (0, 500), "ghost_duration": (.1, 120),
    "decoy_duration": (.1, 120), "decoy_blast_radius": (1, 100),
    "last_chance_duration": (.1, 120), "last_chance_damage_multiplier": (1, 20),
    "last_chance_attack_multiplier": (1, 10),
    "mutation_duration": (.1, 120), "mutation_angle": (1, 85),
    "mutation_damage_multiplier": (0, 5),
    "rewind_duration": (.1, 300), "rewind_seconds": (.1, 10),
    "rewind_grace": (.1, 5),
    "heart_lifetime": (.1, 300),
    "fire_duration": (.1, 120), "fire_damage": (0, 10000),
    "burn_dps": (0, 10000), "burn_duration": (.1, 60),
    "lightning_duration": (.1, 120), "lightning_dps": (0, 10000),
    "lightning_chain_damage": (0, 10000), "lightning_chain_interval": (.1, 10),
    "lightning_chain_radius": (1, 100),
    "healing_cloud_duration": (.1, 120), "healing_cloud_radius": (1, 80),
    "healing_cloud_regen": (0, 100),
    "time_slow_duration": (.1, 120), "time_slow_percent": (0, 99),
    "revive_hp": (1, 10000), "revive_drop_weight": (0, 10),
    "coffee_duration": (.1, 120), "coffee_regen_bonus": (0, 1000),
    "cryo_duration": (.1, 120), "cryo_dps": (0, 10000),
    "cryo_slow_percent": (0, 99), "cryo_slow_duration": (.1, 60),
}


@dataclass
class Effect:
    expires_at: float
    credit: dict[str, float] = field(default_factory=dict)


@dataclass
class Burn:
    started_at: float
    expires_at: float
    owner_id: int
    credit: float = 0.0
    multiplier: float = 1.0


@dataclass
class Decoy:
    id: int
    owner_id: int
    x: float
    y: float
    expires_at: float
    color: int
    name: str = "Приманка"
    alive: bool = True
    connected: bool = True
    stunned_until: float = 0
    dash_remaining: float = 0

    @property
    def center(self):
        return int(self.x) + 3, int(self.y) + 2


@dataclass
class Pickup:
    id: int
    kind: str
    x: float
    y: float
    expires_at: float


@dataclass(frozen=True)
class Upgrade:
    name: str
    icon: str
    duration_setting: str = ""
    encounters: tuple[str, ...] = ()
    duration: float = 0.0
    weapon: bool = False
    weight_setting: str = ""

    def available(self, game):
        return not self.encounters or game.boss_type in self.encounters

    def collect(self, game, player):
        """Return false to leave a drop on the ground."""
        return True

    def tick(self, game, player, effect, dt):
        pass


class Heart(Upgrade):
    def collect(self, game, player):
        if player.hp >= player.max_hp or game.wave_value(1, "heart_heal") <= 0:
            return False
        player.hp = min(player.max_hp, round(player.hp + game.wave_value(1, "heart_heal"), 6))
        return True


class Umbrella(Upgrade):
    def available(self, game):
        return game.boss_type == "timur" and game.bruno_active and game.bruno_hp > 0


class BeamWeapon(Upgrade):
    dps_setting = "eye_laser_dps"

    def tick(self, game, player, effect, dt):
        if not game._beam_firing(player, game.elapsed - dt):
            return
        # Integrate the swept beam as the fly and bosses move between frames.
        previous = getattr(game, "_previous_flies", {}).get(player.id, (player.x, player.y))
        bosses = {key: position for key, (_, position, _) in game._boss_shapes().items()}
        old_bosses = getattr(game, "_previous_bosses", bosses)
        obstacles = [(o["x"], o["y"]) for o in game.zhukov_obstacles]
        old_obstacles = game._previous_obstacles if len(game._previous_obstacles) == len(obstacles) else obstacles
        travel = math.hypot(player.x - previous[0], (player.y - previous[1]) * 2)
        travel += max(math.hypot(x - old_bosses[key][0], (y - old_bosses[key][1]) * 2)
                      for key, (x, y) in bosses.items())
        travel += dt * 20 if player.class_id == "queen" else 0
        travel += max((math.hypot(x - ox, (y - oy) * 2)
                       for (ox, oy), (x, y) in zip(old_obstacles, obstacles)), default=0.0)
        samples = max(1, math.ceil(travel * 2))
        exposure = {}
        for index in range(samples):
            t = (index + .5) / samples
            position = (previous[0] + (player.x - previous[0]) * t,
                        previous[1] + (player.y - previous[1]) * t)
            positions = {key: (old_bosses[key][0] + (x - old_bosses[key][0]) * t,
                               old_bosses[key][1] + (y - old_bosses[key][1]) * t)
                         for key, (x, y) in bosses.items()}
            obstacle_positions = [(ox + (x - ox) * t, oy + (y - oy) * t)
                                  for (ox, oy), (x, y) in zip(old_obstacles, obstacles)]
            for rays, multiplier in game._weapon_ray_groups(player, position, positions, game.elapsed - dt + dt * t,
                                                            obstacle_positions):
                targets = dict.fromkeys(target for _, _, target in rays if target)
                for target in targets:
                    exposure[target] = exposure.get(target, 0.0) + dt / samples / len(targets) * multiplier
        for target, duration in exposure.items():
            credit = effect.credit.get(target, 0.0) + getattr(game.settings, self.dps_setting) * duration
            damage = math.floor(credit + 1e-9)
            effect.credit[target] = max(0.0, credit - damage)
            if target in game._vulnerable_bosses():
                game._mark_boss(player, target)
            if damage:
                game._damage_boss(target, game.wave_value(damage, self.dps_setting), player.id)
                game._resolve_round()
                if game.phase != "playing":
                    return
            if target in game._vulnerable_bosses():
                self.on_contact(game, player, effect, target, dt, duration / dt if dt else 0)
                if game.phase != "playing":
                    return
                game._mutate_beam(player, effect, target)
                if game.phase != "playing":
                    return

    def on_contact(self, game, player, effect, target, dt, multiplier=1):
        pass


class EyeLasers(BeamWeapon):
    pass


class Lightning(BeamWeapon):
    dps_setting = "lightning_dps"

    def on_contact(self, game, player, effect, target, dt, multiplier=1):
        if game.elapsed + 1e-9 < effect.credit.get("next_arc", 0):
            return
        effect.credit["next_arc"] = game.elapsed + game.settings.lightning_chain_interval
        game._chain_lightning(player, target, multiplier)


class Cryolator(BeamWeapon):
    dps_setting = "cryo_dps"

    def on_contact(self, game, player, effect, target, dt, multiplier=1):
        game.pickups.frozen[target] = game.elapsed + game.settings.cryo_slow_duration


class Coffee(Upgrade):
    def collect(self, game, player):
        player.stamina = player.max_stamina
        return True


class TimeSlow(Upgrade):
    def collect(self, game, player):
        game.pickups.slow_until = game.elapsed + game.settings.time_slow_duration
        return True


class Revive(Upgrade):
    @staticmethod
    def candidates(game):
        return [p for p in game.players.values() if p.connected and p.participated and not p.alive]

    def available(self, game):
        return bool(self.candidates(game)) and game.scaled_setting("revive_hp") > 0

    def collect(self, game, player):
        candidates = self.candidates(game)
        if not candidates or game.scaled_setting("revive_hp") <= 0:
            return False
        ally = game.rng.choice(candidates)
        ally.x, ally.y = player.x, player.y
        ally.hp = min(ally.max_hp, game.scaled_setting("revive_hp"))
        ally.alive = True
        ally.in_mouth = False
        ally.dx = ally.dy = 0
        ally.stunned_until = ally.dash_remaining = ally.dash_vx = ally.dash_vy = 0.0
        ally.effects.clear()
        ally.fire_until = 0.0
        ally.next_attack_at = game.elapsed
        ally.stamina = ally.max_stamina
        # Revival keeps ability cooldowns, but cannot retain active class effects.
        ally.skills.brood = game.settings.queen_brood_initial
        ally.skills.brood_at = game.elapsed + game._player_settings(ally).queen_brood_growth_interval
        ally.skills.chitin = False
        ally.skills.chitin_at = game.elapsed + game._player_settings(ally).armored_chitin_regen
        return True


class Nuke(Upgrade):
    def collect(self, game, player):
        targets = game._vulnerable_bosses()
        if not targets:
            return False
        x, y = player.center
        target, (bx, by, maximum) = min(targets.items(), key=lambda item:
            math.hypot(item[1][0] - x, (item[1][1] - y) * 2))
        game.pickups.explosions.append({"x": bx, "y": by, "until": game.elapsed + .8})
        damage = game.wave_value(math.ceil(maximum * game.settings.nuke_damage_percent / 100), "nuke_damage_percent")
        game._damage_boss(target, damage, player.id)
        game._resolve_round()
        return True


class DecoyUpgrade(Upgrade):
    def collect(self, game, player):
        # Refresh replaces the owner's old lure without an early explosion.
        game.pickups.decoys = [d for d in game.pickups.decoys if d.owner_id != player.id]
        game.pickups.decoys.append(Decoy(-game.pickups.next_id, player.id, player.x, player.y,
                                        game.elapsed + game.settings.decoy_duration, player.color))
        game.pickups.next_id += 1
        return True


class Rewind(Upgrade):
    def collect(self, game, player):
        player.rewind_history = [(game.elapsed, player.x, player.y, player.hp)]
        return True


HEART = Heart("Сердечко", "❤️")
# Add an Upgrade subclass here; spawning, refresh, HUD and snapshots use this registry.
UPGRADES = {
    "weak_spot": Upgrade("Уязвимое место", "🎯", "weak_spot_duration"),
    "ghost": Upgrade("Призрачная муха", "👻", "ghost_duration"),
    "decoy": DecoyUpgrade("Приманка", "🎭", "decoy_duration"),
    "last_chance": Upgrade("Последний шанс", "🥊", "last_chance_duration"),
    "mutation": Upgrade("Мутация", "🧬", "mutation_duration"),
    "rewind": Rewind("Перемотка", "📼", "rewind_duration"),
    "eye_laser": EyeLasers("Лазеры из глаз", "👁️", "eye_laser_duration", weapon=True),
    "nuke": Nuke("Ядерка", "💣"),
    "umbrella": Umbrella("Зонтик", "☂️", duration=15.0),
    "fire": Upgrade("Поджигатель", "🔥", "fire_duration", weapon=True),
    "lightning": Lightning("Цепная молния", "⚡", "lightning_duration", weapon=True),
    "healing_cloud": Upgrade("Лечебное облако", "💚", "healing_cloud_duration"),
    "time_slow": TimeSlow("Замедление времени", "⏳", "time_slow_duration"),
    "revive": Revive("Реанимация", "🩺", weight_setting="revive_drop_weight"),
    "coffee": Coffee("Кофе", "☕", "coffee_duration"),
    "cryo": Cryolator("Криолятор", "❄️", "cryo_duration", weapon=True),
}


class PickupSystem:
    def __init__(self, game):
        self.items: list[Pickup] = []
        self.explosions: list[dict] = []
        self.arcs: list[dict] = []
        self.burns: dict[str, Burn] = {}
        self.frozen: dict[str, float] = {}
        self.marks: dict[str, float] = {}
        self.decoys: list[Decoy] = []
        self.rewind_trails: list[dict] = []
        self.decoy_blasts: list[dict] = []
        self.slow_until = 0.0
        self.heal_credit: dict[int, float] = {}
        self.next_id = 1
        self.heart_timer = game.settings.heart_spawn_interval
        self.upgrade_timer = game.rng.uniform(game.settings.upgrade_spawn_min, game.settings.upgrade_spawn_max)

    def spawn(self, game, kind):
        if len(self.items) >= MAX_PICKUPS:
            return
        # Keep drops fully visible and outside bosses, players and existing drops.
        for _ in range(100):
            x, y = game.rng.uniform(3, 196), game.rng.uniform(2, 57)
            if game._pickup_position_free(x, y) and all(
                    math.hypot(item.x - x, (item.y - y) * 2) > 6 for item in self.items):
                lifetime = game.settings.heart_lifetime if kind == "heart" else PICKUP_LIFETIME
                self.items.append(Pickup(self.next_id, kind, x, y, game.elapsed + lifetime))
                self.next_id += 1
                return

    def tick(self, game, dt, previous):
        self.marks = {target: until for target, until in self.marks.items()
                      if until > game.elapsed + 1e-9 and target in game._vulnerable_bosses()}
        self.rewind_trails = [trail for trail in self.rewind_trails if trail["until"] > game.elapsed]
        self.decoy_blasts = [blast for blast in self.decoy_blasts if blast["until"] > game.elapsed]
        for decoy in list(self.decoys):
            owner = game.players.get(decoy.owner_id)
            if not owner or not owner.alive or not owner.connected:
                self.decoys.remove(decoy)
            elif decoy.expires_at <= game.elapsed + 1e-9:
                game._explode_decoy(decoy)
                self.decoys.remove(decoy)
        self.frozen = {target: until for target, until in self.frozen.items() if until > game.elapsed + 1e-9}
        self.items = [item for item in self.items if item.expires_at > game.elapsed + 1e-9 and
                      (item.kind != "revive" or UPGRADES["revive"].available(game))]
        self.explosions = [effect for effect in self.explosions if effect["until"] > game.elapsed]
        self.arcs = [arc for arc in self.arcs if arc["until"] > game.elapsed]
        self.heart_timer -= dt
        self.upgrade_timer -= dt
        if self.heart_timer <= 1e-9:
            self.spawn(game, "heart")
            self.heart_timer += game.settings.heart_spawn_interval
        if self.upgrade_timer <= 1e-9:
            eligible = [key for key, upgrade in UPGRADES.items() if upgrade.available(game)]
            weights = [getattr(game.settings, UPGRADES[key].weight_setting) if UPGRADES[key].weight_setting else 1
                       for key in eligible]
            if eligible:
                self.spawn(game, game.rng.choices(eligible, weights=weights)[0])
            self.upgrade_timer += game.rng.uniform(game.settings.upgrade_spawn_min, game.settings.upgrade_spawn_max)
        for player in game.alive():
            for kind, effect in list(player.effects.items()):
                if effect.expires_at <= game.elapsed - dt + 1e-9:
                    del player.effects[kind]
                    continue
                UPGRADES[kind].tick(game, player, effect, dt)
                if game.phase != "playing":
                    return
        self._heal_clouds(game, dt, previous)
        self._tick_burns(game, dt)
        if game.phase != "playing":
            return
        # Claim once, in player ID order. Swept sprite bounds catch a dash over a drop.
        for item in list(self.items):
            if item.kind == "revive" and not UPGRADES["revive"].available(game):
                self.items.remove(item)
                continue
            upgrade = HEART if item.kind == "heart" else UPGRADES[item.kind]
            for player in game.alive():
                if not game._fly_sweeps_pickup(player, previous.get(player.id, (player.x, player.y)), item):
                    continue
                self.items.remove(item)
                if not upgrade.collect(game, player):
                    self.items.append(item)
                    continue
                if game.phase != "playing":
                    return
                duration = (getattr(game.settings, upgrade.duration_setting)
                            if upgrade.duration_setting else upgrade.duration)
                if duration:
                    if upgrade.weapon:
                        for kind in WEAPON_UPGRADES:
                            player.effects.pop(kind, None)
                        player.fire_until = 0.0
                    player.effects[item.kind] = Effect(game.elapsed + duration)
                game._post(f"{player.name}: {upgrade.icon} {upgrade.name}")
                if game.phase != "playing":
                    return
                break

    def ignite(self, game, target, owner_id, multiplier=1.0):
        if target not in game._vulnerable_bosses():
            return
        previous = self.burns.get(target)
        self.burns[target] = Burn(previous.started_at if previous else game.elapsed, game.elapsed + game.settings.burn_duration,
                                  owner_id, previous.credit if previous else 0.0, multiplier)

    def _tick_burns(self, game, dt):
        for target, burn in list(self.burns.items()):
            if target not in game._vulnerable_bosses():
                self.burns.pop(target, None)
                continue
            active_dt = max(0.0, min(game.elapsed, burn.expires_at) - max(game.elapsed - dt, burn.started_at))
            burn.credit += game.settings.burn_dps * active_dt * burn.multiplier
            damage = math.floor(burn.credit + 1e-9)
            burn.credit = max(0, burn.credit - damage)
            if damage:
                game._damage_boss(target, game.wave_value(damage, "burn_dps"), burn.owner_id)
                game._resolve_round()
                if game.phase != "playing":
                    return
            if burn.expires_at <= game.elapsed + 1e-9:
                self.burns.pop(target, None)

    def _heal_clouds(self, game, dt, previous):
        clouds = [p for p in game.alive() if p.effects.get("healing_cloud") and
                  p.effects["healing_cloud"].expires_at > game.elapsed - dt + 1e-9]
        for player in game.alive():
            if player.hp >= player.max_hp or not clouds:
                self.heal_credit.pop(player.id, None)
                continue
            start = previous.get(player.id, (player.x, player.y))
            # Sample the moving circles and players, so dashes do not skip cloud exposure.
            travel = max([math.hypot(player.x - start[0], (player.y - start[1]) * 2)] +
                         [math.hypot(p.x - previous.get(p.id, (p.x, p.y))[0],
                                     (p.y - previous.get(p.id, (p.x, p.y))[1]) * 2) for p in clouds])
            samples = max(1, math.ceil(travel * 2))
            exposure = 0.0
            for i in range(samples):
                t = (i + .5) / samples
                x, y = start[0] + (player.x - start[0]) * t, start[1] + (player.y - start[1]) * t
                if any(math.hypot(x - (previous.get(p.id, (p.x, p.y))[0] * (1 - t) + p.x * t),
                                  (y - (previous.get(p.id, (p.x, p.y))[1] * (1 - t) + p.y * t)) * 2)
                       <= game.settings.healing_cloud_radius for p in clouds):
                    exposure += dt / samples
            credit = self.heal_credit.get(player.id, 0.0) + exposure * game.settings.healing_cloud_regen
            pulses = math.floor((credit + 1e-9) * 2)
            if pulses:
                player.hp = min(player.max_hp, round(player.hp + game.wave_value(pulses * .5, "healing_cloud_regen"), 6))
            self.heal_credit[player.id] = max(0.0, credit - pulses * .5)

    def snapshot(self, now=0.0):
        return [{"id": item.id, "kind": item.kind, "x": item.x, "y": item.y,
                 "icon": (HEART if item.kind == "heart" else UPGRADES[item.kind]).icon,
                 "remaining": max(0, item.expires_at - now)}
                for item in self.items]
