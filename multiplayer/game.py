"""Server-side rules for Last Fly Standing. No networking lives here."""

from __future__ import annotations

import math
import random
import secrets
from dataclasses import asdict, dataclass, field, replace
from decimal import Decimal, ROUND_CEILING, localcontext
from functools import lru_cache
from itertools import count
from pickups import (PickupSystem, Effect, UPGRADES, PICKUP_RADIUS, FIRE_LEASE,
                     UPGRADE_LIMITS, BEAM_WEAPONS, WEAPON_UPGRADES, WAVE_VALUE_MULTIPLIERS)
from fly_classes import CLASS_LIMITS, CLASS_INTEGER_FIELDS, ClassState, FlyClassRules, class_catalog
from progression import PlayerSettings, ProgressionRules, UPGRADING, BALL_SPEED
from encounters import (Encounter, TimurEncounter, MentorEncounter, KriosEncounter,
                        ZhukovEncounter, WaveRotation)
from zhukov import (ZHUKOV_W, ZHUKOV_H, BOOK_ART, QUESTIONS, ENGLISH_QUESTIONS,
                    QUESTION_TRANSLATIONS, TheoryQuestion, FlyingKeyboard, Coconut,
                    glyph_cells, BOOK_WINDUP, BOOK_SWING, DRINK_SECONDS, RETURN_SECONDS,
                    VU_INTRO_SECONDS, DEATH_SECONDS, COCONUT_FALL_SPEED, COCONUT_INTERVAL,
                    COCONUT_CRACK_SECONDS, COCONUT_SHAPE, COCONUT_RADIUS, COCONUT_DAMAGE,
                    COCONUT_EFFECT_SECONDS)
from krios import (KRIOS_NAME, KRIOS_W, KRIOS_H, KRIOS_PHASES, KRIOS_SWORD_LABEL,
                   HAIR_STRANDS, HAIR_HIT_INTERVAL, HAIR_HEAD_ROW, SWORD_ACTIVE,
                   SWORD_MODES, SWORD_SWEEP, SWORD_SPIN, ULT_WARNING,
                   JUMP_INTERVAL, JUMP_TIME, GUITAR_RANGE, GUITAR_ART, GUITAR_HOP,
                   DRONE_TURN_RATE, DRONE_LIFETIME, LINKEDIN_SUBSCRIPTIONS,
                   GIFT_SPEED, GIFT_LIFETIME, GIFT_INTERVAL, GIFT_HEAL, SHIELD_SWITCH,
                   KriosText, KriosDrone, KriosGuitar, KriosGift, KriosBruno,
                   phase_for_health)

W, H = 200, 60
TICK = 1 / 30
KRIOS_MENTOR_POS = (W - 34.0, 7.0)
ZHUKOV_OBSTACLE_LABELS = ("Яндекс.Практикум", "Skillbox", "Java Роадмап")
ZHUKOV_INTERVIEW_LABELS = ("Интервьюер", "Рекрутер", "Project Maneger")
ZHUKOV_OBSTACLE_W, ZHUKOV_OBSTACLE_H = 19, 5
ZHUKOV_OBSTACLE_SLOTS = tuple((x, y) for x in (4, 65, 115, 180) for y in (10, 21, 40, 53))
ZHUKOV_OBSTACLE_SPEED = 8.0  # Screen units per second.
ZHUKOV_CRATE_MIN_Y = 10.0
ZHUKOV_BUILDING_MIN_Y = 11.0  # Keep buildings and their labels clear of the HUD.
ZHUKOV_ORBIT_RADIUS = 40.0
ZHUKOV_ORBIT_SPEED = 0.12
ZHUKOV_LEARNING_SECONDS = 1.0
ZHUKOV_BOOST_SECONDS = 3.0
ZHUKOV_BOOST_SPEED = 2.0
ZHUKOV_BOOST_COOLDOWN = 0.25
ZHUKOV_SCENES = {
    "zhukov_drink": (DRINK_SECONDS, "Прибухнуть перед собесом…"),
    "zhukov_return": (RETURN_SECONDS, "Мы напишем вам позже"),
    "zhukov_vu_intro": (VU_INTRO_SECONDS, "I will be back"),
    "zhukov_death": (DEATH_SECONDS, ""),
}

MIN_PLAYERS = 1
PLAYER_MAX_HP = 3
STAMINA_MAX, STAMINA_REGEN = 100.0, 10.0
DASH_COST, DASH_DURATION, DASH_DISTANCE = 50.0, 0.5, 30.0
BOSS_MAX_HP = 300
# Keep snapshot health exact in the browser's Number representation.
MAX_SCALED_BOSS_HP = 2**53 - 1
BRUNO_MAX_HP = 150
BRUNO_W, BRUNO_H = 28, 9
BRUNO_SPEED = 22.0
BRUNO_LASER_COOLDOWN, BRUNO_LASER_DURATION = 5.0, 3.0
# Match the centers of the two O glyphs in the browser's ASCII sprite.
BRUNO_EYES = ((10.5, 2.5), (17.5, 2.5))
LASER_RADIUS = 0.4
BRUNO_INTRO_SECONDS, BRUNO_OUTRO_SECONDS = 4.0, 5.0
BRUNO_INTRO_TEXT = "СЕЙЧАС Я НАПИШУ ЛЕГЕНДУ ПО МТГ."
BRUNO_OUTRO_TEXT = "Кто будет отвечать на мои ВОПРОСЫ??? ААААААА!!!"
TURNSTILE_INTRO_SECONDS = 4.0
TURNSTILE_INTRO_TEXT = "НИКТО НЕ ПРОЙДЁТ ЧЕРЕЗ МОИ ТУРНИКЕТЫ!"
TURNSTILE_ART = ("|-----------|", "|           |", "|           |")
TURNSTILE_W, TURNSTILE_H = 13, 3
TURNSTILE_SPIN = math.tau / 4  # One revolution every four seconds.
TURNSTILE_RADIUS = math.hypot((TURNSTILE_W - 1) / 2, TURNSTILE_H - 1)
ABSORPTION_SECONDS = 4.0
FINAL_INTRO_SECONDS = 4.0
FINAL_INTRO_TEXT = "НАКОНЕЦ-ТО ПРО МЕНЯ НЕ ЗАБЫЛИ"
ATTACK_COOLDOWN = 0.5

MENTOR_ART = tuple(r"""      .-~~~~~-.
    .'  ////// `.
   /  ///////   \
   | /       \  |
   | | -   - |  |
   \ | o   o | /
    \|   L   |/
     \  --- /
      `-._.-'
     ___| |___
   /|| \   / ||\
  / ||  \V/  || \
 |  ||  [8]  ||  |
 |  ||       ||  |
 |  |   IT    |  |
 |  | MENTOR  |  |
 |  \    ___________
  \  \  /  </>     /
   \__\/  HELLO   /
    | /  WORLD!  /
    |/__________/
    |     |    |
    |     |    |
    |_____|____|
     |  | |  |
    _|  | |  |_
   /____| |____\
""".splitlines())
MENTOR_W, MENTOR_H = max(map(len, MENTOR_ART)), len(MENTOR_ART)
MENTOR_BEAM_HIT_INTERVAL = 0.5
MENTOR_MONEY_PARTICLE_SECONDS = 0.65
TORPEDO_TURN_RATE = 0.7  # Radians/second; a fly can evade the gentle homing.
TORPEDO_ART = tuple(r"""   ~      |\   ___________________
 ~   -----| |=|                   `-._
   ~  ----| |=|   T O R P E D O       >
 ~    ----|/   \__________________.-'
""".splitlines())
TORPEDO_NOSE_X = TORPEDO_ART[2].index(">")
TORPEDO_NOSE_Y = 2
TORPEDO_PIXELS = tuple((col - TORPEDO_NOSE_X, (row - TORPEDO_NOSE_Y) * 2, glyph)
                       for row, line in enumerate(TORPEDO_ART)
                       for col, glyph in enumerate(line) if glyph != " ")
TORPEDO_RADIUS = max(math.hypot(x, y) for x, y, _ in TORPEDO_PIXELS)


@lru_cache(maxsize=256)
def _torpedo_geometry(angle: float):
    """Immutable, nose-relative raster and bounds; angles are never quantized."""
    c, s = math.cos(angle), math.sin(angle)
    rotate_glyphs = abs(angle % math.tau) > 1e-9
    line_angles = {"-": 0, "_": 0, "|": math.pi / 2, "/": -math.pi / 4, "\\": math.pi / 4}
    cells = {}
    for dx, dy, glyph in TORPEDO_PIXELS:
        col = math.floor(dx * c - dy * s + .5)
        row = math.floor((dx * s + dy * c) / 2 + .5)
        if glyph in line_angles:
            if rotate_glyphs:
                glyph = ("-", "\\", "|", "/")[round((line_angles[glyph] + angle) / (math.pi / 4)) % 4]
        elif glyph == ">":
            glyph = (">", "v", "<", "^")[round(angle / (math.pi / 2)) % 4]
        cells[col, row] = glyph
    raster = tuple((col, row, glyph) for (col, row), glyph in cells.items())
    bounds = (min(col for col, _, _ in raster), min(row for _, row, _ in raster),
              max(col for col, _, _ in raster), max(row for _, row, _ in raster))
    return raster, bounds


MAN_W, MAN_H = 21, 17
MAN_SPEED = 9.0
MAN_X, MAN_Y = (W - MAN_W) // 2, (H - MAN_H) // 2
MAN_TOP, MAN_BOTTOM = MAN_Y, MAN_Y + MAN_H - 1
MOUTH_X, MOUTH_Y = MAN_X + 10, MAN_Y + 5
MOUTH_CELLS = ((-2, 0), (-1, 0), (0, 0), (1, 0), (2, 0),
               (-1, 1), (0, 1), (1, 1))

ARROW_LEN = 4
ARROW_RAMP_SECONDS = 120.0
ARROW_START_SPEED = 20.0
ARROW_START_GAP = 0.42
# The browser client uses this same order to pick each arrow's drawing.
DIRECTIONS = ((-1, 0), (1, 0), (0, -1), (0, 1), (-1, -1), (1, -1), (-1, 1), (1, 1))
SPAWN_CLEAR_X, SPAWN_CLEAR_Y = 14, 7  # no arrow appears this close to a fly
FLY_W, FLY_H = 7, 4
FLY_ROW_SPANS = ((0, 6), (0, 6), (1, 5), (0, 6))  # visible columns per row
FLY_SPEED_X, FLY_SPEED_Y = 38.0, 19.0

COUNTDOWN_SECONDS = 3.0
SAD_SECONDS = 1.5
GULP_SECONDS = 0.27
OPEN_DISTANCE = 14

# The turnstile phase shortens the pause between tongue attacks.
TONGUE_COOLDOWN = 3.0
TURNSTILE_TONGUE_COOLDOWN = 0.5
TONGUE_WARN = 0.6
TONGUE_LOCK = 0.18          # aim follows the target until this long before the strike
TONGUE_EXTEND = 0.1
TONGUE_HOLD = 0.4           # after landing, the tip chases its target this long
TONGUE_CHASE_SPEED = 42.0   # on-screen units/s; the default fly speed is 38
BRUNO_LASER_SPEED = 36.0
TONGUE_RETRACT = 0.15
TONGUE_SPLASH = ((-1, -1), (0, -1), (1, -1),
                 (-2, 0), (-1, 0), (0, 0), (1, 0), (2, 0),
                 (-1, 1), (0, 1), (1, 1))

LOBBY, COUNTDOWN, PLAYING, ROUND_OVER, MATCH_OVER = (
    "lobby", "countdown", "playing", "round_over", "match_over")
CUTSCENE = "cutscene"


# Single source of encounter IDs, labels, geometry, health and lifecycle hooks.
ENCOUNTERS = {
    "timur": TimurEncounter("Тимур и Bruno", (MAN_W, MAN_H), "boss_hp", "_tick_timur"),
    "mentor": MentorEncounter("IT MENTOR", (MENTOR_W, MENTOR_H), "mentor_hp", "_tick_mentor"),
    "krios": KriosEncounter(KRIOS_NAME, (KRIOS_W, KRIOS_H), "krios_hp", "_tick_krios"),
    "zhukov": ZhukovEncounter("Кирилл Жуков", (ZHUKOV_W, ZHUKOV_H), "zhukov_hp", "_tick_zhukov", finish_without_players=True),
}


@dataclass(frozen=True)
class RoomSettings:
    weak_spot_duration: float = 10
    weak_spot_mark_duration: float = 4
    weak_spot_bonus: float = 50
    ghost_duration: float = 5
    decoy_duration: float = 6
    decoy_blast_radius: float = 18
    last_chance_duration: float = 15
    last_chance_damage_multiplier: float = 5
    last_chance_attack_multiplier: float = 2
    mutation_duration: float = 12
    mutation_angle: float = 25
    mutation_damage_multiplier: float = .5
    rewind_duration: float = 30
    rewind_seconds: float = 3
    rewind_grace: float = 1
    ace_run_duration: float = 2
    ace_run_attack_bonus: float = 40
    ace_boost_duration: float = 4
    ace_boost_cooldown: float = 12
    ace_boost_speed_multiplier: float = 1.6
    ace_boost_dash_cost_multiplier: float = 0.5
    ace_overload_duration: float = 4
    ace_overload_cooldown: float = 35
    ace_overload_attack_multiplier: float = 3
    ace_overload_hit_extension: float = 0.2
    ace_overload_max_duration: float = 8
    armored_chitin_regen: float = 10
    armored_barrier_duration: float = 5
    armored_barrier_cooldown: float = 12
    armored_barrier_radius: float = 10
    armored_barrier_angle: float = 120
    armored_rally_duration: float = 8
    armored_rally_cooldown: float = 35
    armored_rally_radius: float = 25
    queen_brood_max: int = 3
    queen_brood_initial: int = 1
    queen_brood_growth_interval: float = 3
    queen_brood_loss: int = 1
    queen_brood_damage: float = 0.5
    queen_focus_duration: float = 6
    queen_focus_cooldown: float = 12
    queen_focus_damage_multiplier: float = 2
    queen_swarm_duration: float = 30
    queen_swarm_cooldown: float = 40
    queen_swarm_radius: float = 12
    queen_swarm_charges_per_companion: int = 3
    boss_type: str = "waves"
    eye_laser_damage_wave_multiplier: float = 1.2
    fire_damage_wave_multiplier: float = 1.2
    burn_damage_wave_multiplier: float = 1.2
    lightning_damage_wave_multiplier: float = 1.2
    lightning_chain_damage_wave_multiplier: float = 1.2
    cryo_damage_wave_multiplier: float = 1.2
    nuke_damage_wave_multiplier: float = 1.2
    heart_heal_wave_multiplier: float = 1.2
    healing_cloud_heal_wave_multiplier: float = 1.2
    revive_heal_wave_multiplier: float = 1.2
    arrow_damage_wave_multiplier: float = 1.2
    tongue_damage_wave_multiplier: float = 1.2
    mouth_damage_wave_multiplier: float = 1.2
    laser_damage_wave_multiplier: float = 1.2
    turnstile_damage_wave_multiplier: float = 1.2
    mentor_beam_damage_wave_multiplier: float = 1.2
    mentor_torpedo_damage_wave_multiplier: float = 1.2
    mentor_money_damage_wave_multiplier: float = 1.2
    zhukov_book_damage_wave_multiplier: float = 1.2
    zhukov_question_damage_wave_multiplier: float = 1.2
    zhukov_keyboard_damage_wave_multiplier: float = 1.2
    heart_spawn_interval: float = 3.0
    heart_lifetime: float = 3.0
    fire_duration: float = 10.0
    fire_damage: int = 1
    burn_dps: float = 3.0
    burn_duration: float = 3.0
    lightning_duration: float = 10.0
    lightning_dps: float = 10.0
    lightning_chain_damage: int = 2
    lightning_chain_interval: float = .5
    lightning_chain_radius: float = 35.0
    healing_cloud_duration: float = 10.0
    healing_cloud_radius: float = 16.0
    healing_cloud_regen: float = .5
    time_slow_duration: float = 6.0
    time_slow_percent: float = 50.0
    revive_hp: int = 1
    revive_drop_weight: float = .15
    coffee_duration: float = 10.0
    coffee_regen_bonus: float = 100.0
    cryo_duration: float = 10.0
    cryo_dps: float = 3.0
    cryo_slow_percent: float = 90.0
    cryo_slow_duration: float = 2.0
    upgrade_spawn_min: float = 15.0
    upgrade_spawn_max: float = 25.0
    eye_laser_dps: float = 10.0
    eye_laser_duration: float = 10.0
    nuke_damage_percent: float = 20.0
    wave_boss_hp_growth: float = 20.0
    zhukov_hp: int = 300
    zhukov_obstacle_count: int = 3
    zhukov_speed: float = 18.0
    zhukov_book_radius: float = 24.0
    zhukov_book_damage: int = 1
    zhukov_stun_duration: float = .5
    zhukov_book_cooldown: float = 1.5
    zhukov_stage_duration: float = 30.0
    zhukov_heal_percent: float = 20.0
    zhukov_question_interval: float = .8
    zhukov_question_speed: float = 14.0
    zhukov_question_damage: int = 1
    zhukov_ricochet_multiplier: float = 4.0
    zhukov_keyboard_damage: int = 1
    mentor_hp: int = 300
    mentor_money_radius: float = 30.0
    mentor_money_rate: float = 1.0
    mentor_beam_thickness: float = 2.0
    mentor_beam_duration: float = 5.0
    mentor_beam_cooldown: float = 3.0
    mentor_beam_warning: float = 1.0
    mentor_beam_damage: int = 1
    mentor_torpedo_interval: float = 3.0
    mentor_torpedo_speed: float = 36.0
    mentor_torpedo_damage: int = 1
    krios_hp: int = 300
    krios_speed: float = 16.0
    krios_text_interval: float = 1.0
    krios_text_speed: float = 16.0
    krios_text_damage: int = 1
    krios_hair_interval: float = 12.0
    krios_hair_warning: float = 1.0
    krios_hair_duration: float = 2.2
    krios_hair_speed: float = 3.0
    krios_hair_radius: float = 30.0
    krios_hair_damage: int = 1
    krios_drone_interval: float = 6.0
    krios_drone_speed: float = 20.0
    krios_drone_damage: int = 1
    krios_ult_interval: float = 8.0
    krios_ult_count: int = 3
    krios_bruno_interval: float = 12.0
    krios_frenzy_multiplier: float = 4.0
    krios_sword_cooldown: float = 3.0
    krios_sword_range: float = 44.0
    krios_sword_damage: int = 1
    krios_sword_warning: float = .6
    krios_sword_speed: float = .9
    player_hp: int = PLAYER_MAX_HP
    player_speed: float = FLY_SPEED_X
    stamina_max: float = STAMINA_MAX
    stamina_regen: float = STAMINA_REGEN
    dash_cost: float = DASH_COST
    dash_duration: float = DASH_DURATION
    dash_distance: float = DASH_DISTANCE
    attack_cooldown: float = ATTACK_COOLDOWN
    boss_hp: int = BOSS_MAX_HP
    bruno_hp: int = BRUNO_MAX_HP
    bruno_laser_cooldown: float = BRUNO_LASER_COOLDOWN
    bruno_laser_duration: float = BRUNO_LASER_DURATION
    bruno_laser_speed: float = BRUNO_LASER_SPEED
    tongue_chase_speed: float = TONGUE_CHASE_SPEED
    tongue_cooldown: float = TONGUE_COOLDOWN
    turnstile_tongue_cooldown: float = TURNSTILE_TONGUE_COOLDOWN
    laser_damage: int = 1
    arrow_damage: int = 1
    tongue_damage: int = 1
    mouth_damage: int = 1
    arrow_speed_multiplier: float = 2.0
    arrow_spawn_multiplier: float = 2.0
    arrow_ramp_seconds: int = int(ARROW_RAMP_SECONDS)
    turnstile_speed_multiplier: float = 1.0
    turnstile_interval_multiplier: float = 1.0
    turnstile_damage: int = 1

    def updated(self, values: object) -> RoomSettings:
        limits = {
            **{key: (0, 10) for key in WAVE_VALUE_MULTIPLIERS.values()},
            **UPGRADE_LIMITS,
            **CLASS_LIMITS,
            "heart_spawn_interval": (.1, 300),
            "upgrade_spawn_min": (.1, 300), "upgrade_spawn_max": (.1, 300),
            "eye_laser_duration": (.1, 120),
            "eye_laser_dps": (0, 10000), "nuke_damage_percent": (0, 100),
            "wave_boss_hp_growth": (0, 100),
            "zhukov_hp": (1, 10000), "zhukov_obstacle_count": (0, 16), "zhukov_speed": (0, 200),
            "zhukov_book_radius": (1, 80), "zhukov_book_damage": (0, 10000),
            "zhukov_stun_duration": (0, 5), "zhukov_book_cooldown": (.1, 30),
            "zhukov_stage_duration": (1, 300), "zhukov_heal_percent": (0, 100),
            "zhukov_question_interval": (.2, 10), "zhukov_question_speed": (1, 100),
            "zhukov_question_damage": (0, 10000), "zhukov_ricochet_multiplier": (1, 10),
            "zhukov_keyboard_damage": (0, 10000),
            "mentor_hp": (1, 10000),
            "mentor_money_radius": (1, 80), "mentor_money_rate": (0, 10),
            "mentor_beam_thickness": (1, 20),
            "mentor_beam_duration": (0.1, 30),
            "mentor_beam_cooldown": (0, 60),
            "mentor_beam_warning": (0.1, 10),
            "mentor_beam_damage": (0, 10000),
            "mentor_torpedo_interval": (0.1, 60),
            "mentor_torpedo_speed": (1, 200),
            "mentor_torpedo_damage": (0, 10000),
            "krios_hp": (1, 10000),
            "krios_speed": (0, 200),
            "krios_text_interval": (.2, 10),
            "krios_text_speed": (1, 100),
            "krios_text_damage": (0, 10000),
            "krios_hair_interval": (1, 120),
            "krios_hair_warning": (.1, 10),
            "krios_hair_duration": (.1, 30),
            "krios_hair_speed": (.1, 20),
            "krios_hair_radius": (1, 80),
            "krios_hair_damage": (0, 10000),
            "krios_drone_interval": (.1, 60),
            "krios_drone_speed": (1, 200),
            "krios_drone_damage": (0, 10000),
            "krios_ult_interval": (1, 60),
            "krios_ult_count": (1, 20),
            "krios_bruno_interval": (1, 120),
            "krios_frenzy_multiplier": (1, 10),
            "krios_sword_cooldown": (.1, 30),
            "krios_sword_range": (1, 120),
            "krios_sword_damage": (0, 10000),
            "krios_sword_warning": (.1, 5),
            "krios_sword_speed": (.1, 5),
            "player_hp": (1, 10000),
            "player_speed": (1, 200),
            "stamina_max": (1, 10000),
            "stamina_regen": (0, 10000),
            "dash_cost": (0, 10000),
            "dash_duration": (0.05, 5.0),
            "dash_distance": (1, 200),
            "attack_cooldown": (0.1, 10.0),
            "boss_hp": (1, 10000),
            "bruno_hp": (1, 10000),
            "bruno_laser_cooldown": (0, 60),
            "bruno_laser_duration": (0.5, 30),
            "bruno_laser_speed": (0, 200),
            "tongue_chase_speed": (0, 200),
            "tongue_cooldown": (0, 60),
            "turnstile_tongue_cooldown": (0, 60),
            "laser_damage": (0, 10000),
            "arrow_damage": (0, 10000),
            "tongue_damage": (0, 10000),
            "mouth_damage": (0, 10000),
            "arrow_speed_multiplier": (1.0, 10.0),
            "arrow_spawn_multiplier": (1.0, 10.0),
            "arrow_ramp_seconds": (1, 3600),
            "turnstile_speed_multiplier": (0.1, 10.0),
            "turnstile_interval_multiplier": (0.1, 10.0),
            "turnstile_damage": (0, 10000),
        }
        if not isinstance(values, dict) or not values or values.keys() - (limits.keys() | {"boss_type"}):
            raise ValueError("Invalid settings")
        cleaned = {}
        for key, value in values.items():
            if key == "boss_type":
                if not isinstance(value, str) or value not in ("waves", *ENCOUNTERS):
                    raise ValueError("Unknown boss")
                cleaned[key] = value
                continue
            low, high = limits[key]
            if type(value) not in (int, float) or not math.isfinite(value) or not low <= value <= high:
                raise ValueError("Setting outside allowed range")
            if key in CLASS_INTEGER_FIELDS or key in ("fire_damage", "lightning_chain_damage", "revive_hp",
                       "zhukov_hp", "zhukov_obstacle_count", "zhukov_book_damage", "zhukov_question_damage", "zhukov_keyboard_damage",
                       "mentor_hp", "mentor_beam_damage", "mentor_torpedo_damage",
                       "krios_hp", "krios_text_damage", "krios_hair_damage",
                       "krios_drone_damage", "krios_ult_count", "krios_sword_damage",
                       "player_hp", "boss_hp", "bruno_hp", "arrow_damage",
                       "tongue_damage", "mouth_damage", "laser_damage", "turnstile_damage", "arrow_ramp_seconds"):
                if value != int(value):
                    raise ValueError("Setting must be an integer")
                value = int(value)
            cleaned[key] = value
        result = replace(self, **cleaned)
        if result.upgrade_spawn_min > result.upgrade_spawn_max:
            raise ValueError("Minimum drop interval exceeds maximum")
        if result.queen_brood_initial > result.queen_brood_max:
            raise ValueError("Initial brood exceeds maximum")
        if result.ace_overload_duration > result.ace_overload_max_duration:
            raise ValueError("Overload duration exceeds its extension cap")
        return result


def move_fly(x: float, y: float, dx: int, dy: int, dt: float,
             speed: float = FLY_SPEED_X) -> tuple[float, float]:
    """Move freely through the arena, clamping only at its edges."""
    new_x = max(0.0, min(W - FLY_W, x + dx * speed * dt))
    new_y = max(0.0, min(H - FLY_H, y + dy * speed / 2 * dt))
    return new_x, new_y


def chase_point(position: tuple[float, float], target: tuple[float, float],
                speed: float, dt: float) -> tuple[float, float]:
    """Follow a point at a capped speed in screen units, without overshooting."""
    x, y = position
    dx, dy = target[0] - x, target[1] - y
    distance = math.hypot(dx, dy * 2)
    step = speed * dt
    if distance <= step:
        return float(target[0]), float(target[1])
    return x + dx / distance * step, y + dy / distance * step


def laser_endpoint(eye: tuple[float, float], aim: tuple[float, float]) -> tuple[float, float]:
    """Extend the forward ray through its aim point to the arena boundary."""
    x, y = eye
    dx, dy = aim[0] - x, aim[1] - y
    if abs(dx) < 1e-12 and abs(dy) < 1e-12:
        dx, dy = 0.0, 1.0
    distances = []
    if abs(dx) >= 1e-12:
        distances.append(((W if dx > 0 else 0) - x) / dx)
    if abs(dy) >= 1e-12:
        distances.append(((H if dy > 0 else 0) - y) / dy)
    distance = min(distances)
    return max(0.0, min(W, x + dx * distance)), max(0.0, min(H, y + dy * distance))


@dataclass
class Player:
    id: int
    name: str
    color: int
    token: str
    connected: bool = True
    x: float = 0.0
    y: float = 0.0
    dx: int = 0
    dy: int = 0
    alive: bool = False
    next_attack_at: float = 0.0
    hp: float = PLAYER_MAX_HP
    max_hp: int = PLAYER_MAX_HP
    hit_until: float = 0.0
    in_mouth: bool = False
    stamina: float = STAMINA_MAX
    max_stamina: float = STAMINA_MAX
    dash_remaining: float = 0.0
    dash_vx: float = 0.0
    dash_vy: float = 0.0
    stunned_until: float = 0.0
    learning_until: float = 0.0
    learning_building: int | None = None
    learning_contacts: set[int] = field(default_factory=set)
    effects: dict[str, Effect] = field(default_factory=dict)
    fire_until: float = 0.0
    fire_aim: tuple[float, float] = (0.0, 0.0)
    damage_dealt: float = 0
    survival_time: float = 0.0
    participated: bool = False
    class_id: str = "ace"
    skills: ClassState = field(default_factory=ClassState)
    bonuses: dict[str, int] = field(default_factory=dict)
    reward_offers: dict[str, list[str]] = field(default_factory=dict)
    reward_choices: dict[str, str] = field(default_factory=dict)
    _settings_cache: PlayerSettings | None = field(default=None, init=False, repr=False, compare=False)
    rewind_history: list[tuple[float, float, float, float]] = field(default_factory=list)
    rewind_until: float = 0
    rewind_count: int = 0

    def touches(self, col: int, row: int) -> bool:
        r = row - int(self.y)
        if not 0 <= r < FLY_H:
            return False
        start, end = FLY_ROW_SPANS[r]
        return int(self.x) + start <= col <= int(self.x) + end

    @property
    def center(self) -> tuple[int, int]:
        return int(self.x) + FLY_W // 2, int(self.y) + FLY_H // 2


