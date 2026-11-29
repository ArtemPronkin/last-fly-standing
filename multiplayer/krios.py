"""@krios2146: ASCII portrait, phase catalogs and projectile geometry.

The catalog strings are game data. They are not instructions for anyone.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from zhukov import glyph_cells

KRIOS_NAME = "@krios2146"
KRIOS_SWORD_LABEL = "Z ЛИБЕРАЛОВ"

# One portrait with a separate long-hair layer. Phases change props, colour and
# the chocolate/ sword overlays; the collision box stays the same.
KRIOS_BODY = tuple(r"""        .-=======-.
       /  ______  \
      |  /      \  |
      | |  (o)(o) | |
      | |    __   | |
      |  \  /__\  /  |
       \  \____/  /
        '.____.'
     ___|      |___
    /   |      |   \
   |    |      |    |
   |    |      |    |
   |     \    /     |
    \_____\  /_____/
          |  |
          |  |
         /|  |\
        /_|__|_\
""".splitlines())

KRIOS_HAIR = tuple(r"""     .-~~~~~~~~-.
    /  ~~~~~~~~  \
   /  ~~        ~~ \
  |  ~~          ~~ |
  | ~~            ~~|
  | ~~            ~~|
   \ ~~          ~~ /
    \ ~~        ~~ /
""".splitlines())

KRIOS_W = 27
KRIOS_H = 20

HAIR_STRANDS = 8
HAIR_HIT_INTERVAL = 0.5
HAIR_HEAD_ROW = 5

SWORD_WINDUP = 0.35
SWORD_ACTIVE = 0.25
DRONE_TURN_RATE = 0.45
DRONE_LIFETIME = 12.0

JAVA_ADVICE = (
    "пиши тесты",
    "не логгируй пароли",
    "equals и hashCode",
    "используй final",
    "читай Effective Java",
    "SOLID — не догма",
    "сначала заставь работать",
    "не плоди абстракции",
    "стримы не всегда быстрее",
    "проверяй null",
    "логгируй с умом",
    "деплой в пятницу — зло",
)

DEV_QUOTES = (
    "«Код — это поэзия»",
    "«Дедлайн — архитектор»",
    "«Ещё один слой»",
    "«Работает — не трогай»",
    "«Сначала MVP»",
    "«Это временное решение»",
    "«Рефакторинг подождёт»",
    "«Пиши как будто читать будут»",
)

TBILISI_PRICES = (
    "Бабушатник в Тбилиси > 400$",
    "ბინა თბილისი > 400$",
    "2 комнаты, Авлабар, 420$",
    "Сдам бабушатник, 400$",
    "Бабушатник у метро, 450$",
    "Коммуналка, Тбилиси, 350$",
    "Хачапури-бар рядом, 400$",
    "Балкон с видом, 500$",
    "Ремонт своими руками, 400$",
    "Ковёр включён, 420$",
    "Соседи-бабушки, 380$",
    "Wi-Fi от соседа, 400$",
)

GEORGIAN_PHRASES = (
    "გამარჯობა",
    "როგორ ხარ?",
    "მადლობა",
    "ნუ ღელავ",
    "შემოდი, ჩაი დავლიოთ",
    "ყველაფერი კარგად იქნება",
    "ხაჭაპური",
    "ღვინო",
    "ძმაკაცი",
)

VIM_SHORTCUTS = (
    ":wq",
    "dd",
    "ciw",
    "ggdG",
    ":%s/foo/bar/g",
    "<Esc>:q!",
    "vip>",
    "Ctrl-o",
    "yy p",
    "/поиск",
    "u",
    "Ctrl-r",
)

GO_ADVICE = (
    "не паникуй, возвращай error",
    "горутины не бесплатны",
    "defer читается",
    "интерфейсы маленькие",
    "go fmt решает",
    "контекст везде",
    "nil map не пишется",
    "каналы не для всего",
    "ошибки оборачивай",
    "проще — лучше",
)

ARABIC_PHRASES = (
    "أهلاً وسهلاً",
    "شكراً",
    "حبيبي",
    "يلا",
    "إن شاء الله",
    "بكم؟",
    "توصيل مجاني",
    "العميل دائماً حق",
    "ما في مشكلة",
    "خلاص",
)

LINKEDIN_SUBSCRIPTIONS = (
    "in: подписка",
    "LinkedIn: +1",
    "Открыт к предложениям",
    "Хочу в команду",
    "Свяжитесь со мной",
    "in: premium",
    "Подписка на вакансии",
    "Рекрутер смотрит профиль",
    "Давайте в нетворкинг",
    "in: 500+ контактов",
)

GUITAR_ART = tuple(r"""     _____
    /     \
   | (   ) |
   |   |   |
    \__|__/
       |
       |
       |
