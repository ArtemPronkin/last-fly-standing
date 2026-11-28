"""ASCII assets and projectile geometry for Kirill Zhukov. Questions are data."""

import math
from dataclasses import dataclass, field
from pathlib import Path

QUESTIONS = tuple(line.strip() for line in Path(__file__).with_name("java-core-questions.txt")
                  .read_text(encoding="utf-8-sig").splitlines() if line.strip())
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
TERMINATOR_ART = tuple(r"""     .-=======-.
    /  _     _  \
   |  [X]   [o]  |
   |      ^      |
    \  |=====|  /
     '---===---'
      ___| |___
     / /|===|\ \
    /_/ |===| \_\
        | | |
       _|_|_|_
     I will be back
""".splitlines())
BOOK_WINDUP, BOOK_SWING = .3, .2
DRINK_SECONDS, RETURN_SECONDS, DEATH_SECONDS = 2.0, 1.5, 3.0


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