@dataclass
class Ball:
    x: float
    y: float
    vx: float
    vy: float
    color: int
    owner_id: int | None = None
    kind: str = "normal"
    damage: float = 1
    overload: bool = False
    mutated: bool = False
    ignore_target: str | None = None
    power: float = 1.0


@dataclass
class Torpedo:
    x: float
    y: float
    angle: float
    target_id: int | None = None

    def cells(self, x: float | None = None, y: float | None = None,
              angle: float | None = None) -> list[tuple[int, int, str]]:
        x, y = (self.x if x is None else x), (self.y if y is None else y)
        angle = self.angle if angle is None else angle
        col, row = math.floor(x), math.floor(y)
        return [(col + dx, row + dy, glyph) for dx, dy, glyph in _torpedo_geometry(angle)[0]]


def segment_polygon_hit(x: float, y: float, end_x: float, end_y: float,
                        vertices: tuple[tuple[float, float], ...]) -> float | None:
    """First contact along a segment with a convex, counterclockwise polygon."""
    enter, leave = 0.0, 1.0
    for (ax, ay), (bx, by) in zip(vertices, vertices[1:] + vertices[:1]):
        ex, ey = bx - ax, by - ay
        offset = ex * (y - ay) - ey * (x - ax)
        rate = ex * (end_y - y) - ey * (end_x - x)
        if abs(rate) < 1e-12:
            if offset < 0:
                return None
            continue
        crossing = -offset / rate
        if rate > 0:
            enter = max(enter, crossing)
        else:
            leave = min(leave, crossing)
        if enter > leave:
            return None
    return enter


def move_solid_rect(x, y, width, height, dx, dy, blockers):
    """Sweep a rectangle axis by axis, sliding along solids and arena edges.

    Blockers contain (x, y, width, height, tag); returned tags identify actual
    contacts, including a contact exactly at the end of the path.
    """
    contacts = set()
    nx = max(0.0, min(W - width, x + dx))
    for bx, by, bw, bh, tag in blockers:
        if y < by + bh - 1e-9 and y + height > by + 1e-9:
            if dx > 0 and x + width <= bx + 1e-9 and nx + width >= bx - 1e-9:
                boundary = bx - width
                if boundary < nx - 1e-9:
                    contacts.clear()
                if boundary <= nx + 1e-9:
                    nx = min(nx, boundary)
                    contacts.add(tag)
            elif dx < 0 and x >= bx + bw - 1e-9 and nx <= bx + bw + 1e-9:
                boundary = bx + bw
                if boundary > nx + 1e-9:
                    contacts.clear()
                if boundary >= nx - 1e-9:
                    nx = max(nx, boundary)
                    contacts.add(tag)
    ny = max(0.0, min(H - height, y + dy))
    y_contacts = set()
    for bx, by, bw, bh, tag in blockers:
        if nx < bx + bw - 1e-9 and nx + width > bx + 1e-9:
            if dy > 0 and y + height <= by + 1e-9 and ny + height >= by - 1e-9:
                boundary = by - height
                if boundary < ny - 1e-9:
                    y_contacts.clear()
                if boundary <= ny + 1e-9:
                    ny = min(ny, boundary)
                    y_contacts.add(tag)
            elif dy < 0 and y >= by + bh - 1e-9 and ny <= by + bh + 1e-9:
                boundary = by + bh
                if boundary > ny + 1e-9:
                    y_contacts.clear()
                if boundary >= ny - 1e-9:
                    ny = max(ny, boundary)
                    y_contacts.add(tag)
    return nx, ny, contacts | y_contacts


def solid_rects_touch(a, b):
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    return (ax <= bx + bw + 1e-7 and ax + aw >= bx - 1e-7 and
            ay <= by + bh + 1e-7 and ay + ah >= by - 1e-7)


@dataclass
class Arrow:
    x: float      # position of the arrow's tip
    y: float
    speed: float  # columns per second
    dx: int = -1
    dy: int = 0
    homing: bool = False  # Тимур has it and it is curving into his mouth
    hit_players: set[int] = field(default_factory=set)

    @property
    def velocity(self) -> tuple[float, float]:
        # Rows are about twice as tall as columns are wide. Measuring length on
        # screen keeps every direction equally fast, and moving dx:dy in cells
        # keeps diagonal arrows travelling along the line they are drawn on.
        length = math.hypot(self.dx, self.dy * 2) or 1.0
        return self.speed * self.dx / length, self.speed * self.dy / length

    def cells(self, x: float, y: float) -> list[tuple[int, int]]:
        return [(math.floor(x) - i * self.dx, math.floor(y) - i * self.dy)
                for i in range(ARROW_LEN)]

    @staticmethod
    def in_catch_zone(x: float, y: float, man_x: float = MAN_X,
                      man_y: float = MAN_Y) -> bool:
        return man_x <= x < man_x + MAN_W and man_y <= y < man_y + MAN_H

    def approaching_man(self, man_x: float, man_y: float) -> bool:
        if self.homing:
            return True
        vx, vy = self.velocity
        return any(self.in_catch_zone(self.x + vx / self.speed * k,
                                      self.y + vy / self.speed * k, man_x, man_y)
                   for k in range(OPEN_DISTANCE + 1))

    @property
    def off_screen(self) -> bool:
        tail_x = self.x - (ARROW_LEN - 1) * self.dx
        tail_y = self.y - (ARROW_LEN - 1) * self.dy
        return ((self.dx < 0 and tail_x < 0) or (self.dx > 0 and tail_x >= W) or
                (self.dy < 0 and tail_y < 0) or (self.dy > 0 and tail_y >= H))


@lru_cache(maxsize=1024)
def _turnstile_geometry(angle: float) -> tuple[tuple[int, int], ...]:
    """Immutable, origin-relative raster. Keep exact angles and the client rounding."""
    c, s = math.cos(angle), math.sin(angle)
    points = []
    for col, row in ((0, 0), (12, 0), (0, 2), (12, 2)):
        rx, ry = col - 6, (row - 1) * 2
        points.append((6 + rx * c - ry * s, 1 + (rx * s + ry * c) / 2))
    cells = set()
    for start, end in ((0, 1), (0, 2), (1, 3)):
        ax, ay = points[start]
        bx, by = points[end]
        steps = max(1, math.ceil(max(abs(bx - ax), abs(by - ay)) * 2))
        for i in range(steps + 1):
            cells.add((math.floor(ax + (bx - ax) * i / steps + .5),
                       math.floor(ay + (by - ay) * i / steps + .5)))
    return tuple(sorted(cells))


def bounds_overlap(first, second) -> bool:
    return (first[0] <= second[2] and first[2] >= second[0] and
            first[1] <= second[3] and first[3] >= second[1])


@dataclass
class Turnstile:
    x: float  # Top-left corner of the upright ASCII frame.
    y: float
    speed: float
    dx: int = -1
    dy: int = 0
    hit_players: set[int] = field(default_factory=set)
    angle: float = 0.0

    @property
    def velocity(self) -> tuple[float, float]:
        length = math.hypot(self.dx, self.dy * 2) or 1.0
        return self.speed * self.dx / length, self.speed * self.dy / length

    def cells(self, x: float, y: float, angle: float | None = None) -> list[tuple[int, int]]:
        angle = self.angle if angle is None else angle
        col, row = math.floor(x), math.floor(y)
        return [(col + dx, row + dy) for dx, dy in _turnstile_geometry(angle)]

    @property
    def off_screen(self) -> bool:
        cx, cy = self.x + 6, self.y + 1
        # Keep the full rotation envelope until it has left the arena.
        return ((self.dx < 0 and cx + TURNSTILE_RADIUS + 1 <= 0) or
                (self.dx > 0 and cx - TURNSTILE_RADIUS - 1 >= W) or
                (self.dy < 0 and cy + TURNSTILE_RADIUS / 2 + 1 <= 0) or
                (self.dy > 0 and cy - TURNSTILE_RADIUS / 2 - 1 >= H))


