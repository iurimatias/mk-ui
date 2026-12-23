"""The courtyard, title art and combat effects."""
import math
import random
from typing import List, Tuple

from .draw import Canvas, Screen

YELLOW, RED = 226, 196

# Outlined lettering, sharing the same baseline on both sides of the seal.
LETTERS = {
    "M": (" __  __ ", "|  \\/  |", "| .  . |", "| |\\/| |", "|_|  |_|"),
    "O": (" ____ ", "/ __ \\", "| || |", "| || |", "\\____/"),
    "R": (" ____ ", "|  _ \\", "| |_) )", "|  _ < ", "|_| \\_\\"),
    "T": ("______", "─┐  ┌─", " |  | ", " |  | ", " |__| "),
    "A": ("   __   ", "  /  \\  ", " / /\\ \\ ", " /─--─\\ ", "/_/  \\_\\"),
    "L": (" _    ", "| |   ", "| |   ", "| |__ ", "|____|"),
    "K": (" _  __", "| |/ /", "|   / ", "|   \\ ", "|_|\\_\\"),
    "B": (" ____ ", "|  _ \\", "| |_) )", "| |_) )", "|____/ "),
}

DRAGON = (
    "     .─╌╌╌╌╌╌─.    ",
    "   .'  _╌≡≡╌.  '.  ",
    "  /  .´  '▀≡≡╲_  \\ ",
    " |  /  (▄≡╬≡≡≡˙╲  |",
    " | ╱  .╌╯‾‾‾╲'=v' |",
    "  \\ '-'╌.╮   '⌄  / ",
    "   '. '─┘      .'  ",
    "     '╌╌────╌╌╌'   ",
)


