"""ASCII assets and projectile geometry for Kirill Zhukov. Questions are data."""

import math
from dataclasses import dataclass, field
from pathlib import Path

QUESTIONS = tuple(line.strip() for line in Path(__file__).with_name("java-core-questions.txt")
                  .read_text(encoding="utf-8-sig").splitlines() if line.strip())
ENGLISH_QUESTIONS = tuple(Path(__file__).with_name("java-core-questions-en.txt")
                          .read_text(encoding="utf-8").splitlines())
QUESTION_TRANSLATIONS = dict(zip(QUESTIONS, ENGLISH_QUESTIONS, strict=True))
ZHUKOV_ART = tuple(r"""     .-======-.
    / ///////  \
   |  -     -  |
  (|  o     o  |)
   |     L     |
    \  `---'  /
     `-.___.-'
    ___|   |___
   /   \ V /   \
  /     `-'     \
 |               | _
 |    КИРИЛЛ     || |
 |     ЖУКОВ    _|| |
 |             /    `\
 |            (====  )
 |            (====_/
 |______________|
     |    |   |
     |____|___|
    /_____|___\
""".splitlines())
ZHUKOV_W, ZHUKOV_H = max(map(len, ZHUKOV_ART)), len(ZHUKOV_ART)
BOOK_ART = (".----------------.", "|джава методичка |", "|  Java Core    |", "'----------------'")
KEYBOARD_ART = (".------------------.", "| [][][][][][][][] |", "|  log.info() sout |", "'------------------'")
BOOK_WINDUP, BOOK_SWING = .3, .2
DRINK_SECONDS, RETURN_SECONDS, VU_INTRO_SECONDS, DEATH_SECONDS = 2.0, 1.5, 3.0, 5.0
COCONUT_FALL_SPEED = 26  # Rows per second.
COCONUT_INTERVAL, COCONUT_CRACK_SECONDS = 1.6, 1.5
COCONUT_RADIUS, COCONUT_DAMAGE = 22, 2
COCONUT_EFFECT_SECONDS = .85
COCONUT_SHAPE = ((-1.5, -1.5), (1.5, -1.5), (2.5, -.5), (2.5, .5),
                 (1.5, 1.5), (-1.5, 1.5), (-2.5, .5), (-2.5, -.5))


def glyph_cells(art, x, y, angle=0.0):
    """Rotate text around its center in screen units; spaces stay empty."""
    cx, cy = (max(map(len, art)) - 1) / 2, (len(art) - 1) / 2
    c, s = math.cos(angle), math.sin(angle)
    cells = {}
    for row, line in enumerate(art):
        for col, glyph in enumerate(line):
            if glyph != " ":
                dx, dy = col - cx, (row - cy) * 2
                cell = math.floor(x + dx * c - dy * s + .5), math.floor(y + (dx * s + dy * c) / 2 + .5)
                cells[cell] = glyph
    return [(col, row, glyph) for (col, row), glyph in cells.items()]


@dataclass
class TheoryQuestion:
    text: str
    x: float
    y: float
    vx: float
    vy: float
    hue: int
    angle: float = 0.0
    reflected: bool = False
    hit_players: set[int] = field(default_factory=set)

    def cells(self, x=None, y=None, angle=None):
        return glyph_cells((self.text,), self.x if x is None else x,
                           self.y if y is None else y, self.angle if angle is None else angle)


@dataclass
class FlyingKeyboard:
    x: float
    y: float
    vx: float
    vy: float
    angle: float = 0.0

    def cells(self, x=None, y=None, angle=None):
        return glyph_cells(KEYBOARD_ART, self.x if x is None else x,
                           self.y if y is None else y, self.angle if angle is None else angle)


@dataclass(eq=False)
class Coconut:
    x: float
    y: float
    landing_y: float
    hits: int
    outcome: str
    crack_remaining: float = COCONUT_CRACK_SECONDS

    @property
    def falling(self) -> bool:
        return self.y < self.landing_y

    @property
    def center(self) -> tuple[float, float]:
        age = COCONUT_CRACK_SECONDS - self.crack_remaining
        return self.x + math.sin(age * math.tau * 9) * .65, self.y

    def cells(self, position=None):
        age = COCONUT_CRACK_SECONDS - self.crack_remaining
        crack = r"/\|" if age > 1 else r".\." if age > .4 else "..."
        return glyph_cells((".-.", f"({crack})", "'-'"), *(self.center if position is None else position))