class Game(FlyClassRules, ProgressionRules):
    def __init__(self, rng: random.Random | None = None):
        self.rng = rng or random.Random()
        self._simulating_combat = False
        self.players: dict[int, Player] = {}
        self.next_id = 1
        self.host_id: int | None = None
        self.phase = LOBBY
        self.timer = 0.0
        self.round = 0
        self.wave = 0
        self.waves_cleared = 0
        self.match_results: dict | None = None
        self.rotation = WaveRotation()
        self.message = ""
        self.feed = ""
        self.feed_timer = 0.0
        self.man_speed = MAN_SPEED
        self.settings = RoomSettings()
        self._clear_arena()

    def _clear_arena(self, boss_type: str | None = None, *, reset_music: bool = True) -> None:
        self.pickups = PickupSystem(self)
        for player in self.players.values():
            player.effects.clear()
            player.rewind_history.clear()
            player.rewind_until = 0
            player.fire_until = 0.0
            player.learning_until = 0.0
            player.learning_building = None
            player.learning_contacts.clear()
            player.skills = self._new_class_state(player=player)
        self.boss_type = boss_type or (next(iter(ENCOUNTERS)) if self.settings.boss_type == "waves"
                                       else self.settings.boss_type)
        self.zhukov_obstacles = []
        self._previous_obstacles = []
        self._dash_ended_at = {}
        self.zhukov_boost_until = 0.0
        self.zhukov_contacts: set[int] = set()
        self._zhukov_step_contacts: set[int] = set()
        self.zhukov_waypoint: tuple[float, float] | None = None
        self.questions: list[TheoryQuestion] = []
        self.flying_keyboards: list[FlyingKeyboard] = []
        self.coconuts: list[Coconut] = []
        self.coconut_effects = []
        self.zhukov_coconut_timer = .3
        self.zhukov_vu_goal: tuple[float, float] | None = None
        self.zhukov_state = "preparation"
        self.zhukov_stage_timer = self.settings.zhukov_stage_duration
        self.zhukov_question_timer = .4
        self.zhukov_blush = 0.0
        self.zhukov_book_timer = 0.0
        self.zhukov_book_cooldown = 0.0
        self.zhukov_book_target: int | None = None
        self.zhukov_book_spot = (W / 2, H / 2)
        self.zhukov_heal_from = 0
        self.zhukov_heal_amount = 0
        self.zhukov_dead = False
        self.zhukov_book_flash = 0.0
        self.zhukov_book_struck = False
        self.torpedoes: list[Torpedo] = []
        self.mentor_beam_state = "cooldown"
        self.mentor_beam_timer = 0.0
        self.mentor_beam_axis = "horizontal"
        self.mentor_beam_next_hit: dict[int, float] = {}
        self.mentor_money_charge: dict[int, float] = {}
        self.mentor_money_particles: list[tuple[float, float, float]] = []
        self.mentor_torpedo_timer = self.settings.mentor_torpedo_interval
        self.mentor_bursts = 0
        self.krios_phase = 1
        self.krios_chocolate = False
        self.krios_texts: list[KriosText] = []
        self.krios_drones: list[KriosDrone] = []
        self.krios_guitars: list[KriosGuitar] = []
        self.krios_gifts: list[KriosGift] = []
        self.krios_gift_timer = GIFT_INTERVAL
        self.krios_flash_kind = ""
        self.krios_flash_until = 0.0
        self.krios_guitar_state = "idle"
        self.krios_guitar_timer = 0.0
        self.krios_guitar_angle = 0.0
        self.krios_guitar_start_angle = 0.0
        self.krios_guitar_target_angle = 0.0
        self.krios_guitar_target: int | None = None
        self.krios_guitar_hit_players: set[int] = set()
        self.krios_guitar_queue: list[int] = []
        self.krios_shield_side = "right"
        self.krios_shield_timer = SHIELD_SWITCH
        self.krios_shield_hit = 0.0
        self.krios_brunos: list[KriosBruno] = []
        self.krios_explosions: list[dict] = []
        self.krios_ult_state = "idle"
        self.krios_ult_timer = 0.0
        self.krios_ult_kind = "guitars"
        self.krios_hair_state = "idle"
        self.krios_hair_timer = 0.0
        self.krios_hair_angle = 0.0
        self.krios_hair_next_hit: dict[int, float] = {}
        self.krios_text_timer = 0.0
        self.krios_sword_state = "idle"
        self.krios_sword_timer = 0.0
        self.krios_sword_cooldown = 0.0
        self.krios_sword_angle = 0.0
        self.krios_sword_start_angle = 0.0
        self.krios_sword_mode = "slash"
        self.krios_sword_spin_direction = 1
        self.krios_sword_target: int | None = None
        self.krios_sword_hit_players: set[int] = set()
        self.krios_jump_timer = 0.0
        self.krios_jump_remaining = 0.0
        self.krios_jump_duration = JUMP_TIME
        self.krios_jump_from = (0.0, 0.0)
        self.krios_jump_to = (0.0, 0.0)
        self.krios_bruno_timer = 0.0
        self.krios_bruno_fired = False
        self.bruno_flyby = False
        self.arrows: list[Arrow] = []
        self.turnstiles: list[Turnstile] = []
        self.turnstiles_active = False
        self.final_phase = False
        self.absorption_origins: list[tuple[Turnstile, float, float, float]] = []
        self.balls: list[Ball] = []
        self.boss_hp = self.boss_max_hp = self.base_boss_hp
        self.boss_hit = 0.0
        self.bruno_hp = self.bruno_max_hp = self.settings.bruno_hp
        self.bruno_active = False
        self.bruno_summoned = False
        self.bruno_x, self.bruno_y = (W - BRUNO_W) / 2, 9.0
        self.bruno_direction = 1
        self.bruno_hit = 0.0
        self.bruno_laser_firing = False
        self.bruno_laser_warning = 0.0
        self.bruno_laser_target: int | None = None
        self.bruno_laser_aim = (W / 2, float(H))
        self.bruno_laser_elapsed = 0.0
        self.bruno_laser_cooldown = 0.0
        self.bruno_laser_hit_players: set[int] = set()
        self.scene = ""
        width, height = self.boss_size
        self.man_x, self.man_y = float((W - width) // 2), float((H - height) // 2)
        self.man_moving = False
        self.walk_distance = 0.0
        self.elapsed = 0.0
        if reset_music:
            self.music_elapsed = 0.0
            self.music_seed = secrets.token_hex(8)
        self.spawn_timer = 0.4
        self.gulp = 0.0
        self.sad = 0.0
        self.tongue_state = "idle"
        self.tongue_timer = self._tongue_wait()
        self.tongue_spot = (MOUTH_X, MOUTH_Y)
        self.tongue_tip = (MOUTH_X, MOUTH_Y)
        self.tongue_pos = (float(MOUTH_X), float(MOUTH_Y))
        self.tongue_target: int | None = None
        self.tongue_hit_players: set[int] = set()
        self.encounter.reset(self)

    # ---- players -----------------------------------------------------

    @property
    def encounter(self) -> Encounter:
        return ENCOUNTERS[self.boss_type]

    @property
    def boss_size(self) -> tuple[int, int]:
        return self.encounter.size

    @property
    def base_boss_hp(self) -> int:
        return getattr(self.settings, self.encounter.hp_setting)

    @property
    def mouth(self) -> tuple[int, int]:
        return round(self.man_x + 10), round(self.man_y + 5)

    def add_player(self, name: str) -> Player:
        used = {p.color for p in self.players.values()}
        color = next(i for i in count() if i not in used)
        player = Player(self.next_id, self._unique_name(name), color,
                        secrets.token_urlsafe(18), hp=self.settings.player_hp,
                        max_hp=self.settings.player_hp, stamina=self.settings.stamina_max,
                        max_stamina=self.settings.stamina_max)
        player.skills = self._new_class_state(self.elapsed)
        self.next_id += 1
        self.players[player.id] = player
        if self.host_id is None:
            self.host_id = player.id
        return player

    def _unique_name(self, name: str) -> str:
        names = {p.name for p in self.players.values()}
        if name not in names:
            return name
        for n in count(2):
            suffix = f" {n}"
            candidate = f"{name[:12 - len(suffix)]}{suffix}"
            if candidate not in names:
                return candidate

    def reconnect(self, token: str) -> Player | None:
        for p in self.players.values():
            if secrets.compare_digest(p.token, token):
                p.connected = True
                if self.host_id is None:
                    self.host_id = p.id
                return p
        return None

    def disconnect(self, pid: int) -> None:
        p = self.players.get(pid)
        if p is None:
            return
        p.connected = False
        p.dx = p.dy = 0
        if self.phase in (COUNTDOWN, PLAYING, CUTSCENE) and p.alive:
            self._eliminate(p, f"{p.name} left")
        if self.phase == LOBBY:
            del self.players[pid]
        if self.host_id == pid:
            self.host_id = next(
                (q.id for q in self.players.values() if q.connected), None)
        self._resume_after_rewards()

    def set_input(self, pid: int, dx: int, dy: int) -> None:
        p = self.players.get(pid)
        if p is not None and self.phase not in (CUTSCENE, UPGRADING):
            p.dx, p.dy = dx, dy

    def attack(self, pid: int, target_x: object = None, target_y: object = None) -> bool:
        p = self.players.get(pid)
        if p and self._weapon_kind(p) in BEAM_WEAPONS:
            return self.set_fire(pid, True, target_x, target_y)
        if (self.phase != PLAYING or (self.boss_hp <= 0 and not self.bruno_active) or p is None or
                not p.alive or not p.connected or self.elapsed < p.stunned_until or self.elapsed + 1e-9 < p.next_attack_at):
            return False
        if any(isinstance(value, bool) or not isinstance(value, (int, float)) or
               not 0 <= value <= limit
               for value, limit in ((target_x, W), (target_y, H))):
            return False
        x, y = p.center
        to_x, to_y = target_x - x, target_y - y
        distance = math.hypot(to_x, to_y * 2)
        if distance <= 1e-9:
            return False
        kind = self._weapon_kind(p)
        stats = self._player_settings(p)
        damage = self.scaled_setting("fire_damage") if kind == "fire" else stats.normal_damage
        self.class_aim(pid, target_x, target_y)
        origins = [((x, y), 1.0)]
        if not self._queen_defending(p):
            origins.extend((position, self._brood_power(p)) for position in self._brood_positions(p))
        for (sx, sy), power in origins:
            self.balls.append(Ball(float(sx), float(sy), stats.ball_speed * to_x / distance,
                                   stats.ball_speed * to_y / distance, p.color, p.id, kind,
                                   damage * power, p.class_id == "ace" and p.skills.e_until > self.elapsed,
                                   power=power))
        p.next_attack_at = self.elapsed + self._class_attack_cooldown(p)
        return True

    def _has_effect(self, player: Player, kind: str, at: float | None = None) -> bool:
        effect = player.effects.get(kind)
        return effect is not None and effect.expires_at > (self.elapsed if at is None else at) + 1e-9

    def _protection_time(self):
        return self._step_started_at if self._simulating_combat else self.elapsed

    def _ghost_active(self, player):
        return self._has_effect(player, "ghost", self._protection_time())

    def _brood_power(self, player, at=None):
        at = self.elapsed if at is None else at
        return self.settings.queen_brood_damage * (
            self.settings.queen_focus_damage_multiplier if player.skills.q_until > at + 1e-9 else 1)

    def _mark_boss(self, player, target):
        if self._has_effect(player, "weak_spot") and target in self._vulnerable_bosses():
            self.pickups.marks[target] = self.elapsed + self.settings.weak_spot_mark_duration

    def _last_chance_power(self, player):
        if not player or not player.alive or not self._has_effect(player, "last_chance"):
            return 1
        if player.hp <= 1:
            return self.settings.last_chance_damage_multiplier
        missing = min(1, max(0, (player.max_hp - player.hp) / max(1, player.max_hp - 1)))
        return 1 + missing * (self.settings.last_chance_damage_multiplier - 1)

    def _attack_targets(self):
        lures = [d for d in self.pickups.decoys if d.expires_at > self.elapsed + 1e-9
                 and self.players[d.owner_id].alive and self.players[d.owner_id].connected]
        return lures or self.alive()

    def _attack_target(self, pid):
        lures = [d for d in self._attack_targets() if d.id < 0]
        direct = next((d for d in lures if d.id == pid), None)
        if direct:
            return direct
        player = self.players.get(pid)
        if player and player.alive and player.connected:
            return next((d for d in lures if d.owner_id == pid), lures[0] if lures else player)
        return None

    def _explode_decoy(self, decoy):
        x, y = decoy.center
        radius = self.settings.decoy_blast_radius
        for collection in (self.arrows, self.questions, self.torpedoes, self.krios_texts,
                           self.krios_drones, self.krios_guitars, self.krios_gifts, self.flying_keyboards):
            for projectile in list(collection):
                cells = projectile.cells(projectile.x, projectile.y) if isinstance(projectile, Arrow) else projectile.cells()
                if any(math.hypot(c[0] + .5 - x, (c[1] + .5 - y) * 2) <= radius for c in cells):
                    collection.remove(projectile)
        self.pickups.decoy_blasts.append({"x": x, "y": y, "radius": radius, "until": self.elapsed + .5})

    def _split_shot(self, player, target, x, y, vx, vy, damage, kind="normal", power=1):
        if not player or not self._has_effect(player, "mutation") or target not in self._vulnerable_bosses():
            return []
        heading = math.atan2(vy * 2, vx)
        speed = self._player_settings(player).ball_speed
        return [Ball(x, y, math.cos(heading + sign * math.radians(self.settings.mutation_angle)) * speed,
                     math.sin(heading + sign * math.radians(self.settings.mutation_angle)) * speed / 2,
                     player.color, player.id, kind, damage * self.settings.mutation_damage_multiplier,
                     mutated=True, ignore_target=target, power=power * self.settings.mutation_damage_multiplier)
                for sign in (-1, 1)]

    def _mutate_beam(self, player, effect, target):
        key = "mutation_" + target
        if not self._has_effect(player, "mutation") or effect.credit.get(key, 0) > self.elapsed + 1e-9:
            return
        effect.credit[key] = self.elapsed + .5
        for rays, power in self._weapon_ray_groups(player):
            for start, end, hit in rays:
                if hit == target:
                    self.balls.extend(self._split_shot(player, target, *end, end[0] - start[0], end[1] - start[1],
                                                      power / len(rays)))

    def _record_rewind(self, player):
        if not self._has_effect(player, "rewind"):
            player.rewind_history.clear()
            return
        history = player.rewind_history
        history.append((self.elapsed, player.x, player.y, player.hp))
        cutoff = self.elapsed - self.settings.rewind_seconds
        while len(history) > 1 and history[1][0] <= cutoff:
            history.pop(0)

    def _try_rewind(self, player):
        if not self._has_effect(player, "rewind", self._protection_time()) or not player.rewind_history:
            return False
        history = player.rewind_history
        cutoff = self.elapsed - self.settings.rewind_seconds
        old = next((entry for entry in reversed(history) if entry[0] <= cutoff), history[0])
        points = [(entry[1], entry[2]) for entry in history[::max(1, len(history) // 12)]]
        self.pickups.rewind_trails.append({"points": points, "color": player.color, "until": self.elapsed + .8})
        _, player.x, player.y, hp = old
        player.hp = min(player.max_hp, max(.000001, hp))
        player.effects.pop("rewind", None)
        player.rewind_history.clear()
        player.rewind_until = self.elapsed + self.settings.rewind_grace
        player.rewind_count += 1
        player.dash_remaining = player.dash_vx = player.dash_vy = player.stunned_until = 0
        player.learning_until = 0
        player.learning_building = None
        player.learning_contacts.clear()
        player.in_mouth = False
        getattr(self, "_previous_flies", {})[player.id] = (player.x, player.y)
        self._post(f"{player.name}: 📼 Перемотка!")
        return True

    def wave_value(self, base: float, source: str) -> float:
        """Grow from the original value once, retaining fractional health to 6 decimals."""
        exponent = max(0, self.wave - 1) if self.settings.boss_type == "waves" else 0
        if base <= 0:
            return 0
        multiplier = getattr(self.settings, WAVE_VALUE_MULTIPLIERS[source])
        if exponent == 0 or multiplier == 1:
            return base
        if multiplier == 0:
            return 0
        logarithm = math.log(multiplier)
        if logarithm > 0 and exponent >= math.log(MAX_SCALED_BOSS_HP / base) / logarithm:
            return MAX_SCALED_BOSS_HP
        if logarithm < 0 and exponent >= math.log(.0000005 / base) / logarithm:
            return 0
        return min(MAX_SCALED_BOSS_HP, round(base * multiplier ** exponent, 6))

    def scaled_setting(self, source: str) -> float:
        return self.wave_value(getattr(self.settings, source), source)

    def _weapon_kind(self, player: Player, at: float | None = None) -> str:
        at = self.elapsed if at is None else at
        return next((kind for kind in WEAPON_UPGRADES if player.effects.get(kind) and
                     player.effects[kind].expires_at > at + 1e-9), "normal")

    def _beam_firing(self, player: Player, at: float | None = None) -> bool:
        at = self.elapsed if at is None else at
        return (self.phase == PLAYING and player.alive and player.connected and
                self._weapon_kind(player, at) in BEAM_WEAPONS and player.fire_until > at + 1e-9 and
                player.stunned_until <= at + 1e-9)

    def _companion_positions(self, player: Player, position=None, at=None):
        return self._brood_positions(player, position, at)

    def _world_slow(self) -> float:
        at = getattr(self, "_step_started_at", self.elapsed)
        return 1 - self.settings.time_slow_percent / 100 if self.pickups.slow_until > at + 1e-9 else 1.0

    def _boss_slow(self, target="boss") -> float:
        at = getattr(self, "_step_started_at", self.elapsed)
        cold = 1 - self.settings.cryo_slow_percent / 100 if self.pickups.frozen.get(target, 0) > at + 1e-9 else 1.0
        return min(self._world_slow(), cold)

    def set_fire(self, pid: int, active: object, x: object = None, y: object = None) -> bool:
        player = self.players.get(pid)
        if player is None or type(active) is not bool:
            return False
        if not active:
            player.fire_until = 0.0
            return True
        if (self.phase != PLAYING or not player.alive or not player.connected or
                self.elapsed + 1e-9 < player.stunned_until or self._weapon_kind(player) not in BEAM_WEAPONS):
            return False
        if any(type(value) not in (int, float) or not 0 <= value <= limit
               for value, limit in ((x, W), (y, H))):
            return False
        if math.hypot(x - player.center[0], (y - player.center[1]) * 2) <= 1e-9:
            return False
        player.fire_aim = (x, y)
        self.class_aim(pid, x, y)
        player.fire_until = self.elapsed + FIRE_LEASE
        return True

    def connected(self) -> list[Player]:
        return [p for p in self.players.values() if p.connected]

    def dash(self, pid: int) -> bool:
        p = self.players.get(pid)
        if (self.phase != PLAYING or p is None or not p.alive or not p.connected or
                self.elapsed < p.stunned_until or self.elapsed < p.learning_until or
                p.dash_remaining > 0 or p.stamina + 1e-9 < self._class_dash_cost(p)):
            return False
        dx, dy = (p.dx, p.dy) if p.dx or p.dy else (0, -1)
        length = math.hypot(dx, dy)
        speed = self.settings.dash_distance / self.settings.dash_duration
        p.dash_vx = speed * dx / length
        p.dash_vy = speed * dy / length / 2  # Rows are twice as tall as columns.
        p.stamina = max(0.0, p.stamina - self._class_dash_cost(p))
        p.dash_remaining = self.settings.dash_duration
        return True

    def alive(self) -> list[Player]:
        return [p for p in self.players.values() if p.alive]

    # ---- match flow --------------------------------------------------

    def update_settings(self, pid: int, values: object) -> str | None:
        player = self.players.get(pid)
        if pid != self.host_id or player is None or not player.connected:
            return "host_only"
        if self.phase not in (LOBBY, ROUND_OVER, MATCH_OVER):
            return "in_progress"
        try:
            settings = self.settings.updated(values)
        except ValueError:
            return "invalid"
        self.settings = settings
        for p in self.players.values():
            p.skills = self._new_class_state(self.elapsed)
        if self.phase == LOBBY:
            if self.boss_type != settings.boss_type:
                self._clear_arena()
            self.boss_hp = self.boss_max_hp = self.base_boss_hp
            self.bruno_hp = self.bruno_max_hp = settings.bruno_hp
            for p in self.players.values():
                p.max_hp = settings.player_hp
                p.max_stamina = settings.stamina_max
                p.stamina = min(p.stamina, p.max_stamina)
                p.hp = p.max_hp
                p.stamina = p.max_stamina
        return None

    def start(self, pid: int) -> bool:
        if pid != self.host_id or self.phase not in (LOBBY, ROUND_OVER, MATCH_OVER):
            return False
        for p in [p for p in self.players.values() if not p.connected]:
            del self.players[p.id]
        if len(self.players) < MIN_PLAYERS:
            return False
        if self.phase != ROUND_OVER:
            self.round = 0
        self._begin_round()
        return True

    def _begin_round(self) -> None:
        self.round += 1
        self.match_results = None
        for player in self.players.values():
            player.damage_dealt = 0
            player.survival_time = 0.0
            player.participated = False
            player.bonuses.clear()
            player.reward_offers.clear()
            player.reward_choices.clear()
        self.wave = self.waves_cleared = 0
        self.rotation = WaveRotation()
        self._begin_wave(new_match=True)

    def _begin_wave(self, *, new_match: bool = False) -> None:
        self.wave += 1
        boss_type = (self.rotation.next(self.rng, ENCOUNTERS) if self.settings.boss_type == "waves"
                     else self.settings.boss_type)
        self._clear_arena(boss_type, reset_music=new_match)
        racers = self.connected()
        # Freeze health for this wave, including both final-phase revivals.
        self.boss_hp = self.boss_max_hp = self._wave_boss_hp(self.base_boss_hp, len(racers))
        self.bruno_hp = self.bruno_max_hp = self._wave_boss_hp(self.settings.bruno_hp, len(racers))
        for p in self.players.values():
            p.alive = False
            p.hp = 0
            stats = self._player_settings(p)
            p.reward_offers.clear()
            p.reward_choices.clear()
            p.max_hp = stats.player_hp
            p.hit_until = 0.0
            p.in_mouth = False
            p.dx = p.dy = 0
            p.next_attack_at = 0.0
            p.stunned_until = 0.0
            p.stamina = p.max_stamina = stats.stamina_max
            p.dash_remaining = p.dash_vx = p.dash_vy = 0.0
        # Alternate sides so odd groups differ by only one player.
        width, _ = self.boss_size
        boss_start_x = (W - width) // 2
        for side, group in enumerate((racers[::2], racers[1::2])):
            for i, p in enumerate(group):
                p.alive = True
                p.participated = True
                p.hp = p.max_hp
                p.x = ((boss_start_x + width + W - FLY_W) / 2 if side == 0
                       else (boss_start_x - FLY_W) / 2)
                p.y = float(round((i + 0.5) * H / len(group) - FLY_H / 2))
                p.y = max(0.0, min(H - FLY_H, p.y))
        if boss_type == "zhukov":
            slots = self.rng.sample(ZHUKOV_OBSTACLE_SLOTS, self.settings.zhukov_obstacle_count)
            self.zhukov_obstacles = [{"x": x, "y": max(y, ZHUKOV_BUILDING_MIN_Y) if i % 2 else y, "w": ZHUKOV_OBSTACLE_W,
                                      "h": ZHUKOV_OBSTACLE_H,
                                      "label": self.rng.choice(ZHUKOV_OBSTACLE_LABELS), "style": i % 2,
                                      "angle": self.rng.uniform(0, math.tau),
                                      "orbit": 0.0}
                                     for i, (x, y) in enumerate(slots)]
        self.phase = COUNTDOWN
        self.timer = COUNTDOWN_SECONDS
        self.message = ""
        self.feed = ""

    def _wave_boss_hp(self, base_hp: int, players: int) -> int:
        """Scale the total once; never compound rounding or another boss's HP."""
        total = base_hp * players
        growth = self.settings.wave_boss_hp_growth
        if self.settings.boss_type != "waves" or self.wave <= 1 or growth == 0 or total == 0:
            return total
        exponent = self.wave - 1
        # Avoid overflow even for arbitrarily distant waves.
        if total >= MAX_SCALED_BOSS_HP or exponent * math.log1p(growth / 100) >= math.log(MAX_SCALED_BOSS_HP / total):
            return MAX_SCALED_BOSS_HP
        with localcontext() as context:
            context.prec = 400
            factor = 1 + Decimal(str(growth)) / 100
            scaled = Decimal(total) * factor ** exponent
            return min(MAX_SCALED_BOSS_HP, int(scaled.to_integral_value(rounding=ROUND_CEILING)))

    def _to_lobby(self, message: str) -> None:
        self.phase = LOBBY
        self.message = message
        self.round = self.wave = self.waves_cleared = 0
        self.rotation = WaveRotation()
        self._clear_arena()
        for p in [p for p in self.players.values() if not p.connected]:
            del self.players[p.id]
        for p in self.players.values():
            p.alive = False
            p.hp = p.max_hp = self.settings.player_hp
            p.hit_until = 0.0
            p.in_mouth = False
            p.stunned_until = 0.0
            p.stamina = p.max_stamina = self.settings.stamina_max
            p.dash_remaining = p.dash_vx = p.dash_vy = 0.0
        if self.host_id not in self.players:
            self.host_id = next(iter(self.players), None)

    def _resolve_round(self) -> None:
        if self.phase not in (PLAYING, COUNTDOWN, CUTSCENE):
            return
        if self.boss_hp <= 0:
            if self.encounter.pending_defeat(self):
                if not self.alive() and not self.encounter.finish_without_players:
                    self._end_defeat()
                return
            self._finish_encounter()
            return
        if self.alive():
            return
        self._end_defeat()

    def _finish_encounter(self) -> None:
        if self.phase not in (PLAYING, COUNTDOWN, CUTSCENE):
            return
        self.waves_cleared += 1
        if self.settings.boss_type == "waves" and self.connected():
            self._begin_rewards()
            return
        if self.settings.boss_type == "waves":
            self._end_defeat()
            return
        self.phase = MATCH_OVER
        self._stop_pickups()
        self.scene = ""
        self.message = f"Victory! {self.encounter.name} defeated!"
        self.timer = 0.0
        self.tongue_state = "idle"
        self.man_moving = False
        self.arrows.clear()
        self.turnstiles.clear()
        self.absorption_origins.clear()
        self.balls.clear()
        self._stop_mentor_attacks()
        self._stop_krios_attacks()
        self.bruno_laser_firing = False
        self.bruno_laser_warning = 0.0
        self.bruno_laser_target = None
        for p in self.players.values():
            p.dx = p.dy = 0
            p.dash_remaining = p.dash_vx = p.dash_vy = 0.0

    def _end_defeat(self) -> None:
        if self.match_results is None:
            rows = [{"id": p.id, "name": p.name, "color": p.color,
                     "damage": p.damage_dealt, "survival_time": round(p.survival_time, 3)}
                    for p in self.players.values() if p.participated]
            self.match_results = {
                "waves_cleared": self.waves_cleared,
                "damage_ranking": sorted(rows, key=lambda row: (-row["damage"], row["id"])),
                "survival_ranking": sorted(rows, key=lambda row: (-row["survival_time"], row["id"])),
            }
        self._stop_pickups()
        self.message = "All flies are down!"
        self.scene = ""
        self.phase = ROUND_OVER
        self.timer = 0.0
        self.tongue_state = "idle"
        self.tongue_target = None
        self.man_moving = False
        self.bruno_active = False
        self.bruno_laser_firing = False
        self.bruno_laser_warning = 0.0
        self.bruno_laser_target = None
        self.arrows.clear()
        self.turnstiles.clear()
        self.absorption_origins.clear()
        self.balls.clear()
        self._stop_mentor_attacks()
        self._stop_krios_attacks()
        self._stop_zhukov_attacks()
        for p in self.players.values():
            p.dx = p.dy = 0

    # ---- simulation --------------------------------------------------

    def _stop_pickups(self) -> None:
        self.pickups.marks.clear()
        self.pickups.decoys.clear()
        self.pickups.decoy_blasts.clear()
        self.pickups.rewind_trails.clear()
        self.pickups.items.clear()
        self.pickups.explosions.clear()
        self.pickups.arcs.clear()
        self.pickups.burns.clear()
        self.pickups.frozen.clear()
        self.pickups.heal_credit.clear()
        self.pickups.slow_until = 0.0
        for player in self.players.values():
            player.effects.clear()
            player.rewind_history.clear()
            player.rewind_until = 0
            player.fire_until = 0.0

    def _begin_scene(self, scene: str) -> None:
        self.pickups.marks.clear()
        self.pickups.burns.clear()
        self.pickups.frozen.clear()
        self.pickups.arcs.clear()
        self._stop_mentor_attacks()
        self._stop_krios_attacks()
        self.bruno_laser_firing = False
        self.bruno_laser_warning = 0.0
        self.bruno_laser_target = None
        self.phase = CUTSCENE
        for player in self.players.values():
            player.fire_until = 0.0
        self.scene = scene
        self.timer, self.message = {
            "bruno_intro": (BRUNO_INTRO_SECONDS, BRUNO_INTRO_TEXT),
            "bruno_outro": (BRUNO_OUTRO_SECONDS, BRUNO_OUTRO_TEXT),
            "turnstile_intro": (TURNSTILE_INTRO_SECONDS, TURNSTILE_INTRO_TEXT),
            "turnstile_absorb": (ABSORPTION_SECONDS, "ААААААА!!!"),
            "final_intro": (FINAL_INTRO_SECONDS, FINAL_INTRO_TEXT),
            **ZHUKOV_SCENES,
            "krios_georgia": (2.0, "Уволился и уехал в Тбилиси. Теперь я безработный. გამარჯობა!"),
            "krios_go": (2.0, "Пересел на Go. Vim — это не редактор, это образ жизни."),
            "krios_dubai": (2.5, "Делаю онлайн-магазин в Дубае. Шукран, хабиби!"),
            "krios_chocolate": (2.5, "Мажет рот шоколадом. Достаёт меч. Z ЛИБЕРАЛОВ."),
        }[scene]
        self.arrows.clear()
        if scene != "turnstile_absorb":
            self.turnstiles.clear()
        self.balls.clear()
        self.man_moving = False
        self.sad = self.gulp = self.boss_hit = self.bruno_hit = 0.0
        self.tongue_state = "idle"
        self.tongue_target = None
        self.tongue_tip = self.mouth
        self.tongue_timer = self._tongue_wait()
        for p in self.players.values():
            p.dx = p.dy = 0

    def _begin_absorption(self) -> None:
        self.final_phase = True
        self.turnstiles_active = False
        self.bruno_active = False
        self._begin_scene("turnstile_absorb")
        self.turnstiles = [gate for gate in self.turnstiles
                           if any(0 <= x < W and 0 <= y < H for x, y in gate.cells(gate.x, gate.y))]
        self.absorption_origins = [(gate, gate.x, gate.y, gate.angle) for gate in self.turnstiles]
        for p in self.players.values():
            p.dash_remaining = p.dash_vx = p.dash_vy = 0.0

    def _absorb_turnstiles(self) -> None:
        progress = max(0.0, min(1.0, 1 - self.timer / ABSORPTION_SECONDS))
        pull = progress * progress
        mouth_x, mouth_y = self.mouth
        kept = []
        remaining_origins = []
        for gate, x, y, angle in self.absorption_origins:
            vx, vy = gate.velocity
            gate.x = (x + vx * ABSORPTION_SECONDS * progress) * (1 - pull) + (mouth_x - 6) * pull
            gate.y = (y + vy * ABSORPTION_SECONDS * progress) * (1 - pull) + (mouth_y - 1) * pull
            gate.angle = (angle + TURNSTILE_SPIN * ABSORPTION_SECONDS * progress) % math.tau
            if progress < 1 and math.hypot(gate.x + 6 - mouth_x, (gate.y + 1 - mouth_y) * 2) > 2:
                kept.append(gate)
                remaining_origins.append((gate, x, y, angle))
        self.turnstiles = kept
        self.absorption_origins = remaining_origins
        self.boss_hp = min(self.boss_max_hp, round(self.boss_max_hp * progress))

    def _revive_bosses(self) -> None:
        self.boss_hp = self.boss_max_hp
        self.absorption_origins.clear()
        self.bruno_hp = self.bruno_max_hp
        self.bruno_x, self.bruno_y = (W - BRUNO_W) / 2, 9.0
        self.bruno_direction = 1
        self.bruno_laser_elapsed = self.bruno_laser_cooldown = 0.0
        self.bruno_laser_hit_players.clear()
        self.bruno_active = True
        self._begin_scene("final_intro")

    def _bruno_contains(self, x: float, y: float) -> bool:
        cx, cy = self.bruno_x + BRUNO_W / 2, self.bruno_y + BRUNO_H / 2
        dx, dy = abs(x - cx), abs(y - cy)
        return dy <= BRUNO_H / 2 and dx <= BRUNO_W / 2 - dy * BRUNO_W / (2 * BRUNO_H)

    def _move_bruno(self, dt: float) -> None:
        self.bruno_x += self.bruno_direction * BRUNO_SPEED * self._boss_slow("bruno") * dt
        if self.bruno_x <= 0 or self.bruno_x >= W - BRUNO_W:
            self.bruno_x = max(0.0, min(W - BRUNO_W, self.bruno_x))
            self.bruno_direction *= -1

    def _prepare_bruno_laser(self) -> None:
        center_x = (W - BRUNO_W) / 2
        if (self.bruno_active and not self.bruno_laser_firing and self.bruno_laser_warning <= 0 and
                self.bruno_laser_cooldown <= 1e-9 and abs(self.bruno_x - center_x) < 1e-7):
            prey = self._closest_fly((self.bruno_x + BRUNO_W / 2, self.bruno_y + 2.5))
            if prey is None:
                return
            self.bruno_x = center_x
            self.bruno_laser_warning = TONGUE_WARN
            self.bruno_laser_target = prey.id
            self.bruno_laser_aim = tuple(map(float, prey.center))
            self.bruno_laser_elapsed = 0.0
            self.bruno_laser_hit_players.clear()

    def _bruno_laser_prey(self) -> Player | None:
        p = self._attack_target(self.bruno_laser_target)
        return p if p is not None and p.alive and p.connected else None

    def _finish_bruno_laser(self) -> None:
        self.bruno_laser_firing = False
        self.bruno_laser_warning = 0.0
        self.bruno_laser_target = None
        self.bruno_laser_cooldown = self.settings.bruno_laser_cooldown

    def _bruno_step_limit(self, limit: float) -> float:
        self._prepare_bruno_laser()
        if self.bruno_laser_warning > 0:
            return min(limit, self.bruno_laser_warning)
        if self.bruno_laser_firing:
            return min(limit, self.settings.bruno_laser_duration - self.bruno_laser_elapsed)
        if self.bruno_laser_cooldown > 1e-9:
            return min(limit, self.bruno_laser_cooldown)
        crossing = ((W - BRUNO_W) / 2 - self.bruno_x) / (self.bruno_direction * BRUNO_SPEED * self._boss_slow("bruno"))
        return min(limit, crossing) if crossing > 1e-9 else limit

    def _update_bruno(self, dt: float) -> tuple[tuple[float, float], tuple[float, float]] | None:
        if self.bruno_laser_warning > 0:
            prey = self._bruno_laser_prey()
            if prey is None:
                # A replacement target gets its own full warning.
                prey = self._closest_fly((self.bruno_x + BRUNO_W / 2, self.bruno_y + 2.5))
                if prey is None:
                    self._finish_bruno_laser()
                    return None
                self.bruno_laser_target = prey.id
                self.bruno_laser_warning = TONGUE_WARN
                self.bruno_laser_aim = tuple(map(float, prey.center))
                return None
            self.bruno_laser_warning = max(0.0, self.bruno_laser_warning - dt)
            if self.bruno_laser_warning > TONGUE_LOCK + 1e-9:
                self.bruno_laser_aim = tuple(map(float, prey.center))
            if self.bruno_laser_warning <= 1e-9:
                self.bruno_laser_warning = 0.0
                self.bruno_laser_firing = True
            return None
        if not self.bruno_laser_firing:
            self._move_bruno(dt)
            self.bruno_laser_cooldown = max(0.0, self.bruno_laser_cooldown - dt)
            return None
        duration = self.settings.bruno_laser_duration
        prey = self._bruno_laser_prey()
        if prey is None:
            self._finish_bruno_laser()
            return None
        start = self.bruno_laser_aim
        self.bruno_laser_aim = chase_point(start, prey.center, self.settings.bruno_laser_speed, dt)
        self.bruno_laser_elapsed = min(duration, self.bruno_laser_elapsed + dt)
        if self.bruno_laser_elapsed >= duration - 1e-9:
            self.bruno_laser_elapsed = duration
            self._finish_bruno_laser()
        return start, self.bruno_laser_aim

    @staticmethod
    def _laser_hits_fly(x: float, y: float, eye: tuple[float, float],
                        target: tuple[float, float]) -> bool:
        """Intersect the ray with the fly's four visible row spans."""
        x, y = math.floor(x), math.floor(y)
        ex, ey = eye
        end_x, end_y = laser_endpoint(eye, target)
        dx, dy = end_x - ex, end_y - ey
        for row, (left, right) in enumerate(FLY_ROW_SPANS):
            bounds = ((x + left - LASER_RADIUS, x + right + 1 + LASER_RADIUS),
                      (y + row - LASER_RADIUS / 2, y + row + 1 + LASER_RADIUS / 2))
            lo, hi = 0.0, 1.0
            for origin, delta, (low, high) in zip((ex, ey), (dx, dy), bounds):
                if abs(delta) < 1e-12:
                    if not low <= origin <= high:
                        hi = -1.0
                        break
                else:
                    a, b = (low - origin) / delta, (high - origin) / delta
                    lo, hi = max(lo, min(a, b)), min(hi, max(a, b))
            if lo <= hi:
                return True
        return False

    def _damage_bruno_lasers(self, sweep: tuple[tuple[float, float], tuple[float, float]],
                             previous: dict[int, tuple[float, float]]) -> None:
        if not self.bruno_active:
            return
        eyes = [(self.bruno_x + dx, self.bruno_y + dy) for dx, dy in BRUNO_EYES]
        start, end = sweep
        # A tiny aim movement near an eye can rotate the distant end a long way.
        # Bound sampling by angular travel over the whole arena, not just aim travel.
        beam_travel = 0.0
        for eye in eyes:
            first, last = laser_endpoint(eye, start), laser_endpoint(eye, end)
            a = math.atan2((first[1] - eye[1]) * 2, first[0] - eye[0])
            b = math.atan2((last[1] - eye[1]) * 2, last[0] - eye[0])
            angle = abs((b - a + math.pi) % (2 * math.pi) - math.pi)
            beam_travel = max(beam_travel, math.hypot(W, H * 2) * angle)
        for p in self.alive():
            umbrella = p.effects.get("umbrella")
            # This step ends at an effect boundary; protection lasts throughout it.
            if (p.id in self.bruno_laser_hit_players or p.dash_remaining > 0 or
                    (umbrella is not None and umbrella.expires_at >= self.elapsed - 1e-9)):
                continue
            x, y = previous.get(p.id, (p.x, p.y))
            # Sample simultaneous player and beam movement at sub-cell spacing.
            # This catches a sweeping beam or a fast fly crossing between ticks.
            travel = beam_travel + math.hypot(p.x - x, (p.y - y) * 2)
            steps = max(1, math.ceil(travel * 2))
            for i in range(steps + 1):
                t = i / steps
                aim = (start[0] + (end[0] - start[0]) * t, start[1] + (end[1] - start[1]) * t)
                if any(self._laser_hits_fly(x + (p.x - x) * t, y + (p.y - y) * t, eye, aim)
                       for eye in eyes):
                    if self._damage(p, self.scaled_setting("laser_damage"), f"Bruno's lasers hit {p.name}"):
                        self.bruno_laser_hit_players.add(p.id)
                    break

    def tick(self, dt: float = TICK) -> None:
        if self.phase in (COUNTDOWN, PLAYING, CUTSCENE, UPGRADING):
            self.music_elapsed += dt
        if self.phase != PLAYING or dt <= 0:
            self._tick(dt)
            return
        remaining = dt
        while remaining > 1e-9:
            self._step_started_at = self.elapsed
            # Split at dash expiration: both movement and protection stop at
            # the configured duration, even when it falls between server ticks.
            boundary = min((p.dash_remaining for p in self.alive()
                            if p.dash_remaining > 0), default=remaining)
            step = min(remaining, boundary, max(1e-9, self.pickups.heart_timer),
                       max(1e-9, self.pickups.upgrade_timer))
            if self.pickups.items or any(p.effects for p in self.alive()):
                step = min(step, TICK)
            if self.pickups.burns or self.pickups.frozen or self.pickups.slow_until > self.elapsed:
                step = min(step, TICK)
            boundaries = [self.pickups.slow_until, *self.pickups.frozen.values(),
                          *[burn.expires_at for burn in self.pickups.burns.values()]]
            for boundary_at in boundaries:
                if boundary_at > self.elapsed + 1e-9:
                    step = min(step, boundary_at - self.elapsed)
            for p in self.alive():
                for boundary_at in (p.skills.q_until, p.skills.e_until, p.skills.haste_until,
                                    p.skills.guard_until, p.rewind_until):
                    if boundary_at > self.elapsed + 1e-9:
                        step = min(step, boundary_at - self.elapsed)
                if p.class_id != "ace":
                    step = min(step, TICK)
                for effect in p.effects.values():
                    if effect.expires_at > self.elapsed + 1e-9:
                        step = min(step, effect.expires_at - self.elapsed)
                if p.fire_until > self.elapsed + 1e-9:
                    step = min(step, p.fire_until - self.elapsed)
            stun_boundary = min((p.stunned_until - self.elapsed for p in self.alive()
                                 if p.stunned_until > self.elapsed + 1e-9), default=step)
            step = min(step, stun_boundary)
            for boundary_at in [self.zhukov_boost_until, *(p.learning_until for p in self.alive())]:
                if boundary_at > self.elapsed + 1e-9:
                    step = min(step, boundary_at - self.elapsed)
            step = self.encounter.step_limit(self, step)
            if self.bruno_active:
                step = self._bruno_step_limit(min(step, TICK))
            self._tick(step)
            if self.phase != PLAYING:
                break
            for p in self.alive():
                coffee = p.effects.get("coffee")
                multiplier = 1 + self.settings.coffee_regen_bonus / 100 if coffee and coffee.expires_at > self.elapsed - step + 1e-9 else 1
                p.stamina = min(p.max_stamina, p.stamina + self._player_settings(p).stamina_regen * multiplier * step)
                was_dashing = p.dash_remaining > 0
                p.dash_remaining = max(0.0, p.dash_remaining - step)
                if p.dash_remaining < 1e-9:
                    p.dash_remaining = p.dash_vx = p.dash_vy = 0.0
                    if was_dashing:
                        self._finish_class_dash(p)
            remaining -= step
            if self.phase != PLAYING:
                break
            if self.bruno_active:
                self._prepare_bruno_laser()

    def _tick(self, dt: float) -> None:
        if self.phase == UPGRADING:
            return
        if self.phase == CUTSCENE:
            if self.encounter.tick_scene(self, dt):
                return
            if not self.alive():
                self._resolve_round()
                return
            self.timer -= dt
            if self.scene == "turnstile_absorb":
                self._absorb_turnstiles()
            if self.timer <= 0:
                if self.scene == "turnstile_absorb":
                    self._revive_bosses()
                    return
                if self.scene == "bruno_outro":
                    self._begin_scene("turnstile_intro")
                    return
                self.bruno_active = self.scene in ("bruno_intro", "final_intro")
                if self.scene == "final_intro":
                    self.tongue_timer = self._tongue_wait()
                if self.scene == "turnstile_intro":
                    self.turnstiles_active = True
                    self.tongue_timer = self._tongue_wait()
                self.phase = PLAYING
                self.scene = self.message = ""
                if self.turnstiles_active:
                    self.spawn_timer = ARROW_START_GAP / self.settings.turnstile_interval_multiplier
                elif self.final_phase:
                    self.spawn_timer = ARROW_START_GAP / self.settings.arrow_spawn_multiplier
                else:
                    self.spawn_timer = 0.4
            return
        if self.feed_timer > 0:
            self.feed_timer -= dt
            if self.feed_timer <= 0:
                self.feed = ""
        if self.phase == COUNTDOWN:
            if not self.alive():
                self._resolve_round()
                return
            self.timer -= dt
            if self.timer <= 1e-9:
                self.phase = PLAYING
        elif self.phase == PLAYING:
            self._step_started_at = self.elapsed
            for player in self.alive():
                self._record_rewind(player)
                player.survival_time += max(0.0, dt)
            self.elapsed += dt
            self.sad = max(0.0, self.sad - dt)
            self.gulp = max(0.0, self.gulp - dt)
            self.boss_hit = max(0.0, self.boss_hit - dt)
            previous = {p.id: (p.x, p.y) for p in self.alive()}
            self._previous_flies = previous
            self._previous_bosses = {target: position for target, (_, position, _) in self._boss_shapes().items()}
            self._simulating_combat = True
            try:
                self.encounter.tick(self, dt)
                if self.phase == PLAYING:
                    self.pickups.tick(self, dt, previous)
                if self.phase == PLAYING:
                    self._tick_classes()
            finally:
                self._simulating_combat = False

    def _tick_timur(self, dt: float) -> None:
        self.bruno_hit = max(0.0, self.bruno_hit - dt)
        laser_sweep = None
        previous = {p.id: (p.x, p.y) for p in self.alive()}
        previous_bosses = ((self.man_x, self.man_y), (self.bruno_x, self.bruno_y))
        if not self.bruno_active or self.final_phase:
            self._move_man(dt)
        self._move_flies(dt)
        if self.bruno_active:
            laser_sweep = self._update_bruno(dt)
        self._move_balls(dt, previous_bosses)
        if self.phase != PLAYING:
            return
        if self.boss_hp <= 0:
            self._resolve_round()
            if self.phase != PLAYING:
                return
        if self.turnstiles_active:
            self._spawn_turnstiles(dt)
            self._move_turnstiles(dt, previous)
        else:
            self._spawn_arrows(dt)
            self._move_arrows(dt)
        if laser_sweep is not None:
            self._damage_bruno_lasers(laser_sweep, previous)
        if self.boss_hp > 0 and (not self.bruno_active or self.final_phase):
            self._update_tongue(dt)
        self._resolve_round()

    # ---- Kirill Zhukov -----------------------------------------------

    def _stop_zhukov_attacks(self) -> None:
        self.questions.clear()
        self.flying_keyboards.clear()
        self.coconuts.clear()
        self.coconut_effects.clear()
        self.zhukov_book_target = None
        self.zhukov_book_timer = self.zhukov_book_flash = 0.0

    @property
    def _zhukov_vu_hp_limit(self) -> int:
        return max(1, (self.boss_max_hp - 1) // 20)

    def _begin_zhukov_vu(self) -> None:
        # Keep the questions' paths, colors, and hit history through the pause.
        for question in self.questions:
            question.text = QUESTION_TRANSLATIONS.get(question.text, question.text)
        self.zhukov_book_target = None
        self.zhukov_book_timer = self.zhukov_book_flash = self.zhukov_blush = 0.0
        self._begin_scene("zhukov_vu_intro")

    def _zhukov_target(self) -> Player | None:
        eligible = [p for p in self._attack_targets() if p.connected and p.stunned_until <= self.elapsed + 1e-9]
        x, y = self.man_x + ZHUKOV_W / 2, self.man_y + ZHUKOV_H / 2
        return min(eligible, key=lambda p: math.hypot(p.center[0] - x, (p.center[1] - y) * 2), default=None)

    def _tick_zhukov_scene(self, dt: float) -> None:
        scene = self.scene
        if scene != "zhukov_death" and not self.alive():
            self._resolve_round()
            return
        self.timer = max(0.0, self.timer - dt)
        if scene == "zhukov_drink":
            progress = 1 - self.timer / DRINK_SECONDS
            self.boss_hp = min(self.boss_max_hp, self.zhukov_heal_from + round(self.zhukov_heal_amount * progress))
        if self.timer > 1e-9:
            return
        if scene == "zhukov_death":
            self._finish_encounter()
            return
        self.zhukov_state = {"zhukov_drink": "interview", "zhukov_return": "preparation",
                             "zhukov_vu_intro": "vu"}[scene]
        if self.zhukov_state == "interview":
            cx, cy = self.man_x + ZHUKOV_W / 2, self.man_y + ZHUKOV_H / 2
            for obstacle in self.zhukov_obstacles:
                obstacle["orbit"] = math.atan2((obstacle["y"] + obstacle["h"] / 2 - cy) * 2,
                                               obstacle["x"] + obstacle["w"] / 2 - cx)
            for player in self.alive():
                self._separate_zhukov_fly(player)
        self.zhukov_contacts.clear()
        self.zhukov_boost_until = 0.0
        self.zhukov_waypoint = None
        self.zhukov_book_cooldown = 0.0
        if scene == "zhukov_return":
            self._throw_zhukov_keyboard()
        self.zhukov_stage_timer = 0.0 if self.zhukov_state == "vu" else self.settings.zhukov_stage_duration
        self.phase, self.scene, self.message = PLAYING, "", ""

    def _throw_zhukov_keyboard(self) -> None:
        x, y = self.man_x + ZHUKOV_W / 2, self.man_y + ZHUKOV_H / 2
        target = max(self._attack_targets(), key=lambda p: math.hypot(p.center[0] - x, (p.center[1] - y) * 2), default=None)
        if target is None:
            return
        dx, dy = target.center[0] - x, target.center[1] - y
        distance = math.hypot(dx, dy * 2) or 1.0
        self.flying_keyboards.append(FlyingKeyboard(x, y, dx / distance * 60, dy / distance * 60))

    def _zhukov_vu_step_limit(self, step: float) -> float:
        step = min(step, self.zhukov_coconut_timer)
        for coconut in self.coconuts:
            remaining = ((coconut.landing_y - coconut.y) / COCONUT_FALL_SPEED if coconut.falling
                         else coconut.crack_remaining)
            if remaining > 1e-9:
                step = min(step, remaining)
        return max(1e-9, step)

    def _move_zhukov_coconuts(self, dt: float, previous_boss, previous_flies):
        # Expand the boss's portrait by the coconut's size for a relative sweep.
        portrait = ((-2.5, -1.5), (ZHUKOV_W + 2.5, -1.5),
                    (ZHUKOV_W + 2.5, ZHUKOV_H + 1.5), (-2.5, ZHUKOV_H + 1.5))
        origins = {}
        for coconut in self.coconuts[:]:
            old_x, old_y = coconut.center
            falling = coconut.falling
            fall_time = (coconut.landing_y - coconut.y) / COCONUT_FALL_SPEED
            coconut.y = min(coconut.landing_y, coconut.y + COCONUT_FALL_SPEED * dt)
            coconut.crack_remaining = max(0.0, coconut.crack_remaining - max(0.0, dt - fall_time))
            x, y = coconut.center
            hit = segment_polygon_hit(old_x - previous_boss[0], old_y - previous_boss[1],
                                      x - self.man_x, y - self.man_y, portrait) if falling else None
            end = 1.0 if hit is None else hit
            steps = max(1, math.ceil(math.hypot(x - old_x, (y - old_y) * 2) * 2 * end))
            for i in range(steps + 1):
                fraction = end * i / steps
                position = old_x + (x - old_x) * fraction, old_y + (y - old_y) * fraction
                if self._lightning_intercepts(((c, r) for c, r, _ in coconut.cells(position)),
                                              fraction, previous_flies):
                    self._resolve_zhukov_coconut(coconut, "lightning", position)
                    break
            else:
                if hit is None:
                    origins[coconut] = old_x, old_y
                else:
                    self._resolve_zhukov_coconut(coconut, "heal", position)
        return origins

    def _tick_zhukov_coconut_fuses(self, dt: float) -> None:
        self.coconut_effects = [effect for effect in self.coconut_effects if effect["until"] > self.elapsed]
        for coconut in self.coconuts[:]:
            if coconut.crack_remaining <= 1e-9:
                self._resolve_zhukov_coconut(coconut, coconut.outcome, (coconut.x, coconut.y))
        self.zhukov_coconut_timer -= dt
        if self.zhukov_coconut_timer <= 1e-9:
            self.coconuts.append(Coconut(self.rng.uniform(4, W - 4), -2, self.rng.uniform(11, H - 4),
                                         self.rng.randint(3, 5), self.rng.choice(("ban", "mock"))))
            self.zhukov_coconut_timer += COCONUT_INTERVAL

    def _resolve_zhukov_coconut(self, coconut: Coconut, outcome: str, position) -> None:
        self.coconuts.remove(coconut)
        x, y = position
        radius = COCONUT_RADIUS if outcome in ("ban", "mock") else 0
        self.coconut_effects.append({"x": x, "y": y, "kind": outcome, "radius": radius,
                                    "until": self.elapsed + COCONUT_EFFECT_SECONDS})
        if outcome == "heal":
            heal = (self.boss_max_hp + 99) // 100
            self.boss_hp = max(self.boss_hp, min(self._zhukov_vu_hp_limit, self.boss_hp + heal))
        if not radius:
            return
        self._throw_zhukov_keyboard()
        blockers = [(o["x"], o["y"], o["w"], o["h"], i) for i, o in enumerate(self.zhukov_obstacles)]
        for player in self.alive():
            px, py = player.center
            if math.hypot(x - px, (y - py) * 2) > radius:
                continue
            if outcome == "ban":
                self._damage(player, COCONUT_DAMAGE, f"бан LinkedIn: {player.name}")
            elif not self._ghost_active(player):
                old_position = player.x, player.y
                player.x, player.y, contacts = move_solid_rect(*old_position, FLY_W, FLY_H, x - px, y - py, blockers)
                if (player.x, player.y) != old_position:
                    player.learning_building = None
                for index in contacts:
                    if self.zhukov_obstacles[index]["style"]:
                        self._teach_fly(player, index, self.elapsed)

    @staticmethod
    def _cells_hit_fly(cells, x: float, y: float) -> bool:
        for col, row, _ in cells:
            r = row - int(y)
            if 0 <= r < FLY_H:
                left, right = FLY_ROW_SPANS[r]
                if int(x) + left <= col <= int(x) + right:
                    return True
        return False

    def _zhukov_book_cells(self):
        hand = self.man_x + ZHUKOV_W + 5, self.man_y + 11
        if self.zhukov_book_flash > 0:
            return glyph_cells(BOOK_ART, *self.zhukov_book_spot)
        if self.zhukov_book_timer > 0:
            progress = max(0.0, min(1.0, 1 - self.zhukov_book_timer / BOOK_SWING))
            return glyph_cells(BOOK_ART, hand[0] + (self.zhukov_book_spot[0] - hand[0]) * progress,
                               hand[1] + (self.zhukov_book_spot[1] - hand[1]) * progress)
        return glyph_cells(BOOK_ART, *hand)

    def _update_zhukov_book(self, dt: float, previous, previous_boss=None) -> None:
        self.zhukov_book_cooldown = max(0.0, self.zhukov_book_cooldown - dt)
        self.zhukov_book_flash = max(0.0, self.zhukov_book_flash - dt)
        if self.zhukov_book_timer > 0:
            old_timer = self.zhukov_book_timer
            self.zhukov_book_timer = max(0.0, self.zhukov_book_timer - dt)
            player = self.players.get(self.zhukov_book_target)
            if self.zhukov_book_timer < BOOK_SWING and not self.zhukov_book_struck:
                if player and player.alive and player.connected and player.dash_remaining <= 0:
                    px, py = previous.get(player.id, (player.x, player.y))
                    hand = self.man_x + ZHUKOV_W + 5, self.man_y + 11
                    first, last = max(0.0, 1 - old_timer / BOOK_SWING), min(1.0, 1 - self.zhukov_book_timer / BOOK_SWING)
                    reach = math.hypot(self.zhukov_book_spot[0] - hand[0], (self.zhukov_book_spot[1] - hand[1]) * 2)
                    steps = max(1, math.ceil((reach * (last - first) + math.hypot(player.x - px, (player.y - py) * 2)) * 2))
                    touching = False
                    for i in range(steps + 1):
                        t = i / steps
                        progress = first + (last - first) * t
                        ended = self._dash_ended_at.get(player.id)
                        if ended is not None and self.elapsed - dt + t * dt < ended - 1e-9:
                            continue
                        cells = glyph_cells(BOOK_ART, hand[0] + (self.zhukov_book_spot[0] - hand[0]) * progress,
                                            hand[1] + (self.zhukov_book_spot[1] - hand[1]) * progress)
                        if self._class_intercepts(((c, r) for c, r, _ in cells), t, previous, projectile=False):
                            self.zhukov_book_struck = True
                            break
                        if self._cells_hit_fly(cells, px + (player.x - px) * t, py + (player.y - py) * t):
                            touching = True
                            break
                    if touching:
                        before_hp = player.hp
                        before_rewinds = player.rewind_count
                        self._damage(player, self.scaled_setting("zhukov_book_damage"), f"Джава методичка: {player.name}")
                        self.zhukov_book_struck = True
                        if (player.alive and player.rewind_count == before_rewinds and
                                (player.hp < before_hp or self.scaled_setting("zhukov_book_damage") == 0)):
                            player.stunned_until = self.elapsed + self.settings.zhukov_stun_duration
                            player.dash_remaining = player.dash_vx = player.dash_vy = 0.0
            if self.zhukov_book_timer <= 1e-9:
                self.zhukov_book_flash = .2
                self.zhukov_book_target = None
                self.zhukov_book_cooldown = self.settings.zhukov_book_cooldown * (
                    ZHUKOV_BOOST_COOLDOWN if self.zhukov_boost_until > self.elapsed else 1.0)
            return
        target = self._zhukov_target()
        if target is not None and self.zhukov_book_cooldown <= 1e-9:
            x, y = self.man_x + ZHUKOV_W / 2, self.man_y + ZHUKOV_H / 2
            px, py = previous.get(target.id, (target.x, target.y))
            bx, by = previous_boss or (self.man_x, self.man_y)
            ax, ay = int(px) + FLY_W // 2 - bx - ZHUKOV_W / 2, (int(py) + FLY_H // 2 - by - ZHUKOV_H / 2) * 2
            dx, dy = target.center[0] - x - ax, (target.center[1] - y) * 2 - ay
            fraction = max(0.0, min(1.0, -(ax * dx + ay * dy) / (dx * dx + dy * dy))) if dx or dy else 0.0
            if math.hypot(ax + dx * fraction, ay + dy * fraction) <= self.settings.zhukov_book_radius:
                self.zhukov_book_target = target.id
                self.zhukov_book_spot = target.center
                self.zhukov_book_timer = BOOK_WINDUP + BOOK_SWING
                self.zhukov_book_struck = False

    def _spawn_question(self) -> None:
        edge = self.rng.randrange(4)
        x, y = ((0.0, self.rng.uniform(0, H)), (float(W - 1), self.rng.uniform(0, H)),
                (self.rng.uniform(0, W), 0.0), (self.rng.uniform(0, W), float(H - 1)))[edge]
        catalog = ENGLISH_QUESTIONS if self.zhukov_state == "vu" else QUESTIONS
        self.questions.append(TheoryQuestion(self.rng.choice(catalog), x, y, 0, 0,
                                             self.rng.randrange(360)))

    def _sweep_zhukov_projectile(self, projectile, dt: float, previous, previous_boss=None):
        frame_dt = dt
        if not isinstance(projectile, FlyingKeyboard):
            dt *= self._world_slow()
        x, y, angle = projectile.x, projectile.y, projectile.angle
        keyboard = isinstance(projectile, FlyingKeyboard)
        radius = 24 if keyboard else len(projectile.text) / 2
        rotation = .9 * dt if keyboard or projectile.reflected else 0.0
        travel = math.hypot(projectile.vx * dt, projectile.vy * dt * 2) + radius * rotation
        if previous_boss is not None:
            travel += math.hypot(self.man_x - previous_boss[0], (self.man_y - previous_boss[1]) * 2)
        travel += max((math.hypot(p.x - previous.get(p.id, (p.x, p.y))[0],
                                  (p.y - previous.get(p.id, (p.x, p.y))[1]) * 2) for p in self.alive()), default=0)
        steps = max(1, math.ceil(travel * 2))
        for i in range(steps + 1):
            t = i / steps
            nx, ny = x + projectile.vx * dt * t, y + projectile.vy * dt * t
            cells = projectile.cells(nx, ny, angle + rotation * t)
            if keyboard and self._class_intercepts(((c, r) for c, r, _ in cells), t, previous):
                return "consumed", t
            if not keyboard and (self._shield_blocks(((c, r) for c, r, _ in cells), t, previous) or
                                 self._lightning_intercepts(((c, r) for c, r, _ in cells), t, previous)):
                return "consumed", t
            for player in self.alive():
                if player.dash_remaining > 0 or (not keyboard and player.id in projectile.hit_players):
                    continue
                ended = self._dash_ended_at.get(player.id)
                if ended is not None and self.elapsed - frame_dt + t * frame_dt < ended - 1e-9:
                    continue
                px, py = previous.get(player.id, (player.x, player.y))
                if self._cells_hit_fly(cells, px + (player.x - px) * t, py + (player.y - py) * t):
                    damage = self.scaled_setting("zhukov_keyboard_damage") if keyboard else self.scaled_setting("zhukov_question_damage")
                    hit = self._damage(player, damage, f"{'Клавиатура' if keyboard else 'Вопрос Java Core'}: {player.name}")
                    if keyboard:
                        return "consumed", t
                    if hit or damage == 0:
                        projectile.hit_players.add(player.id)
            if previous_boss is not None and not projectile.reflected:
                bx = previous_boss[0] + (self.man_x - previous_boss[0]) * t
                by = previous_boss[1] + (self.man_y - previous_boss[1]) * t
                if any(bx <= col < bx + ZHUKOV_W and by <= row < by + ZHUKOV_H for col, row, _ in cells):
                    projectile.x, projectile.y, projectile.angle = nx, ny, angle + rotation * t
                    return "boss", t
        projectile.x, projectile.y = x + projectile.vx * dt, y + projectile.vy * dt
        projectile.angle += rotation
        return "moved", 1.0

    def _move_questions(self, dt: float, previous, previous_boss) -> None:
        kept = []
        for question in self.questions:
            if not question.reflected:
                dx, dy = self.man_x + ZHUKOV_W / 2 - question.x, self.man_y + ZHUKOV_H / 2 - question.y
                distance = math.hypot(dx, dy * 2)
                if distance > 1e-9:
                    question.vx, question.vy = dx / distance * self.settings.zhukov_question_speed, dy / distance * self.settings.zhukov_question_speed
                elif math.hypot(question.vx, question.vy * 2) <= 1e-9:
                    question.vx = self.settings.zhukov_question_speed
            result, fraction = self._sweep_zhukov_projectile(question, dt, previous, previous_boss)
            if result == "consumed":
                continue
            if result == "boss":
                if self.zhukov_state == "preparation":
                    self.zhukov_blush = 1.2
                    continue
                question.reflected = True
                question.hit_players.clear()
                question.vx *= -self.settings.zhukov_ricochet_multiplier
                question.vy *= -self.settings.zhukov_ricochet_multiplier
                mid = {p.id: (previous.get(p.id, (p.x, p.y))[0] * (1 - fraction) + p.x * fraction,
                              previous.get(p.id, (p.x, p.y))[1] * (1 - fraction) + p.y * fraction) for p in self.alive()}
                result, _ = self._sweep_zhukov_projectile(question, dt * (1 - fraction), mid)
                if result == "consumed":
                    continue
            if any(0 <= col < W and 0 <= row < H for col, row, _ in question.cells()):
                kept.append(question)
        self.questions = kept

    def _teach_fly(self, player: Player, index: int, at: float) -> None:
        if self._ghost_active(player):
            return
        if index in player.learning_contacts or player.learning_until > at + 1e-9:
            return
        player.learning_contacts.add(index)
        player.learning_building = index
        player.learning_until = at + ZHUKOV_LEARNING_SECONDS
        if player.dash_remaining > 0:
            # Keep the earlier part of this frame invulnerable to swept hazards.
            self._dash_ended_at[player.id] = at
        player.dash_remaining = player.dash_vx = player.dash_vy = 0.0

    def _zhukov_waypoint(self, goal):
        """After contacting an obstacle, steer around a reachable corner."""
        if self.zhukov_waypoint is not None:
            x, y = self.zhukov_waypoint
            if math.hypot(x - self.man_x, (y - self.man_y) * 2) > .25:
                return self.zhukov_waypoint
            self.zhukov_waypoint = None
        if not self.zhukov_contacts:
            return goal
        start = (self.man_x, self.man_y)
        expanded = [(o["x"] - ZHUKOV_W, o["y"] - ZHUKOV_H,
                     o["x"] + o["w"], o["y"] + o["h"]) for o in self.zhukov_obstacles]

        def crosses(a, b, rect):
            left, top, right, bottom = rect
            shape = ((left, top), (right, top), (right, bottom), (left, bottom))
            hit = segment_polygon_hit(*a, *b, shape)
            if hit is None:
                return False
            probe = min(1.0, hit + 1e-5)
            x, y = a[0] + (b[0] - a[0]) * probe, a[1] + (b[1] - a[1]) * probe
            return left + 1e-8 < x < right - 1e-8 and top + 1e-8 < y < bottom - 1e-8

        obstructing = [rect for rect in expanded if crosses(start, goal, rect)]
        if not obstructing:
            return goal
        candidates = []
        for left, top, right, bottom in obstructing:
            for x in (left - .2, right + .2):
                for y in (top - .2, bottom + .2):
                    if (0 <= x <= W - ZHUKOV_W and 0 <= y <= H - ZHUKOV_H and
                            not any(crosses(start, (x, y), rect) for rect in expanded)):
                        distance = (math.hypot(x - start[0], (y - start[1]) * 2) +
                                    math.hypot(goal[0] - x, (goal[1] - y) * 2))
                        candidates.append((distance, x, y))
        if not candidates:
            return goal
        _, x, y = min(candidates)
        self.zhukov_waypoint = (x, y)
        return self.zhukov_waypoint

    def _move_zhukov_obstacles(self, dt: float) -> None:
        boss = (self.man_x, self.man_y, ZHUKOV_W, ZHUKOV_H)
        for index, obstacle in enumerate(self.zhukov_obstacles):
            x, y, width, height = (obstacle[k] for k in ("x", "y", "w", "h"))
            speed = ZHUKOV_OBSTACLE_SPEED * self._world_slow()
            if self.zhukov_state == "interview":
                obstacle["orbit"] = obstacle.get("orbit", 0.0) + ZHUKOV_ORBIT_SPEED * dt * self._world_slow()
                angle = obstacle["orbit"]
                target = (self.man_x + ZHUKOV_W / 2 + math.cos(angle) * ZHUKOV_ORBIT_RADIUS - width / 2,
                          self.man_y + ZHUKOV_H / 2 + math.sin(angle) * ZHUKOV_ORBIT_RADIUS / 2 - height / 2)
                nx, ny = chase_point((x, y), target, speed, dt)
            else:
                angle = obstacle.get("angle", 0.0)
                nx, ny = x + math.cos(angle) * speed * dt, y + math.sin(angle) * speed * dt / 2
            attached = [p for p in self.alive() if p.learning_building == index and
                        p.learning_until > self.elapsed - dt + 1e-9]
            blockers = [(o["x"], o["y"], o["w"], o["h"], ("obstacle", j))
                        for j, o in enumerate(self.zhukov_obstacles) if j != index]
            blockers.append((*boss, ("boss", 0)))
            blockers.extend((p.x, p.y, FLY_W, FLY_H, ("player", p.id))
                            for p in self.alive() if p not in attached and not self._ghost_active(p))
            new_x, new_y, contacts = move_solid_rect(x, y, width, height, nx - x, ny - y, blockers)
            new_y = max(ZHUKOV_BUILDING_MIN_Y if obstacle["style"] else ZHUKOV_CRATE_MIN_Y, new_y)
            # A carried fly cannot be pushed through a wall, another obstacle,
            # or the solid interview portrait.
            for player in attached:
                fly_blockers = [(o["x"], o["y"], o["w"], o["h"], j)
                                for j, o in enumerate(self.zhukov_obstacles) if j != index]
                if self.zhukov_state == "interview":
                    fly_blockers.append((*boss, -1))
                px, py, _ = move_solid_rect(player.x, player.y, FLY_W, FLY_H,
                                             new_x - x, new_y - y, fly_blockers)
                new_x, new_y = x + px - player.x, y + py - player.y
            caught = []
            for kind, ident in contacts:
                if kind != "player" or not obstacle["style"]:
                    continue
                player = self.players[ident]
                fly_rect = (player.x, player.y, FLY_W, FLY_H)
                horizontal_contact = solid_rects_touch((new_x, y, width, height), fly_rect)
                final_contact = solid_rects_touch((new_x, new_y, width, height), fly_rect)
                if not (horizontal_contact or final_contact):
                    continue
                # The x sweep can touch a fly before the y sweep slides away.
                # Carry it for the rest of that step, without pushing it into a wall.
                will_learn = index not in player.learning_contacts and player.learning_until <= self.elapsed + 1e-9
                if horizontal_contact and will_learn:
                    fly_blockers = [(o["x"], o["y"], o["w"], o["h"], j)
                                    for j, o in enumerate(self.zhukov_obstacles) if j != index]
                    if self.zhukov_state == "interview":
                        fly_blockers.append((*boss, -1))
                    _, py, _ = move_solid_rect(player.x, player.y, FLY_W, FLY_H, 0, new_y - y, fly_blockers)
                    new_y = y + py - player.y
                caught.append((player, horizontal_contact and will_learn))
            obstacle["x"], obstacle["y"] = new_x, new_y
            for player in attached:
                player.x += new_x - x
                player.y += new_y - y
            for player, carry_y in caught:
                if carry_y:
                    player.y += new_y - y
                self._teach_fly(player, index, self.elapsed)
            for kind, ident in contacts:
                if kind == "boss" and (solid_rects_touch((new_x, new_y, width, height), boss) or
                                        solid_rects_touch((new_x, y, width, height), boss)):
                    self._zhukov_step_contacts.add(index)
            if self.zhukov_state != "interview":
                # Pick a fresh random direction on contact; arena edges reflect.
                if contacts:
                    obstacle["angle"] = self.rng.uniform(0, math.tau)
                elif abs(new_x - nx) > 1e-8 or abs(new_y - ny) > 1e-8:
                    vx, vy = math.cos(angle), math.sin(angle)
                    if abs(new_x - nx) > 1e-8: vx = -vx
                    if abs(new_y - ny) > 1e-8: vy = -vy
                    obstacle["angle"] = math.atan2(vy, vx)

    def _tick_zhukov(self, dt: float) -> None:
        if not self.alive() or self.boss_hp <= 0:
            self._resolve_round()
            return
        previous = {p.id: (p.x, p.y) for p in self.alive()}
        previous_boss = self.man_x, self.man_y
        self._previous_obstacles = [(o["x"], o["y"]) for o in self.zhukov_obstacles]
        self._dash_ended_at = {}
        self._zhukov_step_contacts = set()
        self.man_moving = False
        self.zhukov_blush = max(0.0, self.zhukov_blush - dt)
        vu = self.zhukov_state == "vu"
        goal = None
        target = self._zhukov_target() if self.zhukov_state == "preparation" else None
        if target and self.zhukov_book_timer <= 0:
            goal = (target.center[0] - ZHUKOV_W / 2, target.center[1] - ZHUKOV_H / 2)
        elif vu:
            if self.zhukov_vu_goal is None:
                self.zhukov_vu_goal = (self.rng.uniform(0, W - ZHUKOV_W), self.rng.uniform(0, H - ZHUKOV_H))
            goal = self.zhukov_vu_goal
        if goal is not None:
            goal = self._zhukov_waypoint(goal)
            boost = ZHUKOV_BOOST_SPEED if self.zhukov_boost_until > self.elapsed - dt + 1e-9 else 1.0
            nx, ny = chase_point(previous_boss, goal, self.settings.zhukov_speed * boost * self._boss_slow(), dt)
            blockers = [(o["x"], o["y"], o["w"], o["h"], i) for i, o in enumerate(self.zhukov_obstacles)]
            self.man_x, self.man_y, boss_contacts = move_solid_rect(*previous_boss, ZHUKOV_W, ZHUKOV_H,
                                                                    nx - previous_boss[0], ny - previous_boss[1], blockers)
            self._zhukov_step_contacts.update(boss_contacts)
            travel = math.hypot(self.man_x - previous_boss[0], (self.man_y - previous_boss[1]) * 2)
            if self.zhukov_waypoint is not None and travel <= 1e-9 and boost * self.settings.zhukov_speed > 0:
                self.zhukov_waypoint = None
            if vu and dt > 0 and (travel <= 1e-9 or (self.man_x, self.man_y) == self.zhukov_vu_goal):
                self.zhukov_vu_goal = None
            self.man_moving = travel > 1e-9
            self.walk_distance += travel
        self._move_zhukov_obstacles(dt)
        contacts = {i for i, o in enumerate(self.zhukov_obstacles)
                    if solid_rects_touch((self.man_x, self.man_y, ZHUKOV_W, ZHUKOV_H),
                                         (o["x"], o["y"], o["w"], o["h"]))}
        if self.zhukov_state == "preparation" and (contacts | self._zhukov_step_contacts) - self.zhukov_contacts:
            self.zhukov_boost_until = self.elapsed + ZHUKOV_BOOST_SECONDS
            self.zhukov_book_cooldown = min(self.zhukov_book_cooldown,
                                            self.settings.zhukov_book_cooldown * ZHUKOV_BOOST_COOLDOWN)
        # A moving object can leave the contact point before the end of a tick.
        # Retain the swept contact for one step so Zhukov can steer around it
        # and does not refresh the boost on every frame of the same encounter.
        self.zhukov_contacts = contacts | self._zhukov_step_contacts
        self._move_flies(dt)
        for player in self.alive():
            player.learning_contacts.intersection_update(
                i for i, o in enumerate(self.zhukov_obstacles) if o["style"] and
                solid_rects_touch((player.x, player.y, FLY_W, FLY_H), (o["x"], o["y"], o["w"], o["h"])))
        coconut_origins = self._move_zhukov_coconuts(dt, previous_boss, previous) if vu else None
        self._move_balls(dt, (previous_boss, (self.bruno_x, self.bruno_y)), self._previous_obstacles, coconut_origins)
        if self.phase != PLAYING:
            return
        if self.zhukov_state == "preparation":
            self._update_zhukov_book(dt, previous, previous_boss)
        self._move_questions(dt, previous, previous_boss)
        kept = []
        for keyboard in self.flying_keyboards:
            result, _ = self._sweep_zhukov_projectile(keyboard, dt, previous)
            if result != "consumed" and any(0 <= c < W and 0 <= r < H for c, r, _ in keyboard.cells()):
                kept.append(keyboard)
        self.flying_keyboards = kept
        if vu:
            self._tick_zhukov_coconut_fuses(dt)
        self._resolve_round()
        if self.phase != PLAYING:
            return
        self.zhukov_question_timer -= dt
        if self.zhukov_question_timer <= 1e-9:
            self._spawn_question()
            self.zhukov_question_timer = self.settings.zhukov_question_interval
        if vu:
            return
        self.zhukov_stage_timer = max(0.0, self.zhukov_stage_timer - dt)
        if self.zhukov_stage_timer <= 1e-9:
            self.zhukov_book_target = None
            self.zhukov_book_timer = self.zhukov_book_flash = 0.0
            if self.zhukov_state == "preparation":
                self.zhukov_heal_from = self.boss_hp
                self.zhukov_heal_amount = round(self.boss_hp * self.settings.zhukov_heal_percent / 100)
                self._begin_scene("zhukov_drink")
            else:
                self._begin_scene("zhukov_return")

    # ---- IT MENTOR ---------------------------------------------------

    def _stop_mentor_attacks(self) -> None:
        self.torpedoes.clear()
        self.mentor_beam_state = "idle"
        self.mentor_beam_timer = 0.0
        self.mentor_beam_next_hit.clear()
        self.mentor_money_charge.clear()
        self.mentor_money_particles.clear()

    def _prepare_mentor_attacks(self) -> None:
        if self.phase != PLAYING or not self.alive() or self.boss_hp <= 0:
            return
        while self.mentor_beam_timer <= 1e-9:
            if self.mentor_beam_state in ("cooldown", "idle"):
                self.mentor_beam_axis = self.rng.choice(("horizontal", "vertical"))
                self.mentor_beam_state = "warning"
                self.mentor_beam_timer = self.settings.mentor_beam_warning
                self.mentor_beam_next_hit.clear()
            elif self.mentor_beam_state == "warning":
                self.mentor_beam_state = "active"
                self.mentor_beam_timer = self.settings.mentor_beam_duration
            else:
                self.mentor_beam_state = "cooldown"
                self.mentor_beam_timer = self.settings.mentor_beam_cooldown
        if self.mentor_torpedo_timer <= 1e-9:
            x, y = self.man_x + MENTOR_W / 2, self.man_y + MENTOR_H / 2
            for player in self.alive():
                target = self._attack_target(player.id)
                if not target.connected:
                    continue
                tx, ty = target.center
                self.torpedoes.append(Torpedo(x, y, math.atan2((ty - y) * 2, tx - x), target.id))
            self.mentor_torpedo_timer = self.settings.mentor_torpedo_interval

    def _mentor_health_bursts(self) -> None:
        if self.boss_hp <= 0:
            return  # Victory clears the arena; no posthumous attack.
        while self.mentor_bursts < 4 and self.boss_hp * 5 <= self.boss_max_hp * (4 - self.mentor_bursts):
            self.mentor_bursts += 1
            x, y = self.man_x + MENTOR_W / 2, self.man_y + MENTOR_H / 2
            self.torpedoes.extend(Torpedo(x, y, math.atan2(dy * 2, dx)) for dx, dy in DIRECTIONS)

    def _tick_mentor(self, dt: float) -> None:
        if not self.alive() or self.boss_hp <= 0:
            self._resolve_round()
            return
        self._prepare_mentor_attacks()
        previous = {p.id: (p.x, p.y) for p in self.alive()}
        previous_bosses = ((self.man_x, self.man_y), (self.bruno_x, self.bruno_y))
        prey = self._closest_fly((self.man_x + MENTOR_W / 2, self.man_y + MENTOR_H / 2))
        tx, ty = prey.center
        dx, dy = tx - self.man_x - MENTOR_W / 2, ty - self.man_y - MENTOR_H / 2
        distance = math.hypot(dx, dy * 2)
        old_x, old_y = self.man_x, self.man_y
        factor = min(1.0, self.man_speed * self._boss_slow() * dt / distance) if distance else 0.0
        self.man_x = max(0.0, min(W - MENTOR_W, self.man_x + dx * factor))
        self.man_y = max(0.0, min(H - MENTOR_H, self.man_y + dy * factor))
        travel = math.hypot(self.man_x - old_x, (self.man_y - old_y) * 2)
        self.man_moving = travel > 1e-9
        self.walk_distance += travel
        self._move_flies(dt)
        self._move_balls(dt, previous_bosses)
        if self.boss_hp <= 0:
            self._resolve_round()
            return
        if self.mentor_beam_state == "active":
            self._damage_mentor_beams(previous)
        self._move_torpedoes(dt, previous)
        self._drain_mentor_money(dt, previous, previous_bosses[0])
        self.mentor_beam_timer = max(0.0, self.mentor_beam_timer - dt)
        self.mentor_torpedo_timer = max(0.0, self.mentor_torpedo_timer - dt)
        self._resolve_round()
        self._prepare_mentor_attacks()

    def _drain_mentor_money(self, dt: float, previous: dict[int, tuple[float, float]],
                            previous_boss: tuple[float, float]) -> None:
        self.mentor_money_particles = [(x, y, at) for x, y, at in self.mentor_money_particles
                                       if self.elapsed - at < MENTOR_MONEY_PARTICLE_SECONDS]
        if self.phase != PLAYING or self.boss_hp <= 0:
            return
        rate, radius = self.settings.mentor_money_rate, self.settings.mentor_money_radius
        charges = {}
        for p in self.alive():
            if not p.connected or p.dash_remaining > 0 or rate <= 0:
                continue
            px, py = previous.get(p.id, (p.x, p.y))
            # Relative center paths, in screen units, give exact time inside the circle.
            ax = px + FLY_W // 2 - previous_boss[0] - MENTOR_W / 2
            ay = (py + FLY_H // 2 - previous_boss[1] - MENTOR_H / 2) * 2
            bx = p.x + FLY_W // 2 - self.man_x - MENTOR_W / 2
            by = (p.y + FLY_H // 2 - self.man_y - MENTOR_H / 2) * 2
            dx, dy = bx - ax, by - ay
            a, b, c = dx * dx + dy * dy, 2 * (ax * dx + ay * dy), ax * ax + ay * ay - radius * radius
            if a <= 1e-18:
                exposure = 1.0 if c <= 0 else 0.0
            else:
                discriminant = b * b - 4 * a * c
                if discriminant <= 0:
                    exposure = 0.0
                else:
                    root = math.sqrt(discriminant)
                    exposure = max(0.0, min(1.0, (-b + root) / (2 * a)) - max(0.0, (-b - root) / (2 * a)))
            charge = (self.mentor_money_charge.get(p.id, 0.0) if c <= 0 else 0.0) + exposure * dt * rate
            pulses = math.floor(charge + 1e-9)
            for _ in range(pulses):
                origin = (self.man_x + MENTOR_W / 2, self.man_y + MENTOR_H / 2)
                endpoint = p.center
                steps = max(1, math.ceil(math.hypot(endpoint[0] - origin[0], (endpoint[1] - origin[1]) * 2)))
                cells = [(math.floor(origin[0] + (endpoint[0] - origin[0]) * i / steps),
                          math.floor(origin[1] + (endpoint[1] - origin[1]) * i / steps)) for i in range(steps + 1)]
                if self._class_intercepts(cells, projectile=False):
                    continue
                if not self._damage(p, self.wave_value(.5, "mentor_money_damage"), f"IT MENTOR высосал деньги у {p.name}"):
                    break
                self.mentor_money_particles.append((p.x + FLY_W // 2, p.y + FLY_H // 2, self.elapsed))
            if p.alive and bx * bx + by * by <= radius * radius:
                charges[p.id] = max(0.0, charge - pulses)
        self.mentor_money_charge = charges

    def _damage_mentor_beams(self, previous: dict[int, tuple[float, float]]) -> None:
        horizontal = self.mentor_beam_axis == "horizontal"
        centers = [((H if horizontal else W) * k / 4) for k in (1, 2, 3)]
        radius = self.settings.mentor_beam_thickness / (4 if horizontal else 2)
        for p in self.alive():
            if (self.elapsed + 1e-9 < self.mentor_beam_next_hit.get(p.id, 0.0) or
                    p.dash_remaining > 0):
                continue
            x, y = previous.get(p.id, (p.x, p.y))
            # Sweep the occupied fly cells, including fast crossings of a narrow strip.
            for row, (left, right) in enumerate(FLY_ROW_SPANS):
                start = y + row if horizontal else x + left
                end = p.y + row if horizontal else p.x + left
                extent = 1 if horizontal else right - left + 1
                if any(min(start, end) < center + radius and max(start, end) + extent > center - radius
                       for center in centers):
                    if self._damage(p, self.scaled_setting("mentor_beam_damage"), f"IT MENTOR's beams hit {p.name}"):
                        self.mentor_beam_next_hit[p.id] = self.elapsed + MENTOR_BEAM_HIT_INTERVAL
                    break

    def _move_torpedoes(self, dt: float, previous: dict[int, tuple[float, float]]) -> None:
        dt *= self._world_slow()
        kept = []
        for torpedo in self.torpedoes:
            old_angle = torpedo.angle
            target = self._attack_target(torpedo.target_id)
            if target is not None and target.alive and target.connected:
                tx, ty = target.center
                desired = math.atan2((ty - torpedo.y) * 2, tx - torpedo.x)
                turn = (desired - torpedo.angle + math.pi) % math.tau - math.pi
                limit = TORPEDO_TURN_RATE * dt
                torpedo.angle += max(-limit, min(limit, turn))
            vx = math.cos(torpedo.angle) * self.settings.mentor_torpedo_speed
            vy = math.sin(torpedo.angle) * self.settings.mentor_torpedo_speed / 2
            end_x, end_y = torpedo.x + vx * dt, torpedo.y + vy * dt
            alive = self.alive()
            rotation_travel = TORPEDO_RADIUS * abs(torpedo.angle - old_angle)
            left, top, right, bottom = _torpedo_geometry(old_angle)[1]
            # Enclose the entire translation and rotation, including raster rounding.
            # A sprite point can move at most radius * angle in screen units.
            pad_x, pad_y = math.ceil(rotation_travel) + 1, math.ceil(rotation_travel / 2) + 1
            left += math.floor(min(torpedo.x, end_x)) - pad_x
            right += math.floor(max(torpedo.x, end_x)) + pad_x
            top += math.floor(min(torpedo.y, end_y)) - pad_y
            bottom += math.floor(max(torpedo.y, end_y)) + pad_y
            candidates = []
            for p in alive:
                if p.dash_remaining > 0:
                    continue
                old_x, old_y = previous.get(p.id, (p.x, p.y))
                if (right < min(int(old_x), int(p.x)) or
                        left > max(int(old_x), int(p.x)) + FLY_W - 1 or
                        bottom < min(int(old_y), int(p.y)) or
                        top > max(int(old_y), int(p.y)) + FLY_H - 1):
                    continue
                candidates.append((p, old_x, old_y))
            consumed = False
            lightning_active = any(self._weapon_kind(p, getattr(self, "_step_started_at", self.elapsed)) == "lightning" and
                                   self._beam_firing(p, getattr(self, "_step_started_at", self.elapsed)) for p in alive)
            class_protection = False
            for p in alive:
                if not (p.class_id == "armored" and p.skills.q_until > self.elapsed or self._queen_defending(p)):
                    continue
                ox, oy = previous.get(p.id, (p.x, p.y))
                # Broad-phase also encloses defensive arcs and the protective swarm.
                if (right >= min(ox, p.x) - 14 and left <= max(ox, p.x) + FLY_W + 14 and
                        bottom >= min(oy, p.y) - 7 and top <= max(oy, p.y) + FLY_H + 7):
                    class_protection = True
                    break
            if not candidates and not lightning_active and not class_protection:
                if any(0 <= col < W and 0 <= row < H for col, row, _ in torpedo.cells(end_x, end_y)):
                    torpedo.x, torpedo.y = end_x, end_y
                    kept.append(torpedo)
                continue
            player_travel = max((math.hypot(p.x - previous.get(p.id, (p.x, p.y))[0],
                                            (p.y - previous.get(p.id, (p.x, p.y))[1]) * 2)
                                 for p in alive), default=0.0)
            steps = max(1, math.ceil((self.settings.mentor_torpedo_speed * dt + player_travel + rotation_travel) * 2))
            for i in range(steps + 1):
                progress = i / steps
                cells = torpedo.cells(torpedo.x + vx * dt * progress, torpedo.y + vy * dt * progress,
                                      old_angle + (torpedo.angle - old_angle) * progress)
                if self._class_intercepts(((c, r) for c, r, _ in cells), progress, previous):
                    consumed = True
                    break
                if self._lightning_intercepts(((c, r) for c, r, _ in cells), progress, previous):
                    consumed = True
                    break
                for p, old_x, old_y in candidates:
                    px = int(old_x + (p.x - old_x) * progress)
                    py = int(old_y + (p.y - old_y) * progress)
                    for col, row, _ in cells:
                        r = row - py
                        if 0 <= r < FLY_H:
                            left, right = FLY_ROW_SPANS[r]
                            if px + left <= col <= px + right:
                                self._damage(p, self.scaled_setting("mentor_torpedo_damage"), f"IT MENTOR's torpedo hit {p.name}")
                                consumed = True
                                break
                    if consumed:
                        break
                if consumed:
                    break
            if not consumed and any(0 <= col < W and 0 <= row < H for col, row, _ in torpedo.cells(end_x, end_y)):
                torpedo.x, torpedo.y = end_x, end_y
                kept.append(torpedo)
        self.torpedoes = kept

    # ---- @krios2146 ---------------------------------------------------

    def _stop_krios_attacks(self) -> None:
        self.krios_texts.clear()
        self.krios_drones.clear()
        self.krios_guitars.clear()
        self.krios_gifts.clear()
        self.krios_gift_timer = GIFT_INTERVAL
        self.krios_flash_kind = ""
        self.krios_flash_until = 0.0
        self.krios_guitar_state = "idle"
        self.krios_guitar_timer = 0.0
        self.krios_guitar_angle = 0.0
        self.krios_guitar_start_angle = 0.0
        self.krios_guitar_target_angle = 0.0
        self.krios_guitar_target = None
        self.krios_guitar_hit_players.clear()
        self.krios_guitar_queue.clear()
        self.krios_shield_side = "right"
        self.krios_shield_timer = SHIELD_SWITCH
        self.krios_shield_hit = 0.0
        self.krios_brunos.clear()
        self.krios_explosions.clear()
        self.krios_ult_state = "idle"
        self.krios_ult_timer = 0.0
        self.krios_ult_kind = self._krios_config()["ult"]
        self.krios_hair_state = "idle"
        self.krios_hair_timer = 0.0
        self.krios_hair_angle = 0.0
        self.krios_hair_next_hit.clear()
        self.krios_text_timer = 0.0
        self.krios_sword_state = "idle"
        self.krios_sword_timer = 0.0
        self.krios_sword_cooldown = 0.0
        self.krios_sword_angle = 0.0
        self.krios_sword_start_angle = 0.0
        self.krios_sword_mode = "slash"
        self.krios_sword_spin_direction = 1
        self.krios_sword_target = None
        self.krios_sword_hit_players.clear()
        self.krios_jump_timer = 0.0
        self.krios_jump_remaining = 0.0
        self.krios_jump_from = (self.man_x, self.man_y)
        self.krios_jump_to = (self.man_x, self.man_y)
        self.krios_bruno_timer = 0.0
        self.krios_bruno_fired = False
        if self.bruno_flyby:
            self.bruno_active = False
            self.bruno_flyby = False

    def _krios_config(self) -> dict:
        return KRIOS_PHASES[self.krios_phase]

    def _krios_frenzy(self) -> float:
        return self.settings.krios_frenzy_multiplier if self._krios_config().get("frenzy") else 1.0

    def _krios_ult_snapshot(self) -> dict:
        config = self._krios_config()
        kind = config["ult"]
        if kind == "hair":
            state, timer = self.krios_hair_state, self.krios_hair_timer
        elif kind == "sword":
            state = self.krios_sword_state
            timer = (self.krios_sword_timer if state != "idle"
                     else self.krios_sword_cooldown)
        elif kind == "guitar":
            state = self.krios_guitar_state
            timer = (self.krios_guitar_timer if state != "idle"
                     else self.krios_ult_timer)
        else:
            state, timer = self.krios_ult_state, self.krios_ult_timer
        return {"kind": kind, "name": config["ult_name"], "state": state,
                "timer": round(max(0.0, timer), 3)}

    def _krios_ult_interval(self) -> float:
        if self._krios_config()["ult"] == "drones":
            return self.settings.krios_drone_interval
        return self.settings.krios_ult_interval

    def _krios_flash(self, kind: str, duration: float = .5) -> None:
        self.krios_flash_kind = kind
        self.krios_flash_until = self.elapsed + duration

    def _heal_krios(self, amount: float) -> None:
        """Heal the boss past its maximum: the phase does not regress on overheal."""
        if amount <= 0 or self.boss_hp <= 0 or self.phase != PLAYING:
            return
        self.boss_hp = round(self.boss_hp + amount, 6)
        self._krios_flash("heal")

    def _spawn_krios_gift(self) -> None:
        kind = {1: "draft", 2: "money", 3: "job"}.get(self.krios_phase)
        if kind is None:
            return
        if kind == "money":
            x = KRIOS_MENTOR_POS[0] + self.rng.uniform(2, 8)
            y = KRIOS_MENTOR_POS[1] + self.rng.uniform(2, 5)
        else:
            side = self.rng.choice(("left", "right", "top", "bottom"))
            if side == "left":
                x, y = 1.0, self.rng.uniform(3, H - 6)
            elif side == "right":
                x, y = W - 2.0, self.rng.uniform(3, H - 6)
            elif side == "top":
                x, y = self.rng.uniform(3, W - 8), 1.0
            else:
                x, y = self.rng.uniform(3, W - 8), H - 4.0
        self.krios_gifts.append(KriosGift(x, y, kind, self.elapsed))

    def _move_krios_gifts(self, dt: float) -> None:
        kept = []
        center = (self.man_x + KRIOS_W / 2, self.man_y + KRIOS_H / 2)
        for gift in self.krios_gifts:
            if self.elapsed - gift.born_at > GIFT_LIFETIME:
                continue
            cells = gift.cells()
            if self._krios_beam_intercepts([(col, row) for col, row, _ in cells]):
                self._explode_krios(gift.x, gift.y)
                continue
            dx = center[0] - gift.x
            dy = (center[1] - gift.y) * 2
            distance = math.hypot(dx, dy)
            step = GIFT_SPEED * dt
            heal = max(1, round(self.boss_max_hp * GIFT_HEAL[gift.kind]))
            if distance <= max(step, 2.0):
                self._heal_krios(heal)
                continue
            gift.x += dx / distance * step
            gift.y += dy / distance * step / 2
            if (self.man_x <= gift.x <= self.man_x + KRIOS_W and
                    self.man_y <= gift.y <= self.man_y + KRIOS_H):
                self._heal_krios(heal)
                continue
            kept.append(gift)
        self.krios_gifts = kept

    def _advance_krios_phase(self) -> None:
        if self.boss_hp <= 0:
            if self.krios_phase == 4:
                # Never lose the final phase to a killing blow at the last threshold.
                self.krios_phase = 5
                self.krios_chocolate = True
                self.boss_hp = 1
                self._stop_krios_attacks()
                self._begin_scene("krios_chocolate")
            return
        target = phase_for_health(self.boss_hp, self.boss_max_hp)
        if target <= self.krios_phase:
            return
        self.krios_phase = target
        self.krios_chocolate = target == 5
        self._stop_krios_attacks()
        scene = self._krios_config().get("scene")
        if scene:
            self._begin_scene(scene)

    def _tick_krios_scene(self, dt: float) -> bool:
        if not self.scene.startswith("krios_"):
            return False
        if not self.alive():
            self._resolve_round()
            return True
        self.timer = max(0.0, self.timer - dt)
        if self.timer > 1e-9:
            return True
        self.phase = PLAYING
        self.scene = self.message = ""
        self._stop_krios_attacks()
        self.krios_text_timer = .6
        self.krios_ult_timer = max(.1, self._krios_ult_interval() / self._krios_frenzy())
        self.krios_bruno_timer = max(.1, self.settings.krios_bruno_interval / self._krios_frenzy())
        self.krios_jump_timer = JUMP_INTERVAL
        self.krios_hair_timer = max(.1, self.settings.krios_hair_interval / self._krios_frenzy())
        return True

    def _krios_step_limit(self, step: float) -> float:
        self._prepare_krios_attacks()
        config = self._krios_config()
        step = min(step, 1 / 30)
        timers = [self.krios_text_timer]
        if config["ult"] in ("guitar", "guitars", "linkedin", "drones"):
            timers.append(self.krios_guitar_timer if config["ult"] == "guitar" and
                          self.krios_guitar_state != "idle" else self.krios_ult_timer)
        elif config["ult"] == "hair":
            timers.append(self.krios_hair_timer)
        if config["sword"]:
            timers.append(self.krios_sword_timer if self.krios_sword_state != "idle"
                          else self.krios_sword_cooldown)
        timers.append(self.krios_jump_remaining if self.krios_jump_remaining > 0
                      else self.krios_jump_timer)
        for timer in timers:
            if timer > 1e-9:
                step = min(step, timer)
        return max(1e-9, step)

    def _prepare_krios_attacks(self) -> None:
        if self.phase != PLAYING or not self.alive() or self.boss_hp <= 0:
            return
        config = self._krios_config()
        frenzy = self._krios_frenzy()
        self.krios_ult_kind = config["ult"]
        interval = max(.05, self.settings.krios_text_interval * config["text_interval"] / frenzy)
        if config.get("texts", True):
            while self.krios_text_timer <= 1e-9:
                self._spawn_krios_text()
                self.krios_text_timer += interval
        else:
            self.krios_text_timer = max(.1, interval)
        if config["ult"] == "guitar":
            self._prepare_krios_guitar()
        elif config["ult"] in ("guitars", "linkedin", "drones"):
            ult_interval = max(.1, self._krios_ult_interval() / frenzy)
            while self.krios_ult_timer <= 1e-9:
                if self.krios_ult_state == "idle":
                    self.krios_ult_state = "warning"
                    self.krios_ult_timer = ULT_WARNING
                else:
                    self._spawn_krios_ult()
                    self.krios_ult_state = "idle"
                    self.krios_ult_timer = ult_interval
        elif config["ult"] == "hair":
            while self.krios_hair_timer <= 1e-9:
                if self.krios_hair_state == "idle":
                    self.krios_hair_state = "warning"
                    self.krios_hair_timer = self.settings.krios_hair_warning
                    self.krios_hair_angle = 0.0
                    self.krios_hair_next_hit.clear()
                elif self.krios_hair_state == "warning":
                    self.krios_hair_state = "active"
                    self.krios_hair_timer = self.settings.krios_hair_duration
                    self.krios_hair_next_hit.clear()
                else:
                    self.krios_hair_state = "idle"
                    self.krios_hair_timer = max(.1, self.settings.krios_hair_interval / frenzy)
        if config["sword"]:
            self._prepare_krios_sword()

    def _spawn_krios_ult(self) -> None:
        kind = self._krios_config()["ult"]
        if kind == "drones":
            self._spawn_krios_drones()
        elif kind == "guitars":
            self._spawn_krios_guitars()
        elif kind == "linkedin":
            for _ in range(self.settings.krios_ult_count):
                self._spawn_krios_text("linkedin")

    def _spawn_krios_text(self, kind: str | None = None) -> None:
        catalogs = self._krios_config()["catalogs"]
        if kind is None:
            kinds = [entry[0] for entry in catalogs]
            weights = [entry[2] for entry in catalogs]
            kind = self.rng.choices(kinds, weights=weights)[0]
            lines = next(entry[1] for entry in catalogs if entry[0] == kind)
        else:
            lines = LINKEDIN_SUBSCRIPTIONS if kind == "linkedin" else JAVA_ADVICE
        text = self.rng.choice(lines)
        edge = self.rng.randrange(4)
        half = len(text) / 2
        if edge == 0:
            x, y = -half, self.rng.uniform(3, H - 3)
            tx, ty = W + half, self.rng.uniform(3, H - 3)
        elif edge == 1:
            x, y = W + half, self.rng.uniform(3, H - 3)
            tx, ty = -half, self.rng.uniform(3, H - 3)
        elif edge == 2:
            x, y = self.rng.uniform(4, W - 4), -1.0
            tx, ty = self.rng.uniform(4, W - 4), H + 1.0
        else:
            x, y = self.rng.uniform(4, W - 4), H + 1.0
            tx, ty = self.rng.uniform(4, W - 4), -1.0
        dx, dy = tx - x, ty - y
        distance = math.hypot(dx, dy * 2) or 1.0
        speed = (self.settings.krios_text_speed * self._krios_config()["text_speed"]
                 * self._krios_frenzy())
        self.krios_texts.append(KriosText(text, float(x), float(y),
                                          dx / distance * speed, dy / distance * speed, kind))

    def _spawn_krios_drones(self) -> None:
        x, y = self.man_x + KRIOS_W / 2, self.man_y + 10
        targets = self._attack_targets()
        if not targets:
            return
        for i in range(self.settings.krios_ult_count):
            player = targets[i % len(targets)]
            tx, ty = player.center
            angle = math.atan2((ty - y) * 2, tx - x) + self.rng.uniform(-.12, .12)
            self.krios_drones.append(KriosDrone(x, y, angle, player.id, self.elapsed, "geran"))
        for i in range(max(2, self.settings.krios_ult_count * 2)):
            direction = self.rng.choice((-1, 1))
            sx = 0.0 if direction > 0 else W - 1
            sy = self.rng.uniform(4, H - 4)
            self.krios_drones.append(KriosDrone(
                sx, sy, 0.0 if direction > 0 else math.pi, None, self.elapsed, "shahed"))

    def _spawn_krios_guitars(self) -> None:
        x, y = self.man_x + KRIOS_W / 2, self.man_y + 10
        speed = (self.settings.krios_text_speed * self._krios_config()["text_speed"]
                 * self._krios_frenzy())
        for _ in range(self.settings.krios_ult_count):
            angle = self.rng.uniform(0, math.tau)
            self.krios_guitars.append(KriosGuitar(
                x, y, angle, math.cos(angle) * speed, math.sin(angle) * speed / 2,
                self.elapsed))

    def _krios_hair_cells(self, angle: float | None = None, radius: float | None = None):
        if self.krios_hair_state == "idle" and radius is None:
            return []
        angle = self.krios_hair_angle if angle is None else angle
        if radius is None:
            radius = self.settings.krios_hair_radius
            if self.krios_hair_state == "warning":
                radius *= .4
        cx, cy = self.man_x + KRIOS_W / 2, self.man_y + HAIR_HEAD_ROW
        cells = {}
        steps = max(2, math.ceil(radius))
        for strand in range(HAIR_STRANDS):
            heading = angle + strand * math.tau / HAIR_STRANDS
            glyph = ("-", "\\", "|", "/")[round(heading / (math.pi / 4)) % 4]
            for i in range(steps + 1):
                distance = 3 + (radius - 3) * i / steps
                col = math.floor(cx + math.cos(heading) * distance + .5)
                row = math.floor(cy + math.sin(heading) * distance / 2 + .5)
                if 0 <= col < W and 0 <= row < H:
                    cells[col, row] = glyph
        return [(col, row, glyph) for (col, row), glyph in cells.items()]

    def _update_krios_hair(self, dt: float, previous: dict[int, tuple[float, float]]) -> None:
        if self.krios_hair_state == "idle":
            self.krios_hair_timer = max(0.0, self.krios_hair_timer - dt)
            return
        if self.krios_hair_state == "warning":
            self.krios_hair_timer = max(0.0, self.krios_hair_timer - dt)
            return
        frenzy = self._krios_frenzy()
        old_angle = self.krios_hair_angle
        travel = self.settings.krios_hair_speed * frenzy * dt
        self.krios_hair_angle = (old_angle + travel) % math.tau
        self.krios_hair_timer = max(0.0, self.krios_hair_timer - dt)
        player_travel = max((math.hypot(p.x - previous.get(p.id, (p.x, p.y))[0],
                                        (p.y - previous.get(p.id, (p.x, p.y))[1]) * 2)
                             for p in self.alive()), default=0.0)
        steps = max(1, math.ceil((abs(travel) * self.settings.krios_hair_radius + player_travel) * 2))
        for i in range(steps + 1):
            t = i / steps
            angle = old_angle + travel * t
            cells = self._krios_hair_cells(angle, self.settings.krios_hair_radius)
            for player in self.alive():
                if (player.dash_remaining > 0 or
                        self.krios_hair_next_hit.get(player.id, 0.0) > self.elapsed + 1e-9):
                    continue
                px, py = previous.get(player.id, (player.x, player.y))
                px += (player.x - px) * t
                py += (player.y - py) * t
                if self._cells_hit_fly(cells, px, py):
                    if self._damage(player, self.settings.krios_hair_damage,
                                    f"Волосы {KRIOS_NAME}: {player.name}"):
                        self.krios_hair_next_hit[player.id] = self.elapsed + HAIR_HIT_INTERVAL
                    if self.phase != PLAYING:
                        return

    def _move_krios_texts(self, dt: float, previous: dict[int, tuple[float, float]]) -> None:
        dt *= self._world_slow()
        kept = []
        for text in self.krios_texts:
            text.age += dt
            old_x, old_y = text.x, text.y
            new_x, new_y = old_x + text.vx * dt, old_y + text.vy * dt
            player_travel = max((math.hypot(p.x - previous.get(p.id, (p.x, p.y))[0],
                                            (p.y - previous.get(p.id, (p.x, p.y))[1]) * 2)
                                 for p in self.alive()), default=0.0)
            steps = max(1, math.ceil((abs(text.vx * dt) + abs(text.vy * dt) * 2 + player_travel) * 2))
            consumed = False
            for i in range(steps + 1):
                t = i / steps
                x = old_x + (new_x - old_x) * t
                y = old_y + (new_y - old_y) * t
                cells = text.cells(x, y)
                pairs = [(col, row) for col, row, _ in cells]
                if (self._shield_blocks(pairs, t, previous) or
                        self._lightning_intercepts(pairs, t, previous)):
                    consumed = True
                    break
                for player in self.alive():
                    if player.id in text.hit_players or player.dash_remaining > 0:
                        continue
                    px, py = previous.get(player.id, (player.x, player.y))
                    if self._cells_hit_fly(cells, px + (player.x - px) * t, py + (player.y - py) * t):
                        if self._damage(player, self.settings.krios_text_damage,
                                        f"{text.text}: {player.name}"):
                            text.hit_players.add(player.id)
                        if self.phase != PLAYING:
                            return
            if consumed:
                continue
            text.x, text.y = new_x, new_y
            if text.on_screen():
                text.seen = True
            if text.seen and not text.on_screen():
                continue
            if text.age < 20:
                kept.append(text)
        self.krios_texts = kept

    def _move_krios_guitars(self, dt: float, previous: dict[int, tuple[float, float]]) -> None:
        dt *= self._world_slow()
        kept = []
        for guitar in self.krios_guitars:
            if self.elapsed - guitar.born_at > 20:
                continue
            old_x, old_y, old_angle = guitar.x, guitar.y, guitar.angle
            guitar.angle = (guitar.angle + 6.0 * dt) % math.tau
            new_x, new_y = old_x + guitar.vx * dt, old_y + guitar.vy * dt
            player_travel = max((math.hypot(p.x - previous.get(p.id, (p.x, p.y))[0],
                                            (p.y - previous.get(p.id, (p.x, p.y))[1]) * 2)
                                 for p in self.alive()), default=0.0)
            travel = math.hypot(guitar.vx * dt, guitar.vy * dt * 2) + player_travel
            steps = max(1, math.ceil(travel * 2))
            consumed = False
            for i in range(steps + 1):
                t = i / steps
                x = old_x + (new_x - old_x) * t
                y = old_y + (new_y - old_y) * t
                cells = guitar.cells(x, y, old_angle + (guitar.angle - old_angle) * t)
                pairs = [(col, row) for col, row, _ in cells]
                if (self._shield_blocks(pairs, t, previous) or
                        self._lightning_intercepts(pairs, t, previous)):
                    consumed = True
                    break
                for player in self.alive():
                    if player.dash_remaining > 0:
                        continue
                    px, py = previous.get(player.id, (player.x, player.y))
                    if self._cells_hit_fly(cells, px + (player.x - px) * t, py + (player.y - py) * t):
                        self._damage(player, self.settings.krios_text_damage,
                                     f"Гитара {KRIOS_NAME}: {player.name}")
                        consumed = True
                        break
                if consumed or self.phase != PLAYING:
                    break
            if self.phase != PLAYING:
                return
            if consumed:
                continue
            guitar.x, guitar.y = new_x, new_y
            if any(0 <= col < W and 0 <= row < H for col, row, _ in guitar.cells()):
                kept.append(guitar)
        self.krios_guitars = kept

    def _explode_krios(self, x: float, y: float) -> None:
        self.krios_explosions.append({"x": x, "y": y, "until": self.elapsed + .45})

    def _krios_ball_hits_drone(self, x: float, y: float, end_x: float, end_y: float):
        steps = max(1, math.ceil(math.hypot(end_x - x, (end_y - y) * 2) * 2))
        for drone in list(self.krios_drones):
            cells = {(col, row) for col, row, _ in drone.cells()}
            for i in range(steps + 1):
                t = i / steps
                col = math.floor(x + (end_x - x) * t)
                row = math.floor(y + (end_y - y) * t)
                if (col, row) in cells:
                    return drone
        return None

    def _segment_hits_cells(self, x: float, y: float, end_x: float, end_y: float, cells) -> bool:
        steps = max(1, math.ceil(math.hypot(end_x - x, (end_y - y) * 2) * 2))
        targets = {(col, row) for col, row, _ in cells}
        for i in range(steps + 1):
            t = i / steps
            col = math.floor(x + (end_x - x) * t)
            row = math.floor(y + (end_y - y) * t)
            if (col, row) in targets:
                return True
        return False

    def _krios_ball_hits_gift(self, x: float, y: float, end_x: float, end_y: float):
        for gift in list(self.krios_gifts):
            if self._segment_hits_cells(x, y, end_x, end_y, gift.cells()):
                return gift
        return None

    def _krios_ball_hits_bruno(self, x: float, y: float, end_x: float, end_y: float):
        shape = ((0, 0), (BRUNO_W, 0), (BRUNO_W, BRUNO_H), (0, BRUNO_H))
        for bruno in list(self.krios_brunos):
            if bruno.hp <= 0:
                continue
            if segment_polygon_hit(x - bruno.x, y - bruno.y,
                                   end_x - bruno.x, end_y - bruno.y, shape) is not None:
                return bruno
        return None

    def _krios_shield_polygon(self):
        if self.krios_phase != 5:
            return None
        height = KRIOS_H - 4
        x0 = -3 if self.krios_shield_side == "left" else KRIOS_W
        return ((x0, 2), (x0 + 2, 2), (x0 + 2, 2 + height), (x0, 2 + height))

    def _krios_shield_cells(self):
        if self.krios_phase != 5 or self.boss_hp <= 0:
            return []
        x0 = (int(self.man_x) - 3 if self.krios_shield_side == "left"
              else int(self.man_x) + KRIOS_W)
        top = int(self.man_y) + 2
        height = KRIOS_H - 4
        cells = [(x0, top, "."), (x0 + 1, top, ".")]
        for row in range(top + 1, top + height - 1):
            cells.append((x0, row, "#"))
            cells.append((x0 + 1, row, "#"))
        cells.append((x0, top + height - 1, "'"))
        cells.append((x0 + 1, top + height - 1, "'"))
        return [(col, row, glyph) for col, row, glyph in cells
                if 0 <= col < W and 0 <= row < H]

    def _krios_beam_intercepts(self, cells, fraction=1.0, previous=None):
        at = getattr(self, "_step_started_at", self.elapsed)
        players = [p for p in self.alive()
                   if self._weapon_kind(p, at) in BEAM_WEAPONS and self._beam_firing(p, at)]
        rays = self._lightning_rays(fraction, previous, players)
        return self._lightning_intercepts(cells, fraction, previous, rays=rays)

    def _move_krios_drones(self, dt: float, previous: dict[int, tuple[float, float]]) -> None:
        dt *= self._world_slow()
        frenzy = self._krios_frenzy()
        kept = []
        for drone in self.krios_drones:
            if self.elapsed - drone.born_at > DRONE_LIFETIME:
                continue
            shahed = drone.kind == "shahed"
            target = self._attack_target(drone.target_id)
            if not shahed and (target is None or not target.alive or not target.connected):
                target = self._closest_fly((drone.x, drone.y))
                drone.target_id = target.id if target else None
            if not shahed and target is not None:
                tx, ty = target.center
                desired = math.atan2((ty - drone.y) * 2, tx - drone.x)
                turn = (desired - drone.angle + math.pi) % math.tau - math.pi
                limit = DRONE_TURN_RATE * frenzy * dt
                drone.angle += max(-limit, min(limit, turn))
            old_x, old_y = drone.x, drone.y
            speed = self.settings.krios_drone_speed * frenzy * (1.6 if shahed else 1.0)
            vx, vy = math.cos(drone.angle) * speed, math.sin(drone.angle) * speed / 2
            new_x, new_y = old_x + vx * dt, old_y + vy * dt
            player_travel = max((math.hypot(p.x - previous.get(p.id, (p.x, p.y))[0],
                                            (p.y - previous.get(p.id, (p.x, p.y))[1]) * 2)
                                 for p in self.alive()), default=0.0)
            steps = max(1, math.ceil((speed * dt + player_travel) * 2))
            consumed = False
            for i in range(steps + 1):
                t = i / steps
                x = old_x + (new_x - old_x) * t
                y = old_y + (new_y - old_y) * t
                cells = drone.cells(x, y)
                if self._krios_beam_intercepts([(col, row) for col, row, _ in cells], t, previous):
                    consumed = True
                    break
                for player in self.alive():
                    if player.dash_remaining > 0:
                        continue
                    px, py = previous.get(player.id, (player.x, player.y))
                    if self._cells_hit_fly(cells, px + (player.x - px) * t, py + (player.y - py) * t):
                        self._damage(player, self.settings.krios_drone_damage,
                                     f"Иранский дрон {KRIOS_NAME}: {player.name}")
                        consumed = True
                        break
                if consumed:
                    break
            if consumed:
                self._explode_krios(drone.x, drone.y)
                continue
            if self.elapsed - drone.born_at > DRONE_LIFETIME:
                continue
            drone.x, drone.y = new_x, new_y
            if any(0 <= col < W and 0 <= row < H for col, row, _ in drone.cells()):
                kept.append(drone)
        self.krios_drones = kept

    def _krios_guitar_cells(self, angle: float | None = None):
        angle = self.krios_guitar_angle if angle is None else angle
        hand_x, hand_y = self.man_x + KRIOS_W - 4, self.man_y + 10
        cells = {}
        length = GUITAR_RANGE - 4
        steps = max(2, math.ceil(length * 2))
        glyph = ("-", "\\", "|", "/")[round(angle / (math.pi / 4)) % 4]
        for i in range(steps + 1):
            distance = length * i / steps
            col = math.floor(hand_x + math.cos(angle) * distance + .5)
            row = math.floor(hand_y + math.sin(angle) * distance / 2 + .5)
            if 0 <= col < W and 0 <= row < H:
                cells[col, row] = glyph
        # A real guitar body at the end of the swing; the neck points back to the hand.
        body_x = hand_x + math.cos(angle) * length
        body_y = hand_y + math.sin(angle) * length / 2
        for col, row, glyph in glyph_cells(GUITAR_ART, body_x, body_y):
            if 0 <= col < W and 0 <= row < H:
                cells[col, row] = glyph
        return [(col, row, glyph) for (col, row), glyph in cells.items()]

    def _prepare_krios_guitar(self) -> None:
        if self.krios_guitar_state != "idle" or self.krios_ult_timer > 1e-9:
            return
        targets = sorted(self._attack_targets(), key=lambda p: math.hypot(
            p.center[0] - (self.man_x + KRIOS_W / 2),
            (p.center[1] - (self.man_y + KRIOS_H / 2)) * 2))
        if not targets:
            return
        self.krios_guitar_queue = [t.id for t in targets[1:]]
        self.krios_guitar_target = targets[0].id
        self.krios_guitar_hit_players.clear()
        self.krios_guitar_angle = -math.pi / 2
        self.krios_guitar_start_angle = self.krios_guitar_angle
        self.krios_guitar_target_angle = self.krios_guitar_angle
        self._aim_krios_guitar(targets[0])
        self.krios_guitar_state = "warning"
        self.krios_guitar_timer = .6

    def _aim_krios_guitar(self, target) -> None:
        if target is not None and target.alive and target.connected:
            self.krios_guitar_target_angle = math.atan2(
                (target.center[1] - (self.man_y + 10)) * 2,
                target.center[0] - (self.man_x + KRIOS_W - 4))

    def _start_krios_guitar_hop(self) -> None:
        target = self._attack_target(self.krios_guitar_target)
        if target is None or not target.alive or not target.connected:
            self._next_krios_guitar_target()
            return
        tx, ty = target.center
        self._aim_krios_guitar(target)
        self.krios_guitar_start_angle = -math.pi / 2
        self.krios_guitar_angle = -math.pi / 2
        self.krios_guitar_state = "hop"
        self.krios_guitar_timer = GUITAR_HOP
        self.krios_jump_from = (self.man_x, self.man_y)
        self.krios_jump_to = (
            max(0.0, min(W - KRIOS_W, tx - KRIOS_W - 4)),
            max(0.0, min(H - KRIOS_H, ty - 10)))

    def _next_krios_guitar_target(self) -> None:
        while self.krios_guitar_queue:
            target = self._attack_target(self.krios_guitar_queue.pop(0))
            if target is None or not target.alive or not target.connected:
                continue
            self.krios_guitar_target = target.id
            self._start_krios_guitar_hop()
            return
        self._finish_krios_guitar()

    def _finish_krios_guitar(self) -> None:
        self.krios_guitar_state = "idle"
        self.krios_guitar_target = None
        self.krios_guitar_queue.clear()
        self.krios_guitar_angle = 0.0
        self.krios_ult_timer = max(.1, self._krios_ult_interval() / self._krios_frenzy())

    def _update_krios_guitar(self, dt: float) -> None:
        if self.krios_guitar_state == "idle":
            return
        if self.krios_guitar_state == "warning":
            self.krios_guitar_timer = max(0.0, self.krios_guitar_timer - dt)
            self.krios_guitar_angle = -math.pi / 2
            self._aim_krios_guitar(self._attack_target(self.krios_guitar_target))
            if self.krios_guitar_timer <= 1e-9:
                self._start_krios_guitar_hop()
            return
        if self.krios_guitar_state == "hop":
            self.krios_guitar_timer = max(0.0, self.krios_guitar_timer - dt)
            progress = 1.0 - self.krios_guitar_timer / max(1e-9, GUITAR_HOP)
            smooth = progress * progress * (3.0 - 2.0 * progress)
            self.man_x = (self.krios_jump_from[0] +
                          (self.krios_jump_to[0] - self.krios_jump_from[0]) * smooth)
            self.man_y = (self.krios_jump_from[1] +
                          (self.krios_jump_to[1] - self.krios_jump_from[1]) * smooth)
            self.krios_guitar_angle = -math.pi / 2
            if self.krios_guitar_timer <= 1e-9:
                self.krios_guitar_state = "active"
                self.krios_guitar_timer = .35
                self.krios_guitar_start_angle = -math.pi / 2
                self.krios_guitar_angle = -math.pi / 2
            return
        self.krios_guitar_timer = max(0.0, self.krios_guitar_timer - dt)
        target = self._attack_target(self.krios_guitar_target)
        self._aim_krios_guitar(target)
        progress = max(0.0, min(1.0, 1.0 - self.krios_guitar_timer / .35))
        smooth = progress * progress * (3.0 - 2.0 * progress)
        delta = self.krios_guitar_target_angle - self.krios_guitar_start_angle
        delta = math.atan2(math.sin(delta), math.cos(delta))
        self.krios_guitar_angle = self.krios_guitar_start_angle + delta * smooth
        cells = self._krios_guitar_cells()
        for player in self.alive():
            if player.dash_remaining > 0 or player.id in self.krios_guitar_hit_players:
                continue
            if any(player.touches(col, row) for col, row, _ in cells):
                if self._damage(player, self.settings.krios_text_damage,
                                f"Гитара {KRIOS_NAME}: {player.name}"):
                    self.krios_guitar_hit_players.add(player.id)
                if self.phase != PLAYING:
                    return
        if self.krios_guitar_timer <= 1e-9:
            self._next_krios_guitar_target()

    def _krios_sword_cells(self, angle: float | None = None, thick: bool = False):
        angle = self.krios_sword_angle if angle is None else angle
        hand_x, hand_y = self.man_x + KRIOS_W - 4, self.man_y + 10
        length = self.settings.krios_sword_range
        steps = max(2, math.ceil(length * 2))
        glyph = ("-", "\\", "|", "/")[round(angle / (math.pi / 4)) % 4]
        cells = {}
        for i in range(steps + 1):
            distance = length * i / steps
            col = math.floor(hand_x + math.cos(angle) * distance + .5)
            row = math.floor(hand_y + math.sin(angle) * distance / 2 + .5)
            if 0 <= col < W and 0 <= row < H:
                cells[col, row] = glyph
                if thick and 0 <= col + 1 < W:
                    cells[col + 1, row] = glyph
        # A short cross-guard makes the blade readable next to the hair.
        if 0 <= math.floor(hand_y) < H:
            guard_col = math.floor(hand_x + math.cos(angle) * length * .12 + .5)
            for offset in (-1, 1):
                if 0 <= guard_col + offset < W:
                    cells[guard_col + offset, math.floor(hand_y)] = "|"
        return [(col, row, glyph) for (col, row), glyph in cells.items()]

    def _prepare_krios_sword(self) -> None:
        if self.krios_sword_state != "idle" or self.krios_sword_cooldown > 1e-9:
            return
        prey = self._closest_fly((self.man_x + KRIOS_W / 2, self.man_y + 10))
        if prey is None:
            return
        distance = math.hypot(prey.center[0] - (self.man_x + KRIOS_W / 2),
                              (prey.center[1] - (self.man_y + 10)) * 2)
        if distance > self.settings.krios_sword_range + FLY_W + 4:
            return
        self.krios_sword_target = prey.id
        self.krios_sword_angle = math.atan2(
            (prey.center[1] - (self.man_y + 10)) * 2,
            prey.center[0] - (self.man_x + KRIOS_W - 4))
        self.krios_sword_start_angle = self.krios_sword_angle
        self.krios_sword_mode = self.rng.choice(SWORD_MODES)
        self.krios_sword_spin_direction = self.rng.choice((-1, 1))
        self.krios_sword_state = "warning"
        self.krios_sword_timer = self.settings.krios_sword_warning
        self.krios_sword_hit_players.clear()

    def _update_krios_sword(self, dt: float, previous: dict[int, tuple[float, float]]) -> None:
        if self.krios_sword_state == "idle":
            self.krios_sword_cooldown = max(0.0, self.krios_sword_cooldown - dt)
            return
        if self.krios_sword_state == "warning":
            self.krios_sword_timer = max(0.0, self.krios_sword_timer - dt)
            prey = self._attack_target(self.krios_sword_target)
            if prey is not None and prey.alive and prey.connected and self.krios_sword_timer > 0:
                self.krios_sword_angle = math.atan2(
                    (prey.center[1] - (self.man_y + 10)) * 2,
                    prey.center[0] - (self.man_x + KRIOS_W - 4))
            if self.krios_sword_timer <= 1e-9:
                self.krios_sword_state = "active"
                self.krios_sword_start_angle = self.krios_sword_angle
                duration = max(.1, (SWORD_SPIN if self.krios_sword_mode == "spin" else
                                    SWORD_SWEEP if self.krios_sword_mode == "sweep" else
                                    SWORD_ACTIVE) / self.settings.krios_sword_speed)
                self.krios_sword_timer = duration
                self.krios_sword_hit_players.clear()
            return
        duration = max(.1, (SWORD_SPIN if self.krios_sword_mode == "spin" else
                            SWORD_SWEEP if self.krios_sword_mode == "sweep" else
                            SWORD_ACTIVE) / self.settings.krios_sword_speed)
        old_angle = self.krios_sword_angle
        self.krios_sword_timer = max(0.0, self.krios_sword_timer - dt)
        progress = 1.0 - self.krios_sword_timer / duration
        if self.krios_sword_mode == "spin":
            self.krios_sword_angle = (self.krios_sword_start_angle
                                      + self.krios_sword_spin_direction * progress * math.tau) % math.tau
        elif self.krios_sword_mode == "sweep":
            self.krios_sword_angle = (self.krios_sword_start_angle
                                      + self.krios_sword_spin_direction * progress * math.tau / 3) % math.tau
        else:
            self.krios_sword_angle = self.krios_sword_start_angle
        angle_travel = abs((self.krios_sword_angle - old_angle + math.pi) % math.tau - math.pi)
        delta_angle = (self.krios_sword_angle - old_angle + math.pi) % math.tau - math.pi
        player_travel = max((math.hypot(p.x - previous.get(p.id, (p.x, p.y))[0],
                                        (p.y - previous.get(p.id, (p.x, p.y))[1]) * 2)
                             for p in self.alive()), default=0.0)
        steps = max(1, math.ceil((angle_travel * self.settings.krios_sword_range + player_travel) * 2))
        for i in range(steps + 1):
            t = i / steps
            angle = old_angle + delta_angle * t
            cells = self._krios_sword_cells(angle, thick=self.krios_sword_mode == "thrust")
            for player in self.alive():
                if player.dash_remaining > 0 or player.id in self.krios_sword_hit_players:
                    continue
                px, py = previous.get(player.id, (player.x, player.y))
                if self._cells_hit_fly(cells, px + (player.x - px) * t,
                                       py + (player.y - py) * t):
                    if self._damage(player, self.settings.krios_sword_damage,
                                    f"Меч {KRIOS_NAME}: {player.name}"):
                        self.krios_sword_hit_players.add(player.id)
                    if self.phase != PLAYING:
                        return
        if self.krios_sword_timer <= 1e-9:
            self.krios_sword_state = "idle"
            self.krios_sword_cooldown = max(.1, self.settings.krios_sword_cooldown / self._krios_frenzy())

    def _spawn_krios_brunos(self) -> None:
        speed = BRUNO_SPEED * self._krios_frenzy()
        spawns = (
            ("top", -BRUNO_W, 2.0, speed, 0.0),
            ("bottom", W, H - BRUNO_H - 2.0, -speed, 0.0),
            ("left", 2.0, -BRUNO_H, 0.0, speed / 2),
            ("right", W - BRUNO_W - 2.0, H, 0.0, -speed / 2),
        )
        for side, x, y, vx, vy in spawns:
            self.krios_brunos.append(KriosBruno(
                float(x), float(y), side, vx, vy, self.elapsed))
        self.krios_bruno_timer = 0.0

    def _update_krios_brunos(self, dt: float,
                             previous: dict[int, tuple[float, float]]) -> None:
        if self._krios_config()["ult"] != "sword":
            return
        frenzy = self._krios_frenzy()
        if not self.krios_brunos:
            self.krios_bruno_timer = max(0.0, self.krios_bruno_timer - dt)
            if self.krios_bruno_timer <= 1e-9:
                self._spawn_krios_brunos()
            return
        kept = []
        for bruno in self.krios_brunos:
            bruno.hit = max(0.0, bruno.hit - dt)
            area = [(col, row) for col in range(int(bruno.x), int(bruno.x) + BRUNO_W)
                    for row in range(int(bruno.y), int(bruno.y) + BRUNO_H)
                    if 0 <= col < W and 0 <= row < H]
            if area and self._krios_beam_intercepts(area):
                self._explode_krios(bruno.x + BRUNO_W / 2, bruno.y + BRUNO_H / 2)
                continue
            bruno.x += bruno.vx * dt
            bruno.y += bruno.vy * dt
            aim = (self.man_x + KRIOS_W / 2, self.man_y + KRIOS_H / 2)
            if bruno.laser_state == "idle":
                if not bruno.fired and self.elapsed - bruno.born_at >= .5:
                    bruno.laser_state = "warning"
                    bruno.laser_timer = TONGUE_WARN
                    bruno.aim = aim
                    bruno.fired = True
            elif bruno.laser_state == "warning":
                bruno.laser_timer = max(0.0, bruno.laser_timer - dt)
                bruno.aim = aim
                if bruno.laser_timer <= 1e-9:
                    bruno.laser_state = "firing"
                    bruno.laser_timer = self.settings.bruno_laser_duration
                    bruno.next_hit = 0.0
            else:
                bruno.laser_timer = max(0.0, bruno.laser_timer - dt)
                bruno.aim = aim
                if self.elapsed + 1e-9 >= bruno.next_hit:
                    bruno.next_hit = self.elapsed + 1.0
                    if self.boss_hp > 0:
                        self._heal_krios(max(1, round(self.settings.laser_damage * 2)))
                if bruno.laser_timer <= 1e-9:
                    bruno.laser_state = "idle"
            if -BRUNO_W - 4 < bruno.x < W + 4 and -BRUNO_H - 4 < bruno.y < H + 4:
                kept.append(bruno)
        self.krios_brunos = kept
        if not kept:
            self.krios_bruno_timer = max(.1, self.settings.krios_bruno_interval / frenzy)

    def _update_krios_jump(self, dt: float) -> bool:
        self.krios_jump_timer = max(0.0, self.krios_jump_timer - dt)
        if self.krios_jump_remaining > 0:
            self.krios_jump_remaining = max(0.0, self.krios_jump_remaining - dt)
            progress = 1.0 - self.krios_jump_remaining / max(1e-9, self.krios_jump_duration)
            smooth = progress * progress * (3.0 - 2.0 * progress)
            self.man_x = self.krios_jump_from[0] + (self.krios_jump_to[0] - self.krios_jump_from[0]) * smooth
            self.man_y = self.krios_jump_from[1] + (self.krios_jump_to[1] - self.krios_jump_from[1]) * smooth
            self.man_moving = False
            return self.krios_jump_remaining > 0
        if (self.krios_jump_timer <= 1e-9 and self.krios_sword_state == "idle" and
                self.krios_guitar_state == "idle"):
            targets = self._attack_targets()
            if targets:
                target = self.rng.choice(targets)
                self.krios_jump_from = (self.man_x, self.man_y)
                self.krios_jump_to = (
                    max(0.0, min(W - KRIOS_W, target.center[0] - KRIOS_W / 2)),
                    max(0.0, min(H - KRIOS_H, target.center[1] - KRIOS_H / 2)))
                self.krios_jump_duration = JUMP_TIME
                self.krios_jump_remaining = JUMP_TIME
                self.krios_jump_timer = JUMP_INTERVAL
                return True
        return False

    def _tick_krios(self, dt: float) -> None:
        if not self.alive() or self.boss_hp <= 0:
            self._resolve_round()
            return
        config = self._krios_config()
        frenzy = self._krios_frenzy()
        self.krios_text_timer = max(0.0, self.krios_text_timer - dt)
        self.krios_ult_timer = max(0.0, self.krios_ult_timer - dt)
        self.krios_shield_hit = max(0.0, self.krios_shield_hit - dt)
        self.krios_explosions = [e for e in self.krios_explosions if e["until"] > self.elapsed]
        if self.krios_phase == 5:
            self.krios_shield_timer = max(0.0, self.krios_shield_timer - dt)
            if self.krios_shield_timer <= 1e-9:
                self.krios_shield_timer = SHIELD_SWITCH
                prey = self._closest_fly((self.man_x + KRIOS_W / 2, self.man_y + KRIOS_H / 2))
                if prey is not None:
                    self.krios_shield_side = (
                        "left" if prey.center[0] < self.man_x + KRIOS_W / 2 else "right")
        jumping = self._update_krios_jump(dt)
        previous = {p.id: (p.x, p.y) for p in self.alive()}
        previous_boss = (self.man_x, self.man_y)
        self.man_moving = False
        if (self.krios_sword_state == "idle" and not jumping and
                self.krios_guitar_state == "idle"):
            prey = self._closest_fly((self.man_x + KRIOS_W / 2, self.man_y + KRIOS_H / 2))
            if prey is not None:
                cx, cy = self.man_x + KRIOS_W / 2, self.man_y + KRIOS_H / 2
                speed = self.settings.krios_speed * config["boss_speed"] * frenzy * self._boss_slow()
                nx, ny = chase_point((cx, cy), prey.center, speed, dt)
                self.man_x = max(0.0, min(W - KRIOS_W, nx - KRIOS_W / 2))
                self.man_y = max(0.0, min(H - KRIOS_H, ny - KRIOS_H / 2))
                travel = math.hypot(self.man_x - previous_boss[0], (self.man_y - previous_boss[1]) * 2)
                self.man_moving = travel > 1e-9
                self.walk_distance += travel
        self._move_flies(dt)
        self._move_balls(dt, (previous_boss, (self.bruno_x, self.bruno_y)))
        if self.phase != PLAYING:
            return
        if self.boss_hp <= 0:
            self._resolve_round()
            return
        self._update_krios_brunos(dt, previous)
        if self.phase != PLAYING:
            return
        if config["ult"] == "guitar":
            self._update_krios_guitar(dt)
            if self.phase != PLAYING:
                return
        if config["ult"] == "hair":
            self._update_krios_hair(dt, previous)
            if self.phase != PLAYING:
                return
        self._move_krios_texts(dt, previous)
        if self.phase != PLAYING:
            return
        self._move_krios_guitars(dt, previous)
        if self.phase != PLAYING:
            return
        self._move_krios_drones(dt, previous)
        if self.phase != PLAYING:
            return
        if config["ult"] in ("guitar", "hair", "linkedin"):
            self.krios_gift_timer = max(0.0, self.krios_gift_timer - dt)
            if self.krios_gift_timer <= 1e-9:
                self._spawn_krios_gift()
                self.krios_gift_timer = max(.1, GIFT_INTERVAL / frenzy)
            self._move_krios_gifts(dt)
            if self.phase != PLAYING:
                return
        self._update_krios_sword(dt, previous)
        self._resolve_round()

    def _separate_zhukov_fly(self, p: Player) -> None:
        """Move a fly caught inside at the start of the interview to the nearest free edge."""
        if self._ghost_active(p):
            return
        left, right = self.man_x - FLY_W, self.man_x + ZHUKOV_W
        top, bottom = self.man_y - FLY_H, self.man_y + ZHUKOV_H
        if not (left < p.x < right and top < p.y < bottom):
            return
        # Search edges of both the portrait and obstacles so separation never
        # embeds a fly, including a fly attached to a moving building.
        xs = {p.x, left, right, 0, W - FLY_W}
        ys = {p.y, top, bottom, 0, H - FLY_H}
        for obstacle in self.zhukov_obstacles:
            xs.update((obstacle["x"] - FLY_W, obstacle["x"] + obstacle["w"]))
            ys.update((obstacle["y"] - FLY_H, obstacle["y"] + obstacle["h"]))
        def free(x, y):
            if not (0 <= x <= W - FLY_W and 0 <= y <= H - FLY_H):
                return False
            if left < x < right and top < y < bottom:
                return False
            return all(not (o["x"] - FLY_W < x < o["x"] + o["w"] and
                           o["y"] - FLY_H < y < o["y"] + o["h"])
                       for o in self.zhukov_obstacles)
        candidates = [(math.hypot(x - p.x, (y - p.y) * 2), x, y)
                      for x in xs for y in ys if free(x, y)]
        if p.learning_building is not None and p.learning_until > self.elapsed:
            o = self.zhukov_obstacles[p.learning_building]
            touching = [entry for entry in candidates if solid_rects_touch(
                (entry[1], entry[2], FLY_W, FLY_H), (o["x"], o["y"], o["w"], o["h"]))]
            if touching:
                candidates = touching
            else:
                p.learning_building = None
        _, p.x, p.y = min(candidates)

    def _move_flies(self, dt: float) -> None:
        solids = [(o["x"], o["y"], o["w"], o["h"], ("obstacle", i))
                  for i, o in enumerate(self.zhukov_obstacles)]
        if self.boss_type == "zhukov" and self.zhukov_state == "interview":
            solids.append((self.man_x, self.man_y, ZHUKOV_W, ZHUKOV_H, ("boss", 0)))
        for p in self.alive():
            if ((p.stunned_until > 0 and p.stunned_until > self.elapsed - dt + 1e-9) or
                    (p.learning_until > 0 and p.learning_until > self.elapsed - dt + 1e-9)):
                continue
            p.learning_building = None
            speed = self._class_speed(p, self.elapsed - dt)
            vx, vy = ((p.dash_vx, p.dash_vy) if p.dash_remaining > 0 else
                      (p.dx * speed, p.dy * speed / 2))
            # Check the entire path, including its start, so a fast fly cannot
            # cross the mouth between ticks without getting eaten.
            steps = max(1, math.ceil(max(abs(vx), abs(vy)) * dt * 2))
            rewinds = p.rewind_count
            self._eat_at_mouth(p)
            if p.rewind_count != rewinds:
                continue
            for i in range(steps):
                if not p.alive:
                    break
                new_x, new_y, contacts = move_solid_rect(p.x, p.y, FLY_W, FLY_H,
                                                          vx * dt / steps, vy * dt / steps,
                                                          [] if self._ghost_active(p) else solids)
                p.x, p.y = new_x, new_y
                self._eat_at_mouth(p)
                if p.rewind_count != rewinds:
                    break
                for kind, index in contacts:
                    if kind == "obstacle" and self.zhukov_obstacles[index]["style"]:
                        self._teach_fly(p, index, self.elapsed - dt + (i + 1) * dt / steps)
                if p.learning_until > 0 and p.learning_until > self.elapsed - dt + 1e-9:
                    break

    def _eat_at_mouth(self, p: Player) -> None:
        self.encounter.contact(self, p)

    def _timur_mouth_contact(self, p: Player) -> None:
        mouth_x, mouth_y = self.mouth
        cells = [(mouth_x + dx, mouth_y + dy) for dx, dy in MOUTH_CELLS]
        if self._class_intercepts(cells, projectile=False):
            return
        touching = p.alive and any(p.touches(mouth_x + dx, mouth_y + dy)
                                   for dx, dy in MOUTH_CELLS)
        if touching and not p.in_mouth:
            before_rewinds = p.rewind_count
            if self._damage(p, self.scaled_setting("mouth_damage"), f"Тимур bit {p.name}"):
                p.in_mouth = p.rewind_count == before_rewinds
                self.gulp = GULP_SECONDS
                self.sad = 0.0
        if not touching:
            p.in_mouth = False

    def _move_man(self, dt: float) -> None:
        """Walk toward the nearest fly; plant both feet while attacking with the tongue."""
        self.man_moving = False
        prey = self._closest_fly()
        if self.tongue_state != "idle" or self.boss_hp <= 0 or prey is None:
            return
        to_x = prey.center[0] - (self.man_x + MAN_W / 2)
        to_y = prey.center[1] - (self.man_y + MAN_H / 2)
        distance = math.hypot(to_x, to_y * 2)
        if distance == 0:
            return
        step = min(distance, self.man_speed * self._boss_slow() * dt)
        dx, dy = to_x / distance * step, to_y / distance * step
        steps = max(1, math.ceil(max(abs(dx), abs(dy)) * 2))
        old_x, old_y = self.man_x, self.man_y
        for _ in range(steps):
            self.man_x = max(0.0, min(W - MAN_W, self.man_x + dx / steps))
            self.man_y = max(0.0, min(H - MAN_H, self.man_y + dy / steps))
            for p in self.alive():
                self._eat_at_mouth(p)
        travelled = math.hypot(self.man_x - old_x, (self.man_y - old_y) * 2)
        self.walk_distance += travelled
        self.man_moving = travelled > 1e-9
        self.tongue_tip = self.mouth

    def _boss_shapes(self):
        width, height = self.boss_size
        return {
            "boss": (self.boss_hp > 0, (self.man_x, self.man_y),
                     ((0, 0), (width, 0), (width, height), (0, height))),
            "bruno": (self.bruno_active and not self.bruno_flyby, (self.bruno_x, self.bruno_y),
                      ((BRUNO_W / 4, 0), (3 * BRUNO_W / 4, 0), (BRUNO_W, BRUNO_H / 2),
                       (3 * BRUNO_W / 4, BRUNO_H), (BRUNO_W / 4, BRUNO_H), (0, BRUNO_H / 2))),
        }

    def _vulnerable_bosses(self):
        targets = {}
        if self.boss_hp > 0 and (not self.bruno_active or self.final_phase):
            width, height = self.boss_size
            targets["boss"] = (self.man_x + width / 2, self.man_y + height / 2, self.boss_max_hp)
        if self.bruno_active and not self.bruno_flyby:
            targets["bruno"] = (self.bruno_x + BRUNO_W / 2, self.bruno_y + BRUNO_H / 2, self.bruno_max_hp)
        return targets

    def _damage_boss(self, target: str, amount: float, source_id: int | None = None) -> None:
        """All player weapons share vulnerability and one-shot scene transitions."""
        if self.phase != PLAYING or amount <= 0 or target not in self._vulnerable_bosses():
            return
        source = self.players.get(source_id)
        amount *= self._last_chance_power(source)
        if self.pickups.marks.get(target, 0) > self.elapsed + 1e-9:
            amount *= 1 + self.settings.weak_spot_bonus / 100
        hp = self.bruno_hp if target == "bruno" else self.boss_hp
        remaining = max(0, round(hp - amount, 6))
        starts_vu = (target == "boss" and self.boss_type == "zhukov" and self.zhukov_state != "vu" and
                     remaining * 20 < self.boss_max_hp)
        if starts_vu and remaining == 0:
            remaining = 1
        source = self.players.get(source_id)
        if source is not None and source.participated:
            source.damage_dealt = round(source.damage_dealt + (hp - remaining), 6)
        if target == "bruno":
            self.bruno_hp = remaining
            self.bruno_hit = .12
            if self.bruno_hp == 0:
                self.bruno_active = False
                if not self.final_phase:
                    self._begin_scene("bruno_outro")
                    return
                self.bruno_laser_firing = False
                self.bruno_laser_warning = 0.0
                self.bruno_laser_target = None
        else:
            self.boss_hp = remaining
            self.boss_hit = .12
            if self.boss_type == "krios":
                self._krios_flash("damage")
            if starts_vu:
                self._begin_zhukov_vu()
            else:
                self.encounter.on_hit(self)

    def _obstacle_hit(self, x, y, end_x, end_y, previous=None, positions=None):
        """Return the first contact with a solid arena obstacle, if any."""
        hits = []
        for index, obstacle in enumerate(self.zhukov_obstacles):
            ox, oy, width, height = (obstacle[key] for key in ("x", "y", "w", "h"))
            if positions is not None:
                ox, oy = positions[index]
            old_x, old_y = previous[index] if previous is not None else (ox, oy)
            shape = ((0, 0), (width, 0), (width, height), (0, height))
            t = segment_polygon_hit(x - old_x, y - old_y, end_x - ox, end_y - oy, shape)
            if t is not None:
                hits.append(t)
        return min(hits, default=None)

    def _cast_weapon_ray(self, eye, aim, boss_positions=None, obstacle_positions=None):
        end = laser_endpoint(eye, aim)
        obstacle_hit = self._obstacle_hit(*eye, *end, positions=obstacle_positions)
        hits = [(obstacle_hit, None)] if obstacle_hit is not None else []
        for target, (active, (bx, by), shape) in self._boss_shapes().items():
            if active:
                if boss_positions is not None:
                    bx, by = boss_positions[target]
                t = segment_polygon_hit(eye[0] - bx, eye[1] - by, end[0] - bx, end[1] - by, shape)
                if t is not None:
                    hits.append((t, target))
        target = None
        if hits:
            t, target = min(hits, key=lambda hit: hit[0])
            end = (eye[0] + (end[0] - eye[0]) * t, eye[1] + (end[1] - eye[1]) * t)
        return eye, end, target

    def _weapon_ray_groups(self, player, position=None, boss_positions=None, at=None, obstacle_positions=None):
        mode = self._weapon_kind(player, at)
        if mode not in BEAM_WEAPONS:
            return []
        px, py = position if position is not None else (player.x, player.y)
        eyes = [(px + dx, py + .5) for dx in (2.5, 4.5)] if mode == "eye_laser" else [(px + 3, py + 2)]
        groups = [([self._cast_weapon_ray(eye, player.fire_aim, boss_positions, obstacle_positions) for eye in eyes], 1.0)]
        if not self._queen_defending(player, at):
            for x, y in self._brood_positions(player, position, at):
                eyes = [(x - .5, y - .5), (x + .5, y - .5)] if mode == "eye_laser" else [(x, y)]
                groups.append(([self._cast_weapon_ray(eye, player.fire_aim, boss_positions, obstacle_positions)
                                for eye in eyes], self._brood_power(player, at)))
        return groups

    def _player_laser_rays(self, player, position=None, boss_positions=None):
        return [ray for rays, _ in self._weapon_ray_groups(player, position, boss_positions) for ray in rays]

    def _lightning_rays(self, fraction=1.0, previous=None, players=None):
        at = getattr(self, "_step_started_at", self.elapsed)
        if players is None:
            players = [p for p in self.alive() if self._weapon_kind(p, at) == "lightning" and self._beam_firing(p, at)]
        if not players:
            return []
        previous = previous if previous is not None else getattr(self, "_previous_flies", {})
        current_bosses = {key: position for key, (_, position, _) in self._boss_shapes().items()}
        old = getattr(self, "_previous_bosses", current_bosses)
        bosses = {key: (old[key][0] * (1 - fraction) + x * fraction, old[key][1] * (1 - fraction) + y * fraction)
                  for key, (x, y) in current_bosses.items()}
        current_obstacles = [(o["x"], o["y"]) for o in self.zhukov_obstacles]
        old_obstacles = self._previous_obstacles if len(self._previous_obstacles) == len(current_obstacles) else current_obstacles
        obstacles = [(ox + (x - ox) * fraction, oy + (y - oy) * fraction)
                     for (ox, oy), (x, y) in zip(old_obstacles, current_obstacles)]
        result = []
        for player in players:
            px, py = previous.get(player.id, (player.x, player.y))
            position = px * (1 - fraction) + player.x * fraction, py * (1 - fraction) + player.y * fraction
            sample_at = min(self.elapsed - 1e-8, at + (self.elapsed - at) * fraction) if self.elapsed > at else at
            for rays, _ in self._weapon_ray_groups(player, position, bosses, sample_at, obstacles):
                result.extend((player, start, end) for start, end, _ in rays)
        return result

    def _lightning_intercepts(self, cells, fraction=1.0, previous=None, *, rays=None):
        rays = self._lightning_rays(fraction, previous) if rays is None else rays
        if not rays:
            return False
        cells = tuple(cells)
        at = getattr(self, "_step_started_at", self.elapsed)
        for player, (ax, ay), (bx, by) in rays:
            # Prepared paths must stop protecting as soon as their owner dies.
            if not self._beam_firing(player, at):
                continue
            dx, dy = bx - ax, (by - ay) * 2
            length = dx * dx + dy * dy
            for x, y in cells:
                t = max(0.0, min(1.0, ((x + .5 - ax) * dx + (y + .5 - ay) * 2 * dy) / length)) if length else 0
                if (x + .5 - ax - dx * t) ** 2 + ((y + .5 - ay) * 2 - dy * t) ** 2 > 5:
                    continue
                # ASCII glyphs occupy cells centered at (x + .5, y + .5).
                # Expand their bounds by the beam radius in screen units.
                shape = ((x - .8, y - .4), (x + 1.8, y - .4),
                         (x + 1.8, y + 1.4), (x - .8, y + 1.4))
                if segment_polygon_hit(ax, ay, bx, by, shape) is not None:
                    return True
        return False

    def _chain_lightning(self, player, target, multiplier=1):
        vulnerable = self._vulnerable_bosses()
        if target not in vulnerable:
            return
        x, y, _ = vulnerable[target]
        if self.final_phase:
            other = next((key for key in vulnerable if key != target), None)
            if other is not None:
                bx, by, _ = vulnerable[other]
                if math.hypot(bx - x, (by - y) * 2) <= self.settings.lightning_chain_radius:
                    self.pickups.arcs.append({"start": (x, y), "end": (bx, by), "until": self.elapsed + .15})
                    self._damage_boss(other, self.scaled_setting("lightning_chain_damage") * multiplier, player.id)
                    self._resolve_round()
            return
        # Extra discharge damages the primary target and can destroy a nearby projectile.
        self._damage_boss(target, self.scaled_setting("lightning_chain_damage") * multiplier, player.id)
        if self.phase != PLAYING:
            return
        candidates = []
        for collection in (self.arrows, self.questions, self.torpedoes, self.turnstiles,
                           self.krios_texts, self.krios_drones, self.krios_gifts):
            for projectile in collection:
                cells = projectile.cells(projectile.x, projectile.y) if isinstance(projectile, (Arrow, Turnstile)) else projectile.cells()
                point = min(((cell[0], cell[1]) for cell in cells), key=lambda cell: math.hypot(cell[0] - x, (cell[1] - y) * 2))
                distance = math.hypot(point[0] - x, (point[1] - y) * 2)
                if distance <= self.settings.lightning_chain_radius:
                    candidates.append((distance, collection, projectile, point))
        if candidates:
            _, collection, projectile, point = min(candidates, key=lambda item: item[0])
            collection.remove(projectile)
            self.pickups.arcs.append({"start": (x, y), "end": point, "until": self.elapsed + .15})
        self._resolve_round()

    def _pickup_position_free(self, x, y):
        if any(o["x"] - PICKUP_RADIUS <= x <= o["x"] + o["w"] + PICKUP_RADIUS and
               o["y"] - PICKUP_RADIUS / 2 <= y <= o["y"] + o["h"] + PICKUP_RADIUS / 2
               for o in self.zhukov_obstacles):
            return False
        for active, (bx, by), shape in self._boss_shapes().values():
            if active and segment_polygon_hit(x - bx, y - by, x - bx, y - by, shape) is not None:
                return False
        return all(math.hypot(p.center[0] - x, (p.center[1] - y) * 2) > 10 for p in self.alive())

    def _fly_sweeps_pickup(self, player, previous, item):
        # The icon has a 2-screen-unit radius; expand the moving sprite bounds.
        x, y = previous
        shape = ((-PICKUP_RADIUS, -PICKUP_RADIUS / 2), (FLY_W + PICKUP_RADIUS, -PICKUP_RADIUS / 2),
                 (FLY_W + PICKUP_RADIUS, FLY_H + PICKUP_RADIUS / 2),
                 (-PICKUP_RADIUS, FLY_H + PICKUP_RADIUS / 2))
        return segment_polygon_hit(item.x - x, item.y - y, item.x - player.x, item.y - player.y, shape) is not None

    def _shield_blocks(self, cells, fraction=1.0, previous=None):
        return self._class_intercepts(cells, fraction, previous)

    def _move_balls(self, dt: float, previous_bosses=None, previous_obstacles=None, coconut_origins=None) -> None:
        previous_man, previous_bruno = previous_bosses or (
            (self.man_x, self.man_y), (self.bruno_x, self.bruno_y))
        width, height = self.boss_size
        man_shape = ((0, 0), (width, 0), (width, height), (0, height))
        bruno_shape = ((BRUNO_W / 4, 0), (3 * BRUNO_W / 4, 0),
                       (BRUNO_W, BRUNO_H / 2), (3 * BRUNO_W / 4, BRUNO_H),
                       (BRUNO_W / 4, BRUNO_H), (0, BRUNO_H / 2))
        kept: list[Ball] = []
        children: list[Ball] = []
        for ball in self.balls:
            if self.boss_hp <= 0 and not self.bruno_active:
                break
            new_x, new_y = ball.x + ball.vx * dt, ball.y + ball.vy * dt
            if self.boss_type == "krios" and self.krios_gifts:
                gift = self._krios_ball_hits_gift(ball.x, ball.y, new_x, new_y)
                if gift is not None:
                    self.krios_gifts.remove(gift)
                    self._explode_krios(gift.x, gift.y)
                    continue
            if self.boss_type == "krios" and self.krios_brunos:
                bruno = self._krios_ball_hits_bruno(ball.x, ball.y, new_x, new_y)
                if bruno is not None:
                    damage = ball.damage * self._last_chance_power(self.players.get(ball.owner_id))
                    bruno.hp = max(0, bruno.hp - damage)
                    bruno.hit = .12
                    if bruno.hp <= 0:
                        self.krios_brunos.remove(bruno)
                        self._explode_krios(bruno.x + BRUNO_W / 2, bruno.y + BRUNO_H / 2)
                    continue
            if self.boss_type == "krios" and self.krios_drones:
                drone = self._krios_ball_hits_drone(ball.x, ball.y, new_x, new_y)
                if drone is not None:
                    self.krios_drones.remove(drone)
                    self._explode_krios(drone.x, drone.y)
                    continue
            # Relative segments also catch bosses crossing the shot between frames.
            obstacle_hit = self._obstacle_hit(ball.x, ball.y, new_x, new_y, previous=previous_obstacles)
            hits = [(obstacle_hit, None)] if obstacle_hit is not None else []
            for name, active, previous, current, shape in (
                ("boss", self.boss_hp > 0, previous_man, (self.man_x, self.man_y), man_shape),
                ("bruno", self.bruno_active, previous_bruno, (self.bruno_x, self.bruno_y), bruno_shape),
            ):
                if active and name != ball.ignore_target:
                    hit = segment_polygon_hit(ball.x - previous[0], ball.y - previous[1],
                                              new_x - current[0], new_y - current[1], shape)
                    if hit is not None:
                        hits.append((hit, name))
            shield_shape = self._krios_shield_polygon()
            if shield_shape is not None and self.boss_hp > 0:
                hit = segment_polygon_hit(ball.x - previous_man[0], ball.y - previous_man[1],
                                          new_x - self.man_x, new_y - self.man_y, shield_shape)
                if hit is not None:
                    hits.append((hit, "shield"))
            if coconut_origins:
                for coconut, (old_x, old_y) in coconut_origins.items():
                    x, y = coconut.center
                    hit = segment_polygon_hit(ball.x - old_x, ball.y - old_y, new_x - x, new_y - y, COCONUT_SHAPE)
                    if hit is not None:
                        hits.append((hit, coconut))
            if hits:
                fraction, target = min(hits, key=lambda hit: hit[0])
                if target == "shield":
                    self.krios_shield_hit = .18
                    continue
                if isinstance(target, Coconut):
                    target.hits -= 1
                    if target.hits == 0:
                        old_x, old_y = coconut_origins.pop(target)
                        x, y = target.center
                        self._resolve_zhukov_coconut(target, "ban", (old_x + (x - old_x) * fraction,
                                                                     old_y + (y - old_y) * fraction))
                elif target is not None:
                    owner = self.players.get(ball.owner_id)
                    if owner:
                        self._mark_boss(owner, target)
                    if not ball.mutated:
                        children.extend(self._split_shot(owner, target,
                            ball.x + (new_x - ball.x) * fraction, ball.y + (new_y - ball.y) * fraction,
                            ball.vx, ball.vy, ball.damage, ball.kind, ball.power))
                    if ball.overload and owner and owner.alive and owner.skills.e_until > self.elapsed and target in self._vulnerable_bosses():
                        owner.skills.e_until = min(owner.skills.overload_cap, owner.skills.e_until + self.settings.ace_overload_hit_extension)
                    self._damage_boss(target, ball.damage, ball.owner_id)
                    if self.phase != PLAYING:
                        return
                    if ball.kind == "fire":
                        self.pickups.ignite(self, target, ball.owner_id, ball.power)
            elif 0 <= new_x < W and 0 <= new_y < H:
                ball.x, ball.y = new_x, new_y
                if ball.ignore_target:
                    _, (bx, by), shape = self._boss_shapes()[ball.ignore_target]
                    if segment_polygon_hit(new_x - bx, new_y - by, new_x - bx, new_y - by, shape) is None:
                        ball.ignore_target = None
                kept.append(ball)
        self.balls = kept + children

    def _spawn_arrows(self, dt: float) -> None:
        if self.turnstiles_active or (self.final_phase and self.phase != PLAYING):
            return
        self.spawn_timer -= dt
        while self.spawn_timer <= 0:
            if self.final_phase:
                # The final fight immediately uses the configured maxima.
                speed = ARROW_START_SPEED * self.settings.arrow_speed_multiplier
                gap = ARROW_START_GAP / self.settings.arrow_spawn_multiplier
            else:
                # Both curves share the room's ramp duration, with independent caps.
                progress = max(0.0, min(1.0, self.elapsed / self.settings.arrow_ramp_seconds))
                ramp = progress * progress * (3.0 - 2.0 * progress)
                speed_multiplier = 1.0 + (self.settings.arrow_speed_multiplier - 1.0) * ramp
                spawn_multiplier = 1.0 + (self.settings.arrow_spawn_multiplier - 1.0) * ramp
                speed = ARROW_START_SPEED * speed_multiplier * self.rng.uniform(0.85, 1.2)
                gap = ARROW_START_GAP / spawn_multiplier
            arrow = self._new_arrow(speed)
            if arrow is not None:
                self.arrows.append(arrow)
            if not self.final_phase:
                gap = self.rng.uniform(gap * 0.6, gap * 1.2)
            self.spawn_timer += gap

    def _new_arrow(self, speed: float) -> Arrow | None:
        """Pick a direction and an edge, avoiding spots right next to a fly."""
        for _ in range(8):
            dx, dy = self.rng.choice(DIRECTIONS)
            if dy == 0 or (dx != 0 and self.rng.random() < 0.5):
                x = -1 if dx > 0 else W
                y = self.rng.randrange(H)
            else:
                x = self.rng.randrange(W)
                y = -1 if dy > 0 else H
            if all(abs(p.center[0] - x) >= SPAWN_CLEAR_X or
                   abs(p.center[1] - y) >= SPAWN_CLEAR_Y for p in self.alive()):
                return Arrow(float(x), float(y), speed, dx, dy)
        return None

    def _spawn_turnstiles(self, dt: float) -> None:
        if not self.turnstiles_active or self.final_phase:
            return
        self.spawn_timer -= dt
        while self.spawn_timer <= 0:
            gate = self._new_turnstile(ARROW_START_SPEED * self.settings.turnstile_speed_multiplier)
            if gate is not None:
                self.turnstiles.append(gate)
            self.spawn_timer += ARROW_START_GAP / self.settings.turnstile_interval_multiplier

    def _new_turnstile(self, speed: float) -> Turnstile | None:
        for _ in range(8):
            dx, dy = self.rng.choice(DIRECTIONS)
            if dy == 0 or (dx != 0 and self.rng.random() < 0.5):
                x = -TURNSTILE_W if dx > 0 else W
                y = self.rng.randrange(H - TURNSTILE_H + 1)
            else:
                x = self.rng.randrange(W - TURNSTILE_W + 1)
                y = -TURNSTILE_H if dy > 0 else H
            if all(not (x - SPAWN_CLEAR_X < p.x + FLY_W and x + TURNSTILE_W + SPAWN_CLEAR_X > p.x and
                        y - SPAWN_CLEAR_Y < p.y + FLY_H and y + TURNSTILE_H + SPAWN_CLEAR_Y > p.y)
                   for p in self.alive()):
                return Turnstile(float(x), float(y), speed, dx, dy)
        return None

    @staticmethod
    def _turnstile_hits_fly(gate: Turnstile, x: float, y: float, px: float, py: float,
                           angle: float | None = None, *, cells=None) -> bool:
        fly_x, fly_y = math.floor(px), math.floor(py)
        for col, row in gate.cells(x, y, angle) if cells is None else cells:
            r = row - fly_y
            if 0 <= r < FLY_H:
                left, right = FLY_ROW_SPANS[r]
                if fly_x + left <= col <= fly_x + right:
                    return True
        return False

    def _move_turnstiles(self, dt: float, previous: dict[int, tuple[float, float]]) -> None:
        kept: list[Turnstile] = []
        at = getattr(self, "_step_started_at", self.elapsed)
        players = self.alive()
        lightning_players = [p for p in players if self._weapon_kind(p, at) == "lightning" and self._beam_firing(p, at)]
        motion, barriers = [], []
        player_travel = 0.0
        for p in players:
            px, py = previous.get(p.id, (p.x, p.y))
            left, top = min(px, p.x), min(py, p.y)
            right, bottom = max(px, p.x), max(py, p.y)
            motion.append((p, px, py, (math.floor(left), math.floor(top),
                                       math.floor(right) + FLY_W - 1, math.floor(bottom) + FLY_H - 1)))
            player_travel = max(player_travel, math.hypot(p.x - px, (p.y - py) * 2))
            if p.connected and p.class_id == "armored" and p.skills.q_until > at + 1e-9:
                # Enclose the entire moving arc, including integer-cell rounding.
                radius = self._player_settings(p).armored_barrier_radius
                barriers.append((p, (left + 3 - radius - 1, top + 2 - radius / 2 - 1,
                                     right + 3 + radius + 1, bottom + 2 + radius / 2 + 1)))
        lightning_paths = {}
        for gate in self.turnstiles:
            vx, vy = gate.velocity
            end_x, end_y = gate.x + vx * dt, gate.y + vy * dt
            rotation = TURNSTILE_SPIN * dt
            envelope = (min(gate.x, end_x) + 6 - TURNSTILE_RADIUS - 1,
                        min(gate.y, end_y) + 1 - TURNSTILE_RADIUS / 2 - 1,
                        max(gate.x, end_x) + 6 + TURNSTILE_RADIUS + 1,
                        max(gate.y, end_y) + 1 + TURNSTILE_RADIUS / 2 + 1)
            candidates = [(p, px, py) for p, px, py, bounds in motion
                          if p.alive and p.id not in gate.hit_players and p.dash_remaining <= 0 and bounds_overlap(envelope, bounds)]
            protectors = [p for p, bounds in barriers if p.alive and bounds_overlap(envelope, bounds)]
            destroyed = False
            if candidates or protectors or lightning_players:
                travel = math.hypot(vx * dt, vy * dt * 2) + abs(rotation) * TURNSTILE_RADIUS + player_travel
                steps = max(1, math.ceil(travel * 2))
                paths, beams_near = None, False
                if lightning_players:
                    # Reuse identical sample times across gates. Bounds include every
                    # sampled ray, even when movement swings it across arena corners.
                    if steps not in lightning_paths:
                        paths = [self._lightning_rays(i / steps, previous, lightning_players) for i in range(steps + 1)]
                        points = [point for rays in paths for _, start, end in rays for point in (start, end)]
                        bounds = ((min(x for x, _ in points) - 2, min(y for _, y in points) - 1.5,
                                   max(x for x, _ in points) + 2, max(y for _, y in points) + 1.5) if points else None)
                        lightning_paths[steps] = paths, bounds
                    paths, bounds = lightning_paths[steps]
                    beams_near = bounds is not None and bounds_overlap(envelope, bounds)
                if candidates or protectors or beams_near:
                    for i in range(steps + 1):
                        t = i / steps
                        x, y, angle = gate.x + vx * dt * t, gate.y + vy * dt * t, gate.angle + rotation * t
                        cells = gate.cells(x, y, angle)
                        if protectors and self._class_intercepts(cells, t, previous, projectile=False, players=protectors):
                            destroyed = True
                            break
                        if beams_near and self._lightning_intercepts(cells, t, previous, rays=paths[i]):
                            destroyed = True
                            break
                        for p, px, py in candidates:
                            if not p.alive or p.id in gate.hit_players:
                                continue
                            if self._turnstile_hits_fly(gate, x, y, px + (p.x - px) * t, py + (p.y - py) * t, angle, cells=cells):
                                if self._damage(p, self.scaled_setting("turnstile_damage"), f"{p.name} hit a turnstile"):
                                    gate.hit_players.add(p.id)
            gate.x, gate.y = end_x, end_y
            gate.angle = (gate.angle + rotation) % math.tau
            if not destroyed and not gate.off_screen:
                kept.append(gate)
        self.turnstiles = kept

    def _move_arrows(self, dt: float) -> None:
        dt *= self._world_slow()
        kept: list[Arrow] = []
        for a in self.arrows:
            destroyed = False
            if a.homing:
                old_x, old_y = a.x, a.y
                swallowed = self._curve_into_mouth(a, dt)
                steps = max(1, math.ceil(math.hypot(a.x - old_x, (a.y - old_y) * 2)))
                destroyed = any(self._shield_blocks(a.cells(old_x + (a.x - old_x) * i / steps,
                                                          old_y + (a.y - old_y) * i / steps), i / steps) or
                                self._lightning_intercepts(a.cells(old_x + (a.x - old_x) * i / steps,
                                                                  old_y + (a.y - old_y) * i / steps), i / steps)
                                for i in range(steps + 1))
                if not swallowed and not destroyed:
                    kept.append(a)
                continue
            vx, vy = a.velocity
            new_x, new_y = a.x + vx * dt, a.y + vy * dt
            # Sweep the whole path so fast arrows cannot skip over a fly.
            movement = max((math.hypot(p.x - old[0], (p.y - old[1]) * 2)
                            for p in self.alive() for old in [getattr(self, "_previous_flies", {}).get(p.id, (p.x, p.y))]), default=0)
            steps = max(1, math.ceil(max(abs(vx), abs(vy)) * dt + movement))
            for i in range(steps + 1):
                x = a.x + (new_x - a.x) * i / steps
                y = a.y + (new_y - a.y) * i / steps
                cells = a.cells(x, y)
                if self._shield_blocks(cells, i / steps) or self._lightning_intercepts(cells, i / steps):
                    destroyed = True
                    break
                if any(a.in_catch_zone(col, row, self.man_x, self.man_y)
                       for col, row in cells):
                    a.x, a.y = x, y
                    a.homing = True
                    break
                for p in self.alive():
                    if p.id not in a.hit_players and any(p.touches(col, row) for col, row in cells):
                        if self._damage(p, self.scaled_setting("arrow_damage"), f"{p.name} got hit by an arrow"):
                            a.hit_players.add(p.id)
                            self.sad = SAD_SECONDS
            if not a.homing:
                a.x, a.y = new_x, new_y
            if not destroyed and (a.homing or not a.off_screen):
                kept.append(a)
        self.arrows = kept

    def _curve_into_mouth(self, a: Arrow, dt: float) -> bool:
        """Move a caught arrow toward the mouth; True once swallowed."""
        mouth_x, mouth_y = self.mouth
        to_x, to_y = mouth_x - a.x, mouth_y - a.y
        distance = math.hypot(to_x, to_y)
        step = a.speed * dt
        if distance <= max(step, 0.5):
            self.gulp = GULP_SECONDS
            return True
        a.x += to_x / distance * step
        a.y += to_y / distance * step
        a.dx = (to_x > 0.5) - (to_x < -0.5)
        a.dy = (to_y > 0.5) - (to_y < -0.5)
        return False

    def _eliminate(self, p: Player, text: str) -> None:
        p.rewind_history.clear()
        p.rewind_until = 0
        self.pickups.decoys = [d for d in self.pickups.decoys if d.owner_id != p.id]
        self.pickups.heal_credit.pop(p.id, None)
        p.effects.clear()
        p.fire_until = 0.0
        p.learning_until = 0.0
        p.learning_building = None
        p.learning_contacts.clear()
        p.skills.q_until = p.skills.e_until = p.skills.haste_until = p.skills.guard_until = 0.0
        p.skills.charges = 0
        p.hp = 0
        p.alive = False
        p.dash_remaining = p.dash_vx = p.dash_vy = 0.0
        p.dx = p.dy = 0
        self._post(text)

    def _damage(self, p: Player, amount: float, text: str) -> bool:
        """All hazards, including future attacks, share this dash-immunity gate."""
        if (self.phase != PLAYING or not p.alive or not p.connected or
                amount <= 0 or p.dash_remaining > 0 or self._ghost_active(p) or
                p.rewind_until > self._protection_time() + 1e-9):
            return False
        if self._class_absorbs(p):
            return True  # A blocked hit is consumed, unlike an invulnerable dash.
        if amount >= p.hp and self._try_rewind(p):
            return True
        p.skills.chitin_at = self.elapsed + self._player_settings(p).armored_chitin_regen
        p.skills.brood_at = self.elapsed + self._player_settings(p).queen_brood_growth_interval
        if p.class_id == "queen":
            p.skills.brood = max(0, p.skills.brood - self.settings.queen_brood_loss)
        p.hp = max(0, round(p.hp - amount, 6))
        p.hit_until = self.elapsed + 0.2
        if p.hp == 0:
            self._eliminate(p, f"{text} — out!")
        else:
            self._post(f"{text} — {p.hp}/{p.max_hp} HP")
        return True

    def _post(self, text: str) -> None:
        self.feed = text
        self.feed_timer = 2.5

    def _closest_fly(self, origin: tuple[float, float] | None = None) -> Player | None:
        # Terminal cells are about twice as tall as they are wide.
        mouth_x, mouth_y = origin if origin is not None else self.mouth
        def distance(p: Player) -> float:
            cx, cy = p.center
            return math.hypot(cx - mouth_x, (cy - mouth_y) * 2)
        return min(self._attack_targets(), key=distance, default=None)

    def _tip_at(self, progress: float) -> tuple[int, int]:
        sx, sy = self.tongue_spot
        mouth_x, mouth_y = self.mouth
        return (round(mouth_x + (sx - mouth_x) * progress),
                round(mouth_y + (sy - mouth_y) * progress))

    def _tongue_catch(self) -> None:
        tx, ty = self.tongue_tip
        mouth_x, mouth_y = self.mouth
        steps = max(abs(tx - mouth_x), abs(ty - mouth_y), 1)
        cells = {(round(mouth_x + (tx - mouth_x) * i / steps),
                  round(mouth_y + (ty - mouth_y) * i / steps))
                 for i in range(steps + 1)}
        cells |= {(tx + cx, ty + cy) for cx, cy in TONGUE_SPLASH}
        if self._class_intercepts(cells, projectile=False):
            self.tongue_state = "retract"
            self.tongue_timer = TONGUE_RETRACT
            self.tongue_spot = self.tongue_tip
            return
        for p in self.alive():
            if p.id not in self.tongue_hit_players and any(p.touches(c, r) for c, r in cells):
                if self._damage(p, self.scaled_setting("tongue_damage"), f"Тимур's tongue caught {p.name}"):
                    self.tongue_hit_players.add(p.id)

    def _tongue_wait(self) -> float:
        if self.turnstiles_active:
            return self.settings.turnstile_tongue_cooldown
        return self.settings.tongue_cooldown

    def _tongue_prey(self) -> Player | None:
        p = self._attack_target(self.tongue_target) if self.tongue_target else None
        return p if p is not None and p.alive else None

    def _chase_prey(self, dt: float) -> None:
        prey = self._tongue_prey()
        if prey is None:
            return
        self.tongue_pos = chase_point(self.tongue_pos, prey.center, self.settings.tongue_chase_speed, dt)
        self.tongue_tip = (round(self.tongue_pos[0]), round(self.tongue_pos[1]))

    def _update_tongue(self, dt: float) -> None:
        self.tongue_timer -= dt
        if self.tongue_state == "idle":
            if self.tongue_timer <= 0:
                target = self._closest_fly()
                if target is not None:
                    self.tongue_hit_players.clear()
                    self.tongue_target = target.id
                    self.tongue_spot = target.center
                    self.tongue_state = "warn"
                    self.tongue_timer = TONGUE_WARN
        elif self.tongue_state == "warn":
            prey = self._tongue_prey()
            if prey is None:                # target died: pick the next closest
                prey = self._closest_fly()
                self.tongue_target = prey.id if prey else None
            if prey is not None and self.tongue_timer > TONGUE_LOCK:
                self.tongue_spot = prey.center
            if self.tongue_timer <= 0:
                self.tongue_state = "extend"
                self.tongue_timer = TONGUE_EXTEND
        elif self.tongue_state == "extend":
            progress = min(1.0, 1 - self.tongue_timer / TONGUE_EXTEND)
            self.tongue_tip = self._tip_at(progress)
            self._tongue_catch()
            if self.tongue_timer <= 0:
                self.tongue_state = "hold"
                self.tongue_timer = TONGUE_HOLD
                self.tongue_tip = self.tongue_spot
                self.tongue_pos = (float(self.tongue_spot[0]), float(self.tongue_spot[1]))
        elif self.tongue_state == "hold":
            self._chase_prey(dt)
            self._tongue_catch()
            if self.tongue_timer <= 0:
                self.tongue_state = "retract"
                self.tongue_timer = TONGUE_RETRACT
                self.tongue_spot = self.tongue_tip
        elif self.tongue_state == "retract":
            self.tongue_tip = self._tip_at(max(0.0, self.tongue_timer / TONGUE_RETRACT))
            if self.tongue_timer <= 0:
                self.tongue_state = "idle"
                self.tongue_target = None
                self.tongue_tip = self.mouth
                self.tongue_timer = self._tongue_wait()

    # ---- output ------------------------------------------------------

    def man_face(self) -> str:
        if self.scene == "turnstile_absorb":
            return "open" if int(self.timer * 8) % 2 else "warn"
        if self.gulp > 0:
            return "open"
        if (self.bruno_active and not self.final_phase) or self.scene:
            return "warn" if self.scene in ("bruno_outro", "turnstile_intro") else "smile"
        if self.tongue_state in ("extend", "hold", "retract"):
            return "tongue"
        if self.tongue_state == "warn":
            return "warn"
        if self.sad > 0:
            return "sad"
        if self.gulp > 0 or any(a.approaching_man(self.man_x, self.man_y)
                                for a in self.arrows):
            return "open"
        return "smile"

    def snapshot(self) -> dict:
        target = self._attack_target(self.tongue_target) if self.tongue_target else None
        laser_target = self._bruno_laser_prey()
        return {
            "t": "state",
            "phase": self.phase,
            "timer": round(max(0.0, self.timer), 2),
            "round": self.round,
            "wave": self.wave,
            "waves_cleared": self.waves_cleared,
            "match_results": {"waves_cleared": self.match_results["waves_cleared"],
                              "damage_ranking": [dict(row) for row in self.match_results["damage_ranking"]],
                              "survival_ranking": [dict(row) for row in self.match_results["survival_ranking"]]}
                             if self.match_results is not None else None,
            "encounters": [{"id": key, "name": boss.name} for key, boss in ENCOUNTERS.items()],
            "classes": class_catalog(self.settings),
            "music": {"playing": self.phase in (COUNTDOWN, PLAYING, CUTSCENE, UPGRADING),
                      "position": round(self.music_elapsed, 3), "seed": self.music_seed},
            "scene": self.scene,
            "turnstiles_active": self.turnstiles_active,
            "final_phase": self.final_phase,
            "turnstiles": [[math.floor(gate.x), math.floor(gate.y), gate.angle] for gate in self.turnstiles],
            "settings": asdict(self.settings),
            "pickups": self.pickups.snapshot(self.elapsed),
            "marks": [{"target": target, "x": self._vulnerable_bosses()[target][0],
                       "y": self._vulnerable_bosses()[target][1], "remaining": until - self.elapsed}
                      for target, until in self.pickups.marks.items()
                      if until > self.elapsed and target in self._vulnerable_bosses()],
            "decoys": [{"x": d.x, "y": d.y, "color": d.color,
                        "remaining": max(0, d.expires_at - self.elapsed)} for d in self.pickups.decoys],
            "decoy_blasts": [dict(blast, progress=1 - (blast["until"] - self.elapsed) / .5)
                             for blast in self.pickups.decoy_blasts if blast["until"] > self.elapsed],
            "rewind_trails": [trail for trail in self.pickups.rewind_trails if trail["until"] > self.elapsed],
            "lightning_arcs": [{"start": arc["start"], "end": arc["end"]} for arc in self.pickups.arcs
                               if arc["until"] > self.elapsed],
            "world_effects": [{"id": "time_slow", "icon": "⏳", "remaining": round(self.pickups.slow_until - self.elapsed, 3)}]
                             if self.pickups.slow_until > self.elapsed else [],
            "upgrades": [{"id": key, "name": upgrade.name, "icon": upgrade.icon} for key, upgrade in UPGRADES.items()],
            "effect_time": self.elapsed,
            "explosions": [{"x": effect["x"], "y": effect["y"],
                            "progress": 1 - max(0, effect["until"] - self.elapsed) / .8}
                           for effect in self.pickups.explosions if effect["until"] > self.elapsed],
            "boss": {"hp": self.boss_hp, "max_hp": self.boss_max_hp,
                     "type": self.boss_type, "name": self.encounter.name, "w": self.boss_size[0], "h": self.boss_size[1],
                     "hit": self.boss_hit > 0,
                     "x": self.man_x, "y": self.man_y,
                     "moving": self.man_moving, "step": int(self.walk_distance / 2) % 2,
                     "writing": (self.bruno_active and not self.final_phase) or self.scene == "bruno_intro",
                     "absorbing": self.scene == "turnstile_absorb",
                     "burning": "boss" in self.pickups.burns,
                     "frozen": self.pickups.frozen.get("boss", 0) > self.elapsed,
                     "mouth": self.mouth},
            "mentor": {"beam": {"state": self.mentor_beam_state,
                                   "axis": self.mentor_beam_axis,
                                   "timer": round(max(0.0, self.mentor_beam_timer), 3),
                                   "thickness": self.settings.mentor_beam_thickness,
                                   "positions": [H * k / 4 if self.mentor_beam_axis == "horizontal" else W * k / 4
                                                 for k in (1, 2, 3)]},
                       "torpedoes": [torpedo.cells() for torpedo in self.torpedoes],
                       "money": {"active": self.boss_type == "mentor" and self.phase == PLAYING and
                                             self.boss_hp > 0 and self.settings.mentor_money_rate > 0,
                                 "radius": self.settings.mentor_money_radius,
                                 "rate": self.settings.mentor_money_rate,
                                 "center": [self.man_x + MENTOR_W / 2, self.man_y + MENTOR_H / 2],
                                 "particles": [{"x": x, "y": y,
                                                "progress": max(0.0, min(1.0, (self.elapsed - at) / MENTOR_MONEY_PARTICLE_SECONDS))}
                                               for x, y, at in self.mentor_money_particles]}},
            "krios": {"phase": self.krios_phase,
                      "phases": len(KRIOS_PHASES),
                      "name": self._krios_config()["name"],
                      "chocolate": self.krios_chocolate,
                      "frenzy": self._krios_frenzy(),
                      "jumping": (self.krios_guitar_state == "hop" or
                                  self.krios_jump_remaining > 0),
                      "jump_progress": (
                          round(1 - self.krios_guitar_timer / max(1e-9, GUITAR_HOP), 3)
                          if self.krios_guitar_state == "hop"
                          else round(1 - self.krios_jump_remaining /
                                     max(1e-9, self.krios_jump_duration), 3)
                          if self.krios_jump_remaining > 0 else 0),
                      "ult": self._krios_ult_snapshot(),
                      "hair": {"state": self.krios_hair_state,
                               "timer": round(max(0.0, self.krios_hair_timer), 3),
                               "angle": round(self.krios_hair_angle, 3),
                               "cells": [list(cell) for cell in self._krios_hair_cells()]
                               if self._krios_config()["ult"] == "hair" and
                               self.krios_hair_state != "idle" else []},
                      "texts": [{"kind": text.kind, "text": text.text,
                                 "x": round(text.x, 2), "y": round(text.y, 2),
                                 "cells": [list(cell) for cell in text.cells()]}
                                for text in self.krios_texts],
                      "guitars": [{"cells": [list(cell) for cell in guitar.cells()]}
                                  for guitar in self.krios_guitars],
                      "drones": [{"kind": drone.kind,
                                  "cells": [list(cell) for cell in drone.cells()]}
                                 for drone in self.krios_drones],
                      "brunos": [{"x": bruno.x, "y": bruno.y, "side": bruno.side,
                                  "heal": self._krios_config()["ult"] == "sword",
                                  "hp": bruno.hp, "max_hp": bruno.max_hp,
                                  "hit": bruno.hit > 0,
                                  "laser": {
                                      "active": bruno.laser_state == "firing",
                                      "warning": bruno.laser_state == "warning",
                                      "target": bruno.aim,
                                      "eyes": [(bruno.x + dx, bruno.y + dy) for dx, dy in BRUNO_EYES],
                                      "ends": [laser_endpoint((bruno.x + dx, bruno.y + dy), bruno.aim)
                                               for dx, dy in BRUNO_EYES],
                                      "name": (self.players[bruno.target_id].name
                                               if bruno.target_id in self.players else ""),
                                  }} for bruno in self.krios_brunos],
                      "explosions": [{"x": effect["x"], "y": effect["y"],
                                      "progress": max(0.0, min(1.0, 1 - (effect["until"] - self.elapsed) / .45))}
                                     for effect in self.krios_explosions],
                      "gifts": [{"kind": gift.kind,
                                 "cells": [list(cell) for cell in gift.cells()]}
                                for gift in self.krios_gifts],
                      "flash": {"kind": (self.krios_flash_kind
                                         if self.elapsed < self.krios_flash_until else ""),
                                "on": int(self.elapsed / .08) % 2 == 0},
                      "shield": {"active": self.krios_phase == 5 and self.boss_hp > 0,
                                 "side": self.krios_shield_side,
                                 "hit": self.krios_shield_hit > 0,
                                 "cells": [list(cell) for cell in self._krios_shield_cells()]},
                      "mentor": {"active": self.krios_phase == 2,
                                 "x": KRIOS_MENTOR_POS[0], "y": KRIOS_MENTOR_POS[1]},
                      "guitar": {"state": self.krios_guitar_state,
                                 "timer": round(max(0.0, self.krios_guitar_timer), 3),
                                 "blink": (int(self.elapsed / .09) % 4
                                           if self.krios_guitar_state == "warning" else -1),
                                 "cells": [list(cell) for cell in self._krios_guitar_cells()]
                                 if self.krios_guitar_state != "idle" else []},
                      "sword": {"state": self.krios_sword_state,
                                "mode": self.krios_sword_mode,
                                "timer": round(max(0.0, self.krios_sword_timer), 3),
                                "cells": [list(cell) for cell in self._krios_sword_cells()]
                                if self.krios_sword_state != "idle" else [],
                                "label": KRIOS_SWORD_LABEL}},
            "zhukov": {"obstacles": [{"x": o["x"], "y": o["y"], "w": o["w"], "h": o["h"],
                                      "style": o["style"],
                                      "label": (ZHUKOV_INTERVIEW_LABELS[(i // 2) % len(ZHUKOV_INTERVIEW_LABELS)]
                                                if o["style"] and self.zhukov_state == "interview" else o["label"])}
                                     for i, o in enumerate(self.zhukov_obstacles)],
                       "state": self.zhukov_state, "stage_timer": round(self.zhukov_stage_timer, 3),
                       "boost_remaining": round(max(0.0, self.zhukov_boost_until - self.elapsed), 3),
                       "blush": self.zhukov_blush > 0,
                       "typing": "log.info()" if int(self.elapsed * 6) % 2 == 0 else "sout",
                       "scene_progress": max(0.0, 1 - self.timer / ZHUKOV_SCENES[self.scene][0])
                                         if self.scene in ZHUKOV_SCENES else 0.0,
                       "book_warning": self.zhukov_book_timer > BOOK_SWING,
                       "book": self._zhukov_book_cells() if self.boss_type == "zhukov" and
                               self.zhukov_state == "preparation" and not self.scene else [],
                       "questions": [{"cells": q.cells(), "hue": q.hue, "reflected": q.reflected} for q in self.questions],
                       "keyboards": [keyboard.cells() for keyboard in self.flying_keyboards],
                       "coconuts": [{"cells": coconut.cells(), "x": coconut.x, "y": coconut.y,
                                     "crack": None if coconut.falling else 1 - coconut.crack_remaining / COCONUT_CRACK_SECONDS,
                                     "radius": COCONUT_RADIUS} for coconut in self.coconuts],
                       "coconut_effects": [{"x": effect["x"], "y": effect["y"], "kind": effect["kind"],
                                            "radius": effect["radius"],
                                            "progress": max(0.0, 1 - (effect["until"] - self.elapsed) / COCONUT_EFFECT_SECONDS)}
                                           for effect in self.coconut_effects]},
            "bruno": {"active": self.bruno_active, "hp": self.bruno_hp,
                      "burning": "bruno" in self.pickups.burns,
                      "frozen": self.pickups.frozen.get("bruno", 0) > self.elapsed,
                      "max_hp": self.bruno_max_hp, "hit": self.bruno_hit > 0,
                      "x": self.bruno_x, "y": self.bruno_y,
                      "w": BRUNO_W, "h": BRUNO_H,
                      "laser": {
                          "active": self.bruno_active and self.bruno_laser_firing,
                          "warning": self.bruno_active and self.bruno_laser_warning > 0,
                          "locked": 0 < self.bruno_laser_warning <= TONGUE_LOCK + 1e-9,
                          "name": laser_target.name if laser_target else "",
                          "target_id": laser_target.id if laser_target else None,
                          "progress": self.bruno_laser_elapsed / self.settings.bruno_laser_duration,
                          "cooldown": round(self.bruno_laser_cooldown, 3),
                          "eyes": [(self.bruno_x + dx, self.bruno_y + dy) for dx, dy in BRUNO_EYES],
                          "ends": [laser_endpoint((self.bruno_x + dx, self.bruno_y + dy), self.bruno_laser_aim)
                                   for dx, dy in BRUNO_EYES],
                          "target": self.bruno_laser_aim,
                      }},
            "host": self.host_id,
            "message": self.message,
            "feed": self.feed,
            "face": self.man_face(),
            "players": [{
                "id": p.id, "name": p.name, "color": p.color,
                "class_id": p.class_id, "skills": self._class_snapshot(p),
                "class_info": self._player_settings(p).classes[p.class_id],
                "bonuses": dict(p.bonuses), "rewards": self._rewards_snapshot(p),
                "attack_cooldown": self._class_attack_cooldown(p),
                "player_speed": self._class_speed(p), "dash_cost": self._class_dash_cost(p),
                "x": math.floor(p.x * 10) / 10, "y": math.floor(p.y * 10) / 10,
                "alive": p.alive, "connected": p.connected,
                "hp": p.hp, "max_hp": p.max_hp, "hit": self.elapsed < p.hit_until,
                "stamina": round(p.stamina, 3), "max_stamina": p.max_stamina,
                "dashing": p.dash_remaining > 0,
                "dash_remaining": round(p.dash_remaining, 4),
                "dash_vx": p.dash_vx, "dash_vy": p.dash_vy,
                "stunned": self.elapsed + 1e-9 < p.stunned_until,
                "stun_remaining": round(max(0.0, p.stunned_until - self.elapsed), 4),
                "learning": self.elapsed + 1e-9 < p.learning_until,
                "learning_remaining": round(max(0.0, p.learning_until - self.elapsed), 4),
                "weapon": self._weapon_kind(p),
                "ghost": self._has_effect(p, "ghost") or p.rewind_until > self.elapsed,
                "last_chance": self._has_effect(p, "last_chance") and p.hp <= 1,
                "damage_multiplier": self._last_chance_power(p),
                "rewind_count": p.rewind_count,
                "companions": self._companion_positions(p) if p.alive and p.connected else [],
                "healing_radius": self.settings.healing_cloud_radius if self._has_effect(p, "healing_cloud") else 0,
                "weapon_rays": [[eye, end] for eye, end, _ in self._player_laser_rays(p)] if self._beam_firing(p) else [],
                "effects": [{"id": key, "icon": UPGRADES[key].icon, "name": UPGRADES[key].name,
                             "remaining": round(max(0, effect.expires_at - self.elapsed), 3)}
                            for key, effect in p.effects.items() if effect.expires_at > self.elapsed + 1e-9],
                "laser_rays": [[eye, end] for eye, end, _ in self._player_laser_rays(p)]
                              if self.phase == PLAYING and p.alive and p.connected and
                              self._has_effect(p, "eye_laser") and p.fire_until > self.elapsed and
                              self.elapsed + 1e-9 >= p.stunned_until else [],
            } for p in self.players.values()],
            "arrows": [[math.floor(a.x), math.floor(a.y),
                        DIRECTIONS.index((a.dx, a.dy)) if (a.dx, a.dy) in DIRECTIONS else 0]
                       for a in self.arrows],
            "balls": [[round(b.x, 2), round(b.y, 2), b.color, b.kind] for b in self.balls],
            "tongue": {
                "state": self.tongue_state,
                "locked": self.tongue_state == "warn" and self.tongue_timer <= TONGUE_LOCK,
                "spot": self.tongue_spot,
                "tip": self.tongue_tip,
                "name": target.name if target else "",
            },
        }