def logo(scr: Screen, y: int, compact: bool = False) -> None:
    """Centre the seal between the words."""
    if compact or scr.cols < 104:
        left = ("╔╦╗ ╔═╗ ╦═╗ ╔╦╗ ╔═╗ ╦  ", "║║║ ║ ║ ╠╦╝  ║  ╠═╣ ║  ", "╩ ╩ ╚═╝ ╩╚═  ╩  ╩ ╩ ╩═╝")
        right = ("╦╔═ ╔═╗ ╔╦╗ ╔╗  ╔═╗ ╔╦╗", "╠╩╗ ║ ║ ║║║ ╠╩╗ ╠═╣  ║ ", "╩ ╩ ╚═╝ ╩ ╩ ╚═╝ ╩ ╩  ╩ ")
        for row in range(3):
            scr.center(y + row, left[row] + " " * 13 + right[row], YELLOW)
        scr.center(y, ".╌╌╌╌╌.", RED)
        scr.center(y + 1, "( '≡≡»  )", YELLOW)
        scr.center(y + 2, "'╌╌╌╌╌'", RED)
        return
    mid = min(scr.cols // 2 + 2, scr.cols - 51)
    for word, side in (("MORTAL", -1), ("KOMBAT", 1)):
        widths = [max(map(len, LETTERS[c])) for c in word]
        x = mid - 9 - sum(widths) if side < 0 else mid + 10
        for c, width in zip(word, widths):
            for i, row in enumerate(LETTERS[c]):
                scr.put(x, y + 1 + i, row.center(width), YELLOW)
            x += width
    for i, row in enumerate(DRAGON):
        for j, ch in enumerate(row):
            if ch != " ":
                rim = i in (0, 7) or j < (5 if i == 6 else 3) or j >= len(row.rstrip()) - 2
                color = RED if rim and (i >= 4 or j >= 10) else YELLOW
                scr.put(mid - 9 + j, y + i, ch, color)


CLOUD = (
    "   _╌╌.-·-.╌_    ",
    ".╌'         '╌╌.",
    "'╌╌╌.╌_    _.╌╌´",
    "      '╌╌╌´     ",
)
MOON = (
    "  .╌╌╌.  ",
    " / .≡-.\\ ",
    "( '≡≡»  )",
    " '.╌╌╌.' ",
)
GUARDIAN = (
    "   .≡≡≡.   ",
    "  /◦⌐^¬◦\\  ",
    "  {≡≡≡≡≡}  ",
    "  /╫╤═╤╫\\  ",
    "  /|ˉ-ˉ|\\  ",
    " (_/   \\_) ",
)
GATE = (
    "  '-.╌╌╌╌╌╌╌╌╌.-'  ",
    "   '╌┴┴┴┴┴┴┴┴┴╌'   ",
    "   _/╌╌╌╌╌╌╌╌╌\\_   ",
    ".-'      .      '-.",
    "  \\     / \\     /  ",
    "  |╌╌╌/╌╌╌╌╌\\╌╌╌|  ",
    "  |             |  ",
    "  /             \\  ",
    " /╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌\\ ",
)


class Courtyard:
    """Static scenery in character cells. Effects use a 2 by 4 dot grid per cell."""

    def __init__(self, cols: int, rows: int):
        self.cols, self.rows = cols, rows
        self.ground = rows * 4 - 5

    def draw(self, scr: Screen, x: int, y: int) -> None:
        w, h = self.cols, self.rows

        def stamp(cx: int, top: int, art: Tuple[str, ...], color: int) -> None:
            for i, line in enumerate(art):
                if top + i >= 0:
                    scr.put(x + cx - len(line) // 2, y + top + i, line, color)

        # Tile courses, the balustrade, then the courtyard gate.
        for i, pattern in enumerate(("═╤══:══╤══", "╌╌┴─╌╌┬─╌─", "┴─╌──┬─╌──")):
            scr.put(x, y + h - 3 + i, (pattern * (w // len(pattern) + 1))[:w], 237 + i)
        for i, pattern in enumerate(("╌╌╌╌", "╥:╥_", "====")):
            line = (pattern * (w // 4 + 1))[:w - 6]
            scr.put(x + 2, y + h - 6 + i, "|" + line + "|", 239 if i == 0 else 237)
        mid = w // 2
        for cx in (mid - 24, mid - 16, mid + 20):
            stamp(cx, h - 10, ("  /\\  ", " /::\\ ", "/:  :\\", "_/  \\_"), 238)
        stamp(mid, h - 12, GATE, 239)
        for cx in (8, w - 9):
            stamp(cx, h - 12, GUARDIAN, 242)
            stamp(cx, h - 6, (".----------.", "|___.._____|", "/__________\\"), 241)
        stamp(mid, h - 2, ("( ▓▀▀▄ )", "(_▀▄▄▓_)"), 238)
        if h >= 16:
            # Leave room for the moon between the first two clouds.
            centers = (w // 5, mid - 6, mid + 11, w * 4 // 5) if w >= 112 else (13, mid + 3, w - 12)
            for cx in centers:
                stamp(cx, h - 16, CLOUD, 61)
            stamp(w // 3, h - 16, MOON, YELLOW)
        else:
            for cx in (w // 5, mid + 5, w * 4 // 5):
                stamp(cx, 0, (" .-╌╌.╌╌.", "'╌╌╌.╌╌╌´"), 61)
            stamp(w // 3, 0, (" .╌╌. ", "(╌≡»╌)"), YELLOW)


class Spark:
    __slots__ = ("x", "y", "vx", "vy", "life", "color")

    def __init__(self, x: float, y: float, vx: float, vy: float, life: float, color: int):
        self.x, self.y, self.vx, self.vy, self.life, self.color = x, y, vx, vy, life, color


class Effects:
    def __init__(self) -> None:
        self.sparks: List[Spark] = []
        self.words: List[List] = []      # x, y, text, colour, life   (cells)
        self.bursts: List[List] = []     # kind, x, colour, age
        self.shake = 0.0

    def burst(self, x: float, y: float, color: int, n: int = 14, speed: float = 55) -> None:
        for _ in range(n):
            a, v = random.uniform(0, math.tau), random.uniform(.3, 1) * speed
            self.sparks.append(Spark(x, y, math.cos(a) * v, math.sin(a) * v - 14,
                                     random.uniform(.2, .55), color))

    def word(self, x: float, y: float, text: str, color: int) -> None:
        self.words.append([x, y, text, color, .9])

    def ground(self, kind: str, x: float, color: int) -> None:
        self.bursts.append([kind, x, color, 0.0])

    def update(self, dt: float) -> None:
        self.shake = max(0.0, self.shake - dt)
        for s in self.sparks:
            s.x, s.y, s.vy, s.life = s.x + s.vx * dt, s.y + s.vy * dt, s.vy + 120 * dt, s.life - dt
        self.sparks = [s for s in self.sparks if s.life > 0]
        for w in self.words:
            w[1] -= dt * 2.6
            w[4] -= dt
        self.words = [w for w in self.words if w[4] > 0]
        for b in self.bursts:
            b[3] += dt
        self.bursts = [b for b in self.bursts if b[3] < .6]

    def draw(self, cv: Canvas, ground: float) -> None:
        for kind, x, color, age in self.bursts:
            h = math.sin(min(1, age / .6) * math.pi) * 34
            if kind in ("geyser", "flame"):
                for k in range(-4, 5):
                    top = h * (1 - abs(k) * .13) + math.sin(age * 40 + k * 2) * 2
                    cv.line(x + k, ground, x + k * 1.5, ground - top, color if k % 2 else (220 if kind == "flame" else 231), 1 + abs(k) % 2)
            else:                                            # roots
                for k in (-3, -1, 1, 3):
                    pts = [(x + k * 3 + math.sin(i * 1.1 + k) * 3, ground - h * .7 * i / 6) for i in range(7)]
                    cv.path(pts, color)
        for s in self.sparks:
            cv.dot(s.x, s.y, s.color)


def draw_shot(cv: Canvas, name: str, x: float, y: float, face: int, color: int, t: float) -> None:
    if name == "spear":
        cv.line(x - 22 * face, y, x, y, 180, 2)
        cv.path([(x - 6 * face, y - 3), (x, y), (x - 6 * face, y + 3)], color)
    elif name == "ice":
        for i in range(3):
            a = t * 7 + i * math.pi / 3
            dx, dy = math.cos(a) * 5, math.sin(a) * 5
            cv.line(x - dx, y - dy, x + dx, y + dy, 159 if i else color)
    elif name == "flock":
        for i, (dx, dy) in enumerate(((0, 0), (-9, -5), (-10, 5), (-17, 0))):
            px, py = x + dx * face, y + dy
            wing = 3.5 * math.sin(t * 26 + i)
            cv.path([(px - 4, py - wing), (px, py), (px + 4, py - wing)], 255)
            cv.line(px, py, px + 3 * face, py + 1, color)
    elif name == "boulder":
        cv.disc((x, y), 6, 246, 243)
        a = t * 9
        cv.line(x, y, x + math.cos(a) * 5, y + math.sin(a) * 5, color)
    else:                                                    # sound wave
        for k in range(3):
            r = 5 + k * 4
            pts: List[Tuple[float, float]] = []
            for i in range(-5, 6):
                a = i * .22
                pts.append((x + (math.cos(a) * r - 9) * face, y + math.sin(a) * r * 1.3))
            cv.path(pts, color if k % 2 else 215)


def hp_color(frac: float) -> int:
    return 71 if frac > .5 else 178 if frac > .25 else 167
