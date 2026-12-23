"""Cell screen, braille dot canvas, and the jointed fighters drawn on it."""
import math
import os
from typing import Dict, List, Optional, Tuple

from .roster import Fighter

Point = Tuple[float, float]


# Fine-tune the title and HUD colours on RGB terminals. Other terminals
# use the nearest available entries in the 256-colour palette.
RGB = {
    40: "49;198;46", 45: "27;206;232", 61: "66;88;170", 71: "73;186;61",
    196: "244;38;15", 220: "249;211;20", 226: "255;237;41",
}


class Screen:
    """A grid of coloured characters that only sends changed rows to the terminal."""

    def __init__(self, cols: int, rows: int):
        self.cols, self.rows = cols, rows
        truecolor = os.getenv("COLORTERM") in ("truecolor", "24bit") or os.getenv("TERM_PROGRAM") == "iTerm.app"
        self.colors = [f"2;{RGB[c]}" if truecolor and c in RGB else f"5;{c}" for c in range(256)]
        self.sent: List[Optional[str]] = [None] * rows
        self.clear()

    def clear(self) -> None:
        blank = (" ", 250, 0, False, False)
        self.cells = [[blank] * self.cols for _ in range(self.rows)]

    def put(self, x: int, y: int, text: str, fg: int = 250, bg: int = 0, bold: bool = False,
            underline: bool = False) -> None:
        if 0 <= y < self.rows:
            row = self.cells[y]
            for i, ch in enumerate(text):
                if 0 <= x + i < self.cols:
                    row[x + i] = (ch, fg, bg, bold, underline)

    def center(self, y: int, text: str, fg: int = 250, bg: int = 0, bold: bool = False) -> None:
        self.put((self.cols - len(text)) // 2, y, text, fg, bg, bold)

    def _row(self, y: int) -> str:
        out, last = [], None
        for ch, fg, bg, bold, underline in self.cells[y]:
            style = (fg, bg, bold, underline)
            if style != last:
                back = f";48;{self.colors[bg or 16]}"
                out.append(f"\x1b[0{';1' if bold else ''}{';4' if underline else ''};38;{self.colors[fg]}{back}m")
                last = style
            out.append(ch)
        return "".join(out)

    def flush(self) -> str:
        out = []
        for y in range(self.rows):
            row = self._row(y)
            if row != self.sent[y]:
                self.sent[y] = row
                out.append(f"\x1b[{y + 1};1H{row}")
        return "\x1b[?2026h" + "".join(out) + "\x1b[0m\x1b[?2026l" if out else ""

    def text(self) -> str:
        return "\n".join("".join(c[0] for c in row).rstrip() for row in self.cells)


BITS = ((0x01, 0x08), (0x02, 0x10), (0x04, 0x20), (0x40, 0x80))


# Each glyph as the dots it roughly covers, four rows of two.
SHAPES = {
    "_": "00 00 00 11", "-": "00 11 00 00", "~": "00 00 11 00", '"': "11 00 00 00", "=": "00 11 00 11",
    "|": "10 10 10 10", "!": "01 01 01 01", "/": "01 01 10 10", "\\": "10 10 01 01",
    "(": "01 10 10 01", ")": "10 01 01 10", "<": "01 10 01 00", ">": "10 01 10 00",
    "'": "01 00 00 00", "`": "10 00 00 00", ".": "00 00 00 10", ",": "00 00 01 01", ":": "00 10 00 10",
    "%": "10 01 10 01", "#": "11 11 11 11", "+": "01 11 01 00",
}


def _glyphs() -> List[str]:
    """For all 256 dot patterns, the character that looks most like it."""
    shapes = []
    for ch, rows in SHAPES.items():
        shapes.append((ch, sum(BITS[r][k] for r, row in enumerate(rows.split()) for k in (0, 1) if row[k] == "1")))
    return [" "] + [min(shapes, key=lambda s: bin(s[1] ^ mask).count("1"))[0].replace("!", "|")
                    for mask in range(1, 256)]


ASCII = _glyphs()


class Canvas:
    """Dots at 2x4 per character cell. 0 is empty, otherwise a 256-colour."""

    ascii = False      # draw with / \\ | _ = instead of braille dots

    def __init__(self, cols: int, rows: int):
        self.cols, self.rows = cols, rows
        self.w, self.h = cols * 2, rows * 4
        self.dots = [[0] * self.w for _ in range(self.h)]

    def copy(self) -> "Canvas":
        c = Canvas.__new__(Canvas)
        c.cols, c.rows, c.w, c.h = self.cols, self.rows, self.w, self.h
        c.dots = [r[:] for r in self.dots]
        return c

    def dot(self, x: float, y: float, color: int) -> None:
        xi, yi = int(x), int(y)
        if 0 <= xi < self.w and 0 <= yi < self.h:
            self.dots[yi][xi] = color

    def line(self, x0: float, y0: float, x1: float, y1: float, color: int, step: int = 1) -> None:
        n = int(max(abs(x1 - x0), abs(y1 - y0))) or 1
        for i in range(0, n + 1, step):
            self.dot(x0 + (x1 - x0) * i / n, y0 + (y1 - y0) * i / n, color)

    def path(self, pts: List[Point], color: int, step: int = 1) -> None:
        for a, b in zip(pts, pts[1:]):
            self.line(a[0], a[1], b[0], b[1], color, step)

    def capsule(self, a: Point, b: Point, ra: float, rb: float, edge: int, fill: int,
                pattern: int = 0) -> None:
        """A limb: solid outline, textured inside, hiding whatever is behind it."""
        r = max(ra, rb)
        ax, ay = a
        dx, dy = b[0] - ax, b[1] - ay
        ll = dx * dx + dy * dy or 1e-6
        for y in range(max(0, int(min(a[1], b[1]) - r - 1)), min(self.h, int(max(a[1], b[1]) + r + 2))):
            row = self.dots[y]
            for x in range(max(0, int(min(ax, b[0]) - r - 1)), min(self.w, int(max(ax, b[0]) + r + 2))):
                t = ((x - ax) * dx + (y - ay) * dy) / ll
                t = 0.0 if t < 0 else 1.0 if t > 1 else t
                dist = math.hypot(x - ax - dx * t, y - ay - dy * t)
                rad = ra + (rb - ra) * t
                if dist <= rad + .3:
                    if dist > rad - .8:
                        row[x] = edge
                    elif Canvas.ascii and pattern < 2:      # one tidy dash per cell
                        row[x] = fill if y % 4 == 1 else 0
                    elif pattern == 0:
                        row[x] = fill if (x + y) % 2 == 0 else 0
                    elif pattern == 1:
                        row[x] = fill if y % 2 == 0 else 0
                    else:
                        row[x] = fill if pattern == 2 else 0

    def disc(self, c: Point, r: float, edge: int, fill: int, pattern: int = 0) -> None:
        self.capsule(c, c, r, r, edge, fill, pattern)

    def blit(self, scr: Screen, ox: int, oy: int) -> None:
        for cy in range(self.rows):
            rows = self.dots[cy * 4:cy * 4 + 4]
            for cx in range(self.cols):
                mask, seen = 0, {}  # type: int, Dict[int, int]
                x = cx * 2
                for r in range(4):
                    row = rows[r]
                    for k in (0, 1):
                        col = row[x + k]
                        if col:
                            mask |= BITS[r][k]
                            seen[col] = seen.get(col, 0) + 1
                if mask:
                    color = max(seen, key=seen.get) if len(seen) > 1 else next(iter(seen))
                    scr.put(ox + cx, oy + cy, ASCII[mask] if Canvas.ascii else chr(0x2800 + mask), color)


# ---------------------------------------------------------------- poses
# Angles in degrees: 0 hangs down, + swings toward the opponent, 180 is up.
# lean, front arm (upper, lower), back arm, front leg, back leg, body rotation
Pose = Tuple[float, ...]
POSES: Dict[str, Pose] = {
    "idle":      (6, 38, 118, 14, 104, 28, -8, -20, -36, 0),
    "walk":      (12, 34, 112, 10, 100, 42, 4, -34, -56, 0),
    "cock":      (-10, -38, 62, 24, 118, 30, -14, -16, -40, 0),
    "cock_leg":  (-10, 50, 130, 10, 100, 70, -20, -8, -20, 0),
    "punch":     (20, 88, 90, -30, 70, 40, 0, -34, -44, 0),
    "kick":      (-22, 34, 110, -34, 30, 96, 92, -6, -12, 0),
    "sweep":     (30, 40, 100, -40, 10, 72, 74, 50, -76, 0),
    "upper":     (-6, 160, 172, -24, 60, 22, -10, -16, -24, 0),
    "grab":      (24, 84, 96, 74, 92, 42, 0, -30, -44, 0),
    "block":     (-4, 62, 164, 46, 158, 26, -14, -22, -38, 0),
    "duck":      (24, 54, 150, 40, 146, 82, -34, 36, -84, 0),
    "jump":      (8, 64, 120, -52, -16, 76, -24, 30, -62, 0),
    "stun":      (-28, 44, 66, -56, -20, 36, 6, -8, -30, 0),
    "down":      (0, 24, 10, -30, -14, 14, -10, -4, -12, -86),
    "cast":      (14, 98, 86, 104, 88, 36, -4, -30, -42, 0),
    "buff":      (-4, 112, 168, -112, -168, 24, -8, -22, -34, 0),
    "win":       (-2, 168, 176, -30, 66, 16, -4, -14, -20, 0),
}


def ease(cur: Pose, goal: Pose, k: float) -> Pose:
    return tuple(c + (g - c) * k for c, g in zip(cur, goal))


def _along(p: Point, deg: float, length: float, face: int) -> Point:
    a = math.radians(deg)
    return p[0] + math.sin(a) * length * face, p[1] + math.cos(a) * length


def draw_fighter(cv: Canvas, spec: Fighter, x: float, ground: float, face: int, pose: Pose,
                 scale: float = 1.0, lift: float = 0.0, flash: bool = False, t: float = 0.0,
                 breathe: float = 0.0) -> Dict[str, Point]:
    """Draw one fighter standing on `ground`; returns joint positions for effects."""
    lean, af1, af2, ab1, ab2, lf1, lf2, lb1, lb2, rot = pose
    s = scale
    bulk = spec.bulk * s
    hip = (0.0, 0.0)
    neck = _along(hip, 180 - lean, (14 + breathe) * s, face)
    head = _along(neck, 180 - lean * .5, 5.4 * s, face)
    shoulder = _along(neck, -lean, 1.5 * s, face)
    j = {"hip": hip, "neck": neck, "head": head, "shoulder": shoulder}
    for tag, root, up, low, l1, l2 in (("af", shoulder, af1, af2, 8, 8.5), ("ab", shoulder, ab1, ab2, 8, 8.5),
                                       ("lf", hip, lf1, lf2, 10.5, 10.5), ("lb", hip, lb1, lb2, 10.5, 10.5)):
        mid = _along(root, up, l1 * s, face)
        j[tag + "1"], j[tag + "2"] = mid, _along(mid, low, l2 * s, face)
    if abs(rot) > .5:
        a = math.radians(rot * face)
        ca, sa = math.cos(a), math.sin(a)
        j = {k: (px * ca - py * sa, px * sa + py * ca) for k, (px, py) in j.items()}
    foot = 2.0 * bulk
    floor = max(p[1] for p in j.values())
    j = {k: (px + x, py - floor + ground - foot - lift) for k, (px, py) in j.items()}

    main, dark, acc = (231, 231, 231) if flash else (spec.color, spec.dark, spec.accent)
    skin = 231 if flash else 180
    if spec.name == "Moss":
        skin = main

    def limb(a: str, b: str, c: str, col: int, r: float, end: int, foot_like: bool) -> None:
        cv.capsule(j[a], j[b], r * 1.1 * bulk, r * .9 * bulk, col, col)
        cv.capsule(j[b], j[c], r * .9 * bulk, r * .7 * bulk, col, col, 1)
        px, py = j[c]
        if foot_like:
            cv.capsule((px, py), (px + 3 * s * face, py + .4), 1.6 * bulk, 1.3 * bulk, end, end, 2)
        else:
            cv.disc((px, py), 1.9 * bulk, end, end, 2)

    limb("shoulder", "ab1", "ab2", dark, 1.9, skin, False)
    limb("hip", "lb1", "lb2", dark, 2.4, dark, True)
    limb("hip", "lf1", "lf2", main, 2.5, acc, True)
    cv.capsule(j["hip"], j["neck"], 3.0 * bulk, 4.0 * bulk, main, main)
    cv.capsule(j["hip"], j["hip"], 2.6 * bulk, 2.6 * bulk, acc, acc, 1)
    _head(cv, spec, j, s, face, main, acc, skin, t)
    limb("shoulder", "af1", "af2", main, 2.0, skin, False)
    if spec.name == "Tempo":                       # drumsticks
        for a, b in (("af1", "af2"), ("ab1", "ab2")):
            (px, py), (qx, qy) = j[a], j[b]
            n = math.hypot(qx - px, qy - py) or 1
            cv.line(qx, qy, qx + (qx - px) / n * 6 * s, qy + (qy - py) / n * 6 * s, 230)
    return j


def _head(cv: Canvas, spec: Fighter, j: Dict[str, Point], s: float, face: int,
          main: int, acc: int, skin: int, t: float) -> None:
    hx, hy = j["head"]
    nx, ny = j["neck"]
    n = math.hypot(hx - nx, hy - ny) or 1
    ux, uy = (hx - nx) / n, (hy - ny) / n        # "up" for this head
    fx, fy = -uy * face, ux * face               # "forward"

    def at(f: float, u: float) -> Point:
        return hx + (fx * f + ux * u) * s, hy + (fy * f + uy * u) * s

    if spec.name == "Brine":                      # brass diving helmet
        cv.capsule(at(-3, -4.5), at(3, -4.5), 1.5 * s, 1.5 * s, acc, acc, 2)
        cv.disc((hx, hy), 6.0 * s, acc, acc)
        cv.disc(at(2.4, .4), 3.0 * s, 231, main, 3)
        cv.disc(at(-.5, 6.3), 1.0 * s, acc, acc, 2)
        return
    if spec.name == "Quill":                      # folded paper hat, trailing scarf
        cv.disc((hx, hy), 4.0 * s, skin, skin)
        cv.dot(*at(2.2, .6), 16)
        for k in range(6):
            a, b = at(-5, 2.0 + k * .8), at(5, 2.0 + k * .8)
            f = 1 - k / 6
            cv.line(hx + (a[0] - hx) * f + ux * k * .5, a[1], hx + (b[0] - hx) * f + ux * k * .5, b[1], acc)
        pts = [(nx - face * k * 1.6 * s, ny + math.sin(t * 7 + k * .8) * k * .25) for k in range(8)]
        cv.path(pts, main)
        cv.path([(px, py + 1) for px, py in pts], main)
        return
    if spec.name == "Moss":                       # leafy crown on a boulder head
        cv.disc((hx, hy), 5.6 * s, 0, 0, 3)          # gap so the head reads
        cv.disc((hx, hy), 5.0 * s, 150, spec.dark, 1)
        for k in (-2, -1, 0, 1, 2):
            sway = math.sin(t * 2 + k) * .8
            tip = at(k * 2.4 + sway, 9.5 - abs(k) * 1.1)
            cv.line(*at(k * 1.2, 4), *tip, acc if k % 2 == 0 else main)
            cv.disc(tip, .9 * s, acc if k % 2 == 0 else main, main, 2)
        cv.disc(at(2.4, .4), 1.2 * s, 226, 226, 2)
        return
    cv.disc((hx, hy), 4.4 * s, skin, skin)        # headphones
    cv.path([at(5.4 * math.sin(a), 5.4 * math.cos(a)) for a in (-1.5, -1, -.5, 0, .5, 1, 1.5)], acc)
    cv.disc(at(-.4, 0), 2.0 * s, acc, main, 2)
    cv.dot(*at(3, .8), 16)