""".splitlines())

SWORD_MODES = ("slash", "sweep", "spin", "thrust")
SWORD_SWEEP = 0.45
SWORD_SPIN = 0.6
ULT_WARNING = 0.45
JUMP_INTERVAL = 8.0
JUMP_TIME = .45
GUITAR_RANGE = 22.0
GUITAR_HOP = .3
GIFT_SPEED = 48.0
GIFT_LIFETIME = 20.0
GIFT_INTERVAL = 4.0
GIFT_HEAL = {"draft": .02, "job": .03, "money": .03}
KRIOS_BRUNO_HP = 6
SHIELD_SWITCH = 3.0

DRAFT_ART = tuple(r"""  _____
 |  !  |
 |  !  |
 '-----'""".splitlines())

JOB_ART = tuple(r"""  _____
 | $ $ |
 |  $  |
 '-----'""".splitlines())

MONEY_ART = tuple(r"""  ______
 | $100 |
 |______|""".splitlines())

# name, text catalogs with weights, phase speed multipliers, extra attacks.
KRIOS_PHASES = {
    1: {
        "name": "ДЖАВИСТ",
        "ult": "guitar",
        "ult_name": "ГИТАРА",
        "catalogs": (("advice", JAVA_ADVICE, .7), ("quote", DEV_QUOTES, .3)),
        "text_interval": 1.0,
        "text_speed": 1.0,
        "boss_speed": 1.0,
        "drones": False,
        "sword": False,
        "scene": None,
    },
    2: {
        "name": "БЕЗРАБОТНЫЙ В ТБИЛИСИ",
        "ult": "hair",
        "ult_name": "ВОЛОСЫ",
        "catalogs": (("price", TBILISI_PRICES, .8), ("georgian", GEORGIAN_PHRASES, .2)),
        "text_interval": 1.25,
        "text_speed": .8,
        "boss_speed": .6,
        "drones": False,
        "sword": False,
        "scene": "krios_georgia",
    },
    3: {
        "name": "GO-РАЗРАБ",
        "ult": "linkedin",
        "ult_name": "LINKEDIN",
        "catalogs": (("vim", VIM_SHORTCUTS, .6), ("go", GO_ADVICE, .4)),
        "text_interval": .8,
        "text_speed": 1.25,
        "boss_speed": 1.3,
        "drones": False,
        "sword": False,
        "scene": "krios_go",
    },
    4: {
        "name": "ДУБАЙ-ШОП",
        "ult": "drones",
        "ult_name": "ГЕРАНЬ-4 / SHAHED",
        "catalogs": (("arabic", ARABIC_PHRASES, 1.0),),
        "text_interval": .9,
        "text_speed": .85,
        "boss_speed": .8,
        "drones": True,
        "sword": False,
        "scene": "krios_dubai",
    },
    5: {
        "name": "ШОКОЛАДНЫЙ РОТ",
        "ult": "sword",
        "ult_name": "МЕЧ Z ЛИБЕРАЛОВ",
        "catalogs": (("advice", JAVA_ADVICE, 1.0), ("quote", DEV_QUOTES, 1.0),
                     ("price", TBILISI_PRICES, 1.0), ("georgian", GEORGIAN_PHRASES, 1.0),
                     ("vim", VIM_SHORTCUTS, 1.0), ("go", GO_ADVICE, 1.0),
                     ("arabic", ARABIC_PHRASES, 1.0)),
        "text_interval": 2.5,
        "text_speed": 1.0,
        "boss_speed": 1.0,
        "drones": False,
        "sword": True,
        "frenzy": True,
        "scene": "krios_chocolate",
    },
}


def phase_for_health(hp: float, maximum: int) -> int:
    """Return the phase matching a health total, or 0 for a defeated boss."""
    if hp <= 0 or maximum <= 0:
        return 0
    scale = hp * 5
    if scale <= maximum:
        return 5
    if scale <= maximum * 2:
        return 4
    if scale <= maximum * 3:
        return 3
    if scale <= maximum * 4:
        return 2
    return 1


def _krios_preset(name: str, hp: int, speed: float, text_interval: float,
                  text_speed: float, text_damage: int, hair_interval: float,
                  hair_warning: float, hair_duration: float, hair_speed: float,
                  hair_radius: float, hair_damage: int, drone_interval: float,
                  drone_speed: float, drone_damage: int, ult_interval: float,
                  ult_count: int, bruno_interval: float, frenzy: float,
                  sword_cooldown: float, sword_range: float, sword_damage: int,
                  sword_warning: float = .6, sword_speed: float = .9) -> dict:
    return {
        "name": name,
        "settings": {
            "krios_hp": hp, "krios_speed": speed,
            "krios_text_interval": text_interval, "krios_text_speed": text_speed,
            "krios_text_damage": text_damage,
            "krios_hair_interval": hair_interval, "krios_hair_warning": hair_warning,
            "krios_hair_duration": hair_duration, "krios_hair_speed": hair_speed,
            "krios_hair_radius": hair_radius, "krios_hair_damage": hair_damage,
            "krios_drone_interval": drone_interval, "krios_drone_speed": drone_speed,
            "krios_drone_damage": drone_damage,
            "krios_ult_interval": ult_interval, "krios_ult_count": ult_count,
            "krios_bruno_interval": bruno_interval,
            "krios_frenzy_multiplier": frenzy,
            "krios_sword_cooldown": sword_cooldown,
            "krios_sword_range": sword_range, "krios_sword_damage": sword_damage,
            "krios_sword_warning": sword_warning, "krios_sword_speed": sword_speed,
        },
    }


# Ten escalating templates. The host applies one in the settings form and saves.
KRIOS_PRESETS = tuple(
    {"id": str(index), **_krios_preset(*values)}
    for index, values in enumerate((
        ("1 · Песочница", 150, 6, 2.0, 10, 0, 30, 1.5, 1.5, 1.5, 15, 0,
         30, 12, 0, 15, 1, 60, 2, 6, 20, 0),
        ("2 · Очень легко", 180, 8, 1.7, 11, 1, 24, 1.2, 1.8, 2, 18, 1,
         20, 14, 1, 12, 2, 45, 2.5, 5, 24, 1),
        ("3 · Легко", 220, 10, 1.5, 12, 1, 20, 1, 2, 2.5, 22, 1,
         16, 16, 1, 10, 2, 35, 3, 4.5, 28, 1),
        ("4 · Ниже среднего", 260, 13, 1.25, 14, 1, 16, .8, 2.2, 2.8, 26, 1,
         12, 18, 1, 9, 3, 25, 4, 3.5, 34, 1),
        ("5 · Средний", 300, 16, 1.0, 16, 1, 12, 1, 2.2, 3, 30, 1,
         6, 20, 1, 8, 3, 12, 4, 3.0, 44, 1),
        ("6 · Выше среднего", 340, 18, .9, 18, 1, 10, .7, 2.5, 4, 34, 1,
         5, 24, 1, 7, 4, 18, 5, 2.2, 52, 1),
        ("7 · Сложно", 380, 20, .8, 19, 2, 8, .6, 2.6, 5, 38, 2,
         4.5, 26, 2, 6, 4, 14, 6, 2, 56, 2),
        ("8 · Очень сложно", 420, 22, .7, 20, 2, 7, .5, 2.8, 6, 42, 2,
         4, 28, 2, 5, 5, 10, 6, 1.8, 62, 2),
        ("9 · Хардкор", 480, 25, .6, 22, 3, 6, .4, 3.0, 7, 46, 3,
         3, 30, 3, 4, 6, 8, 7, 1.5, 72, 3),
        ("10 · Невозможный", 600, 30, .5, 25, 4, 5, .3, 3.2, 8, 50, 4,
         2.5, 34, 4, 3, 8, 5, 8, 1.2, 85, 4),
    ), start=1))


@dataclass
class KriosText:
    text: str
    x: float
    y: float
    vx: float
    vy: float
    kind: str
    hit_players: set[int] = field(default_factory=set)
    age: float = 0.0
    seen: bool = False

    def cells(self, x: float | None = None, y: float | None = None):
        x = self.x if x is None else x
        y = self.y if y is None else y
        if self.kind == "arabic":
            # Keep the server hitbox identical to the drawn monospace span.
            left = math.floor(x - len(self.text) / 2 + .5)
            row = math.floor(y + .5)
            return [(left + i, row, glyph) for i, glyph in enumerate(self.text)]
        return glyph_cells((self.text,), x, y)

    def on_screen(self) -> bool:
        return any(0 <= col < 200 and 0 <= row < 60 for col, row, _ in self.cells())


DRONE_ART = tuple(r"""   /\
__/  \__
\  /\  /
 \/  \/""".splitlines())


@dataclass
class KriosDrone:
    x: float
    y: float
    angle: float
    target_id: int | None
    born_at: float
    kind: str = "geran"

    def cells(self, x: float | None = None, y: float | None = None):
        return glyph_cells(DRONE_ART, self.x if x is None else x,
                           self.y if y is None else y)


@dataclass
class KriosGuitar:
    x: float
    y: float
    angle: float
    vx: float
    vy: float
    born_at: float

    def cells(self, x: float | None = None, y: float | None = None,
              angle: float | None = None):
        return glyph_cells(GUITAR_ART, self.x if x is None else x,
                           self.y if y is None else y,
                           self.angle if angle is None else angle)


@dataclass
class KriosGift:
    x: float
    y: float
    kind: str
    born_at: float

    def cells(self):
        art = {"draft": DRAFT_ART, "job": JOB_ART}.get(self.kind, MONEY_ART)
        return glyph_cells(art, self.x, self.y)


@dataclass
class KriosBruno:
    x: float
    y: float
    side: str
    vx: float
    vy: float
    born_at: float
    laser_state: str = "idle"
    laser_timer: float = 0.0
    aim: tuple[float, float] = (0.0, 0.0)
    target_id: int | None = None
    hit_players: set[int] = field(default_factory=set)
    fired: bool = False
    aim_old: tuple[float, float] = (0.0, 0.0)
    next_hit: float = 0.0
    hp: int = KRIOS_BRUNO_HP
    max_hp: int = KRIOS_BRUNO_HP
    hit: float = 0.0
