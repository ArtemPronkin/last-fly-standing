"""Server-owned drops and extensible upgrades. No room or transport dependencies."""
from __future__ import annotations

import math
from dataclasses import dataclass, field

PICKUP_RADIUS = 2.0
SHIELD_RADIUS = 11.0  # Screen units; one row is two columns high.
PICKUP_LIFETIME = 30.0
MAX_PICKUPS = 64
FIRE_LEASE = .25


@dataclass
class Effect:
    expires_at: float
    credit: dict[str, float] = field(default_factory=dict)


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

    def available(self, game):
        return not self.encounters or game.boss_type in self.encounters

    def collect(self, game, player):
        """Return false to leave a drop on the ground."""
        return True

    def tick(self, game, player, effect, dt):
        pass


class Heart(Upgrade):
    def collect(self, game, player):
        if player.hp >= player.max_hp:
            return False
        player.hp = min(player.max_hp, player.hp + 1)
        return True


class Shield(Upgrade):
    pass


class Umbrella(Upgrade):
    def available(self, game):
        return game.boss_type == "timur" and game.bruno_active and game.bruno_hp > 0


class EyeLasers(Upgrade):
    def tick(self, game, player, effect, dt):
        if player.fire_until <= game.elapsed - dt + 1e-9 or player.stunned_until > game.elapsed - dt + 1e-9:
            return
        # Integrate the swept beam as the fly and bosses move between frames.
        previous = getattr(game, "_previous_flies", {}).get(player.id, (player.x, player.y))
        bosses = {key: position for key, (_, position, _) in game._boss_shapes().items()}
        old_bosses = getattr(game, "_previous_bosses", bosses)
        travel = math.hypot(player.x - previous[0], (player.y - previous[1]) * 2)
        travel += max(math.hypot(x - old_bosses[key][0], (y - old_bosses[key][1]) * 2)
                      for key, (x, y) in bosses.items())
        samples = max(1, math.ceil(travel * 2))
        exposure = {}
        for index in range(samples):
            t = (index + .5) / samples
            position = (previous[0] + (player.x - previous[0]) * t,
                        previous[1] + (player.y - previous[1]) * t)
            positions = {key: (old_bosses[key][0] + (x - old_bosses[key][0]) * t,
                               old_bosses[key][1] + (y - old_bosses[key][1]) * t)
                         for key, (x, y) in bosses.items()}
            targets = dict.fromkeys(target for _, _, target in game._player_laser_rays(player, position, positions) if target)
            # Both eye rays together deal the configured DPS, never twice that amount.
            for target in targets:
                exposure[target] = exposure.get(target, 0.0) + dt / samples / len(targets)
        for target, duration in exposure.items():
            credit = effect.credit.get(target, 0.0) + game.settings.eye_laser_dps * duration
            damage = math.floor(credit + 1e-9)
            effect.credit[target] = max(0.0, credit - damage)
            if damage:
                game._damage_boss(target, damage, player.id)
                game._resolve_round()
                if game.phase != "playing":
                    return


class Nuke(Upgrade):
    def collect(self, game, player):
        targets = game._vulnerable_bosses()
        if not targets:
            return False
        x, y = player.center
        target, (bx, by, maximum) = min(targets.items(), key=lambda item:
            math.hypot(item[1][0] - x, (item[1][1] - y) * 2))
        game.pickups.explosions.append({"x": bx, "y": by, "until": game.elapsed + .8})
        game._damage_boss(target, math.ceil(maximum * game.settings.nuke_damage_percent / 100), player.id)
        game._resolve_round()
        return True


HEART = Heart("Сердечко", "❤️")
# Add an Upgrade subclass here; spawning, refresh, HUD and snapshots use this registry.
UPGRADES = {
    "shield": Shield("Щит", "🛡️", "shield_duration", ("timur", "zhukov")),
    "eye_laser": EyeLasers("Лазеры из глаз", "👁️", "eye_laser_duration"),
    "nuke": Nuke("Ядерка", "💣"),
    "umbrella": Umbrella("Зонтик", "☂️", duration=15.0),
}


class PickupSystem:
    def __init__(self, game):
        self.items: list[Pickup] = []
        self.explosions: list[dict] = []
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
                self.items.append(Pickup(self.next_id, kind, x, y, game.elapsed + PICKUP_LIFETIME))
                self.next_id += 1
                return

    def tick(self, game, dt, previous):
        self.items = [item for item in self.items if item.expires_at > game.elapsed]
        self.explosions = [effect for effect in self.explosions if effect["until"] > game.elapsed]
        self.heart_timer -= dt
        self.upgrade_timer -= dt
        if self.heart_timer <= 1e-9:
            self.spawn(game, "heart")
            self.heart_timer += game.settings.heart_spawn_interval
        if self.upgrade_timer <= 1e-9:
            eligible = [key for key, upgrade in UPGRADES.items() if upgrade.available(game)]
            if eligible:
                self.spawn(game, game.rng.choice(eligible))
            self.upgrade_timer += game.rng.uniform(game.settings.upgrade_spawn_min, game.settings.upgrade_spawn_max)
        for player in game.alive():
            for kind, effect in list(player.effects.items()):
                if effect.expires_at <= game.elapsed - dt + 1e-9:
                    del player.effects[kind]
                    continue
                UPGRADES[kind].tick(game, player, effect, dt)
                if game.phase != "playing":
                    return
        # Claim once, in player ID order. Swept sprite bounds catch a dash over a drop.
        for item in list(self.items):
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
                    player.effects[item.kind] = Effect(game.elapsed + duration)
                game._post(f"{player.name}: {upgrade.icon} {upgrade.name}")
                if game.phase != "playing":
                    return
                break

    def snapshot(self):
        return [{"id": item.id, "kind": item.kind, "x": item.x, "y": item.y,
                 "icon": (HEART if item.kind == "heart" else UPGRADES[item.kind]).icon}
                for item in self.items]
