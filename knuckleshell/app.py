"""Screens, prompt and main loop."""
import argparse
import math
import os
import random
import select
import signal
import sys
import termios
import time
import tty
from typing import Any, Dict, List, Optional, Tuple

from .ai import CPU, LEVELS
from .draw import POSES, Canvas, Pose, Screen, draw_fighter, ease
from .engine import Match
from .ninja import draw_ninja
from .roster import BASICS, ROSTER, SCORPION, SUB_ZERO, Fighter, find_fighter
from .scene import Courtyard, Effects, draw_shot, hp_color, logo

MIN_COLS, MIN_ROWS = 80, 24
FPS = 30
DIM, TEXT, PROMPT, GOLD, ALERT = 244, 252, 40, 226, 196
LAST_WORD_TIME = 9.0


class Prompt:
    """A one-line editor with history."""

    def __init__(self) -> None:
        self.text = ""
        self.history: List[str] = []
        self.at = 0
        self.recalled = False    # recalled lines do not earn the full-word bonus

    def key(self, k: str) -> Optional[str]:
        if k == "enter":
            line, self.text = self.text.strip(), ""
            if line and (not self.history or self.history[-1] != line):
                self.history.append(line)
            self.at = len(self.history)
            return line
        if k == "backspace":
            self.text = self.text[:-1]
        elif k == "clear":
            self.text, self.recalled = "", False
        elif k == "word":
            self.text = self.text.rstrip().rpartition(" ")[0]
            self.text += " " if self.text else ""
        elif k in ("up", "down") and self.history:
            self.at = max(0, min(len(self.history), self.at + (-1 if k == "up" else 1)))
            self.text = self.history[self.at] if self.at < len(self.history) else ""
            self.recalled = bool(self.text)
        elif len(k) == 1 and len(self.text) < 60:
            self.text += k
        if not self.text:
            self.recalled = False
        return None


def unfinished(data: bytes) -> bool:
    """True if data stops partway through an escape sequence such as an arrow key."""
    tail = data[data.rfind(b"\x1b"):] if b"\x1b" in data else b""
    return tail in (b"\x1b", b"\x1b[", b"\x1bO") or \
        tail.startswith(b"\x1b[") and all(c in b"0123456789;" for c in tail[2:])


def decode(data: str) -> List[str]:
    """Raw terminal bytes -> key names."""
    keys, i = [], 0
    names = {"A": "up", "B": "down", "C": "right", "D": "left"}
    while i < len(data):
        c = data[i]
        if c == "\x1b":
            if i + 1 < len(data) and data[i + 1] in "[O":
                j = i + 2
                while j < len(data) and not data[j].isalpha() and data[j] != "~":
                    j += 1
                if j < len(data) and data[j] in names:
                    keys.append(names[data[j]])
                i = j + 1
                continue
            keys.append("esc")
        elif c in "\r\n":
            keys.append("enter")
        elif c in "\x7f\x08":
            keys.append("backspace")
        elif c == "\t":
            keys.append("tab")
        elif c == "\x15":
            keys.append("clear")
        elif c == "\x17":
            keys.append("word")
        elif c.isprintable():
            keys.append(c)
        i += 1
    return keys


class View:
    """What a fighter currently looks like, eased toward what it is doing."""

    def __init__(self, x: float) -> None:
        self.pose: Pose = POSES["idle"]
        self.action = "idle"
        self.x = x
        self.lift = 0.0
        self.flash = 0.0
        self.hp = 1.0      # trailing bar


class Game:
    def __init__(self, level: int = 0, pick: Optional[Fighter] = None, watch: bool = False,
                 seed: Optional[int] = None) -> None:
        self.rng = random.Random(seed)
        self.level, self.watch = level, watch
        self.t = 0.0
        self.quit = False
        self.prompt = Prompt()
        self.state = "title"
        self.state_t = 0.0
        self.log: List[List[Tuple[str, int]]] = []
        self.note = ""
        self.scene: Optional[Courtyard] = None
        self.paused = False
        self.score = 0
        self.ladder: List[Fighter] = []
        self.rung = 0
        self.me = pick or SUB_ZERO
        self.match: Optional[Match] = None
        self.phrase_ok = False
        self.lost = False
        if watch:
            self.me = pick or self.rng.choice(ROSTER)
            self.start_ladder()
        elif pick:
            self.start_ladder()

    # -- flow ------------------------------------------------------------
    def go(self, state: str) -> None:
        self.state, self.state_t = state, 0.0

    def say(self, *parts: Any) -> None:
        """say("text", colour, "text", colour...)"""
        self.log.append([(parts[i], parts[i + 1]) for i in range(0, len(parts), 2)])
        del self.log[:-40]

    def start_ladder(self) -> None:
        self.ladder = [f for f in ROSTER if f is not self.me]
        self.rng.shuffle(self.ladder)
        if self.me in (SUB_ZERO, SCORPION):
            rival = SCORPION if self.me is SUB_ZERO else SUB_ZERO
            self.ladder.remove(rival)
            self.ladder.insert(0, rival)
        self.rung, self.score = 0, 0
        self.start_match()

    def start_match(self) -> None:
        foe = self.ladder[self.rung]
        self.match = Match(self.me, foe)
        level = LEVELS[min(len(LEVELS) - 1, self.level + self.rung)]
        self.cpus = [CPU(1, level, self.rng)]
        if self.watch:
            self.cpus.append(CPU(0, level, self.rng))
        self.log = []
        self.say(f"Bout {self.rung + 1} of {len(self.ladder)}: ", DIM, foe.name, foe.color,
                 f", {foe.title}. ", TEXT, f"({level.name})", DIM)
        self.reset_views()
        self.go("intro")

    def reset_views(self) -> None:
        assert self.match
        self.views = [View(b.x) for b in self.match.f]
        self.fx = Effects()
        self.phrase_ok = False

    # -- input -----------------------------------------------------------
    def key(self, k: str) -> None:
        if self.state == "title":
            self.note = ""
            if k == "esc":
                self.quit = True
            elif k == "tab":
                self.go("select")
                self.prompt = Prompt()
            else:
                self.me = SUB_ZERO
                self.start_ladder()
            return
        if k == "esc":
            if self.state == "select":
                self.prompt = Prompt()
                self.go("title")
            elif self.state in ("intro", "fight"):
                self.paused = not self.paused
            return
        recalled = self.prompt.recalled
        line = self.prompt.key(k)
        if line is None:
            return
        self.prompt.recalled = False
        self.submit(line, recalled)

    def submit(self, line: str, recalled: bool = False) -> None:
        word = line.lower()
        self.note = ""
        if self.state == "lastword":
            if self.match and word == self.me.last_word:
                self.phrase_ok = True
                self.finisher()
            elif word:
                self.note = "Not quite. Type it exactly!"
            return
        if word in ("quit", "exit", "q"):
            self.quit = True
        elif word == "ascii":
            Canvas.ascii = not Canvas.ascii
        elif self.state == "select":
            pick = find_fighter(word)
            if pick:
                self.me = pick
                self.start_ladder()
            elif word.startswith("level"):
                self.set_level(word[5:].strip())
            elif word:
                self.note = f"No fighter called '{line}'. Type a name or 1-{len(ROSTER)}."
        elif self.state == "result":
            if word in ("", "again", "y", "yes"):
                self.start_match() if self.lost else self.go("select")
            else:
                self.go("select")
        elif word == "select" and self.state in ("intro", "fight"):
            self.paused = False
            self.go("select")
        elif word in ("pause", "resume"):
            self.paused = not self.paused
        elif word in ("help", "moves", "?"):
            self.paused = True
        elif self.state in ("fight", "intro") and self.match and not self.watch:
            if self.paused:
                self.paused = False
            if not word:
                return
            orders, bad = self.match.parse(0, line)
            if recalled:
                for o in orders:
                    o.full = False
            self.say("mkombat", PROMPT, "> ", TEXT, line, TEXT)
            if bad:
                self.say(f"unknown move: {' '.join(bad)}", ALERT, "  (try: help)", DIM)
            if self.match.command(0, orders):
                self.say("Queue full, extra moves dropped.", DIM)

    def set_level(self, text: str) -> None:
        names = [lv.name for lv in LEVELS]
        if text.isdigit() and 1 <= int(text) <= len(names):
            self.level = int(text) - 1
        elif text in names:
            self.level = names.index(text)
        else:
            self.note = "Levels: " + ", ".join(f"{i + 1} {n}" for i, n in enumerate(names))

    # -- time ------------------------------------------------------------
    def update(self, dt: float) -> None:
        self.t += dt
        if self.paused:
            return
        self.state_t += dt
        m = self.match
        if self.state in ("title", "select") or not m:
            return
        if self.state == "intro" and self.state_t > 1.8:
            self.go("fight")
            self.say(f"Round {m.round}... FIGHT!", GOLD)
        elif self.state == "fight":
            for cpu in self.cpus:
                cpu.update(m, dt)
            m.update(dt)
        elif self.state == "lastword" and self.state_t > LAST_WORD_TIME:
            self.say("The moment passes.", DIM)
            self.go("over")
        elif self.state == "over" and self.state_t > 2.8:
            self.after_round()
        for kind, data in m.drain():
            self.on_event(kind, data)
        self.fx.update(dt)
        for b, v in zip(m.f, self.views):
            self.animate(b, v, dt)

    def after_round(self) -> None:
        m = self.match
        assert m
        a, b = m.f[0].wins, m.f[1].wins
        if max(a, b) < 2 or a == b:
            m.new_round()
            self.reset_views()
            self.go("intro")
            return
        self.lost = b > a
        if not self.lost and self.rung + 1 < len(self.ladder):
            self.rung += 1
            self.start_match()
        elif self.watch:
            self.me = self.rng.choice(ROSTER)
            self.start_ladder()
        else:
            self.go("result")

    def finisher(self) -> None:
        m = self.match
        assert m
        self.score += 1000
        me, foe = m.f
        self.say(me.spec.name, me.spec.color, " gets the last word! ", GOLD, "+1000", GOLD)
        self.fx.shake = .5
        for k in range(4):
            self.fx.burst(self.dot_x(foe.x) + k * 4, self.scene.ground - 20 if self.scene else 30,
                          (me.spec.color, 230, 215, 231)[k], 26, 95)
        self.go("over")

    def animate(self, b: Any, v: View, dt: float) -> None:
        k = 1 - math.exp(-dt * 20)
        name, m = b.phase, b.order.move if b.order else None
        if b.phase == "windup" and m:
            name = {"step": "walk", "shot": "cast", "ground": "buff", "heal": "buff", "armor": "buff",
                    "charge": "buff"}.get(m.kind, "cock_leg" if m.pose in ("kick", "sweep") else "cock")
        elif b.phase == "recover" and m:
            name = m.pose if b.age < .28 else "idle"
        if self.state == "over" and self.match and self.match.winner == b.side:
            name = "win"
        v.action = name
        v.pose = ease(v.pose, POSES.get(name, POSES["idle"]), k)
        target = 15 * math.sin(min(1, b.age / .8) * math.pi) if b.phase == "jump" else 0
        if self.phrase_ok and b.side == 1:            # launched out of the arena
            v.x += 34 * dt
            target = 60 * math.sin(min(1, self.state_t / 1.5) * math.pi)
            spin = list(v.pose)
            spin[-1] = -86 - self.state_t * 400
            v.pose = tuple(spin)
            v.lift = target
        else:
            v.lift += (target - v.lift) * min(1, k * 1.5)
            v.x += (b.x - v.x) * min(1, k * 1.2)
        v.flash = max(0.0, v.flash - dt)
        v.hp += (b.hp_frac - v.hp) * min(1, dt * 2.5) if v.hp > b.hp_frac else b.hp_frac - v.hp

    # -- events to words and sparks ----------------------------------------
    def dot_x(self, wx: float) -> float:
        cols = self.scene.cols if self.scene else 80
        return ((cols - 80) / 2 + wx) * 2

    def on_event(self, kind: str, d: Dict[str, Any]) -> None:
        m = self.match
        assert m
        ground = self.scene.ground if self.scene else 50
        if kind == "round_over":
            self.round_over(d["winner"], d["how"])
            return
        side = d["side"]
        b, o = m.f[side], m.f[1 - side]
        who, col = b.spec.name, b.spec.color
        mv = d.get("move")
        bx, ox = self.dot_x(b.x), self.dot_x(o.x)
        if kind == "start":
            if mv.dmg or mv.cost:
                tail = "!" if not d["full"] else "!  full-word power"
                self.say(f"{who}: {mv.label}", col, tail, GOLD if d["full"] else col)
        elif kind == "hit":
            dmg = max(1, round(d["dmg"]))
            combo = f"  {d['combo']}-hit combo!" if d["combo"] > 1 else ""
            percent = max(1, round(100 * d["dmg"] / o.spec.hp))
            self.say(o.spec.name, o.spec.color, f" takes {percent}% damage!", TEXT,
                     " Guard broken!" if d["broke"] else "", ALERT, combo, GOLD)
            if mv.kind == "ground":
                self.fx.ground(mv.name, ox, col)
            height = {"high": 38, "mid": 26, "low": 8}[mv.height]
            heavy = dmg >= 13
            self.fx.burst(ox, ground - height, col, 26 if heavy else 13, 75 if heavy else 50)
            self.fx.word(o.x, 3.5, f"-{dmg}", ALERT if heavy else GOLD)
            self.views[1 - side].flash = .10
            if heavy:
                self.fx.shake = .22
            if side == 0:
                self.score += dmg * 10 * d["combo"]
        elif kind == "blocked":
            self.say(who, col, " blocked the attack.", TEXT)
            self.fx.word(b.x, 3.5, "block", 110)
            self.fx.burst(bx, ground - 28, 250, 6, 30)
        elif kind == "perfect":
            self.say(who, col, " reads it. ", TEXT, "Perfect block!", GOLD)
            self.fx.word(b.x, 3.5, "PERFECT", 229)
            self.fx.burst(bx, ground - 28, 229, 18, 60)
            if side == 0:
                self.score += 150
        elif kind == "whiff":
            why = {"range": f" swings short with the {mv.label.lower()}.",
                   "duck": f"'s {mv.label.lower()} sails overhead.",
                   "jump": f"'s {mv.label.lower()} hits nothing but stone.",
                   "down": " waits for them to get up."}[d["why"]]
            self.say(who, col, why, DIM)
            if mv.kind == "ground":
                self.fx.ground(mv.name, ox, col)
        elif kind == "heal":
            self.say(who, col, f" recovers {round(d['amount'])} health.", TEXT)
            self.fx.burst(bx, ground - 30, 150, 16, 35)
            self.fx.word(b.x, 3.5, f"+{round(d['amount'])}", 150)
        elif kind == "buff":
            self.say(who, col, " braces: half damage for 5s." if mv.kind == "armor"
                     else " winds up: next hit doubled.", TEXT)
            self.fx.burst(bx, ground - 26, b.spec.accent, 18, 40)
        elif kind == "no_energy" and side == 0:
            self.say(f"Not enough energy for {mv.label} ({mv.cost}).", ALERT)

    def round_over(self, winner: Optional[int], how: str) -> None:
        m = self.match
        assert m
        if winner is None:
            self.say("Dead even. Both take the round.", GOLD)
            self.go("over")
            return
        w = m.f[winner]
        self.say(w.spec.name, w.spec.color, " wins on time." if how == "time" else " wins the round!", GOLD)
        if winner == 0:
            self.score += 500 + int(m.clock) * 10
        self.fx.shake = .3
        if winner == 0 and how == "ko" and w.wins == 2 and m.f[1].wins < 2 and not self.watch:
            self.prompt = Prompt()
            self.go("lastword")
        else:
            self.go("over")

    # -- drawing -----------------------------------------------------------
    def draw(self, scr: Screen) -> None:
        scr.clear()
        if scr.cols < MIN_COLS or scr.rows < MIN_ROWS:
            scr.center(scr.rows // 2, f"Make the window at least {MIN_COLS}x{MIN_ROWS}", GOLD)
            scr.center(scr.rows // 2 + 1, f"now {scr.cols}x{scr.rows}", DIM)
            return
        {"title": self.draw_title, "select": self.draw_select,
         "result": self.draw_result}.get(self.state, self.draw_fight)(scr)

    def courtyard(self, cols: int, rows: int) -> Courtyard:
        if not self.scene or (self.scene.cols, self.scene.rows) != (cols, rows):
            self.scene = Courtyard(cols, rows)
        return self.scene

    def draw_header(self, scr: Screen) -> Tuple[int, int, int, int]:
        cols = min(scr.cols, 120)
        ox = (scr.cols - cols) // 2
        top = max(0, (scr.rows - 39) // 2)
        full = scr.cols >= 104 and scr.rows >= 32
        if full:
            scr.put(ox, top, "john@MacBook-Pro", PROMPT)
            scr.put(ox + 16, top, ":~", 33)
            scr.put(ox + 18, top, "$ mkombat", TEXT)
        logo(scr, top, compact=not full)
        line = top + (8 if full else 3)
        if self.state == "title":
            scr.center(line, "PRESS ANY KEY TO FIGHT!", ALERT)
        else:
            assert self.match
            title = f"ROUND {self.match.round}"
            if self.state == "intro" and self.state_t >= 1.1:
                title = "FIGHT!"
            scr.center(line, title, ALERT, bold=True)
            scr.put(ox + 4, line, f"SCORE {self.score:06d}", DIM)
            scr.put(ox + cols - 15, line, "HELP  [ESC]", DIM)
        hud = line + (2 if full else 1)
        self.draw_hud(scr, ox, hud, cols)
        # Allow space for commands even in an 80x24 terminal.
        return ox, hud + 2, cols, min(16, scr.rows - hud - 6)

    @staticmethod
    def start_column(cols: int, side: int) -> int:
        return cols * 3 // 4 - 3 if side else cols // 4 - 1

    def draw_title(self, scr: Screen) -> None:
        ox, y, cols, rows = self.draw_header(scr)
        scene = self.courtyard(cols, rows)
        scene.draw(scr, ox, y)
        for i, fighter in enumerate((SUB_ZERO, SCORPION)):
            draw_ninja(scr, fighter, ox + self.start_column(cols, i), y + rows - 2, 1 if i == 0 else -1)
        # Attract screen transcript. Actual matches start with an empty history.
        demo = [
            [("Round 1... FIGHT!", GOLD)],
            [("mkombat", PROMPT), ("> z", TEXT)],
            [("Sub-Zero: Slide!", SUB_ZERO.color)],
            [("mkombat", PROMPT), ("> p", TEXT)],
            [("Scorpion: Spear!", SCORPION.color)],
            [("Sub-Zero", SUB_ZERO.color), (" takes 14% damage!", TEXT)],
            [("mkombat", PROMPT), ("> z z p", TEXT)],
            [("Sub-Zero: Slide! Slide!", SUB_ZERO.color)],
            [("Scorpion", SCORPION.color), (" blocked the attack.", TEXT)],
        ]
        self.draw_log(scr, ox, y + rows + 1, demo)

    def draw_log(self, scr: Screen, ox: int, y: int, log: List[List[Tuple[str, int]]]) -> None:
        visible = log[-(scr.rows - y - 1):]
        for i, parts in enumerate(visible):
            x = ox
            for text, color in parts:
                scr.put(x, y + i, text, color, underline=text == "mkombat")
                x += len(text)
        if self.watch:
            scr.put(ox, y + len(visible), "watching two CPUs. ctrl-c to leave", DIM)
        else:
            self.draw_prompt(scr, ox, y + len(visible))

    def draw_select(self, scr: Screen) -> None:
        top = max(0, (scr.rows - 24) // 2)
        scr.center(top, "WHO'S FIGHTING?", GOLD, bold=True)
        wide = min(26, scr.cols // len(ROSTER))
        ox = (scr.cols - wide * len(ROSTER)) // 2
        typed = self.prompt.text.strip()
        hover = find_fighter(typed) if typed else None
        for i, f in enumerate(ROSTER):
            x = ox + i * wide
            on = f is hover
            self.portrait(scr, f, x, top + 1, wide, on)
            head = f"{i + 1} {f.name.upper()}"
            scr.put(x + 2, top + 15, head, 16 if on else f.color, f.color if on else 0, True)
            title = f.title if len(f.title) < wide else f.title.split()[-1]
            scr.put(x + 2, top + 16, title, TEXT)
            for k, mv in enumerate(f.specials):
                scr.put(x + 2, top + 17 + k, mv.name, DIM)
        scr.center(top + 20, hover.bio if hover else
                   f"level {self.level + 1}: {LEVELS[self.level].name}   (type 'level 1' to 'level 4')", DIM)
        self.draw_prompt(scr, ox + 2, top + 22, "fighter")
        if self.note:
            scr.put(ox + 2, top + 23, self.note, ALERT)

    def portrait(self, scr: Screen, f: Fighter, x: int, y: int, width: int, win: bool) -> None:
        action = "win" if win else "idle"
        if f in (SUB_ZERO, SCORPION):
            draw_ninja(scr, f, x + width // 2, y + 12, 1, action, compact=width < 16)
        else:
            cv = Canvas(width, 13)
            draw_fighter(cv, f, cv.w / 2 - 1, cv.h - 1, 1, POSES[action], .94, t=self.t,
                         breathe=math.sin(self.t * 3) * .6)
            cv.blit(scr, x, y)

    def draw_prompt(self, scr: Screen, x: int, y: int, name: str = "mkombat") -> None:
        scr.put(x, y, name, PROMPT, underline=True)
        scr.put(x + len(name), y, "> ", TEXT)
        x += len(name) + 2
        scr.put(x, y, self.prompt.text, 255)
        if self.state == "title" or self.t % 1 < .6:
            scr.put(x + len(self.prompt.text), y, "█", 252)

    @staticmethod
    def fighter_scale(scene: Courtyard) -> float:
        return max(.8, min(1.25, (scene.ground - 5) / 50))

    def draw_fight(self, scr: Screen) -> None:
        ox, y, cols, rows = self.draw_header(scr)
        scene = self.courtyard(cols, rows)
        shake = random.choice((-1, 0, 1)) if self.fx.shake > 0 and not self.paused else 0
        scene.draw(scr, ox + shake, y)
        self.draw_arena(scr, ox + shake, y, scene)
        self.draw_labels(scr, ox, y, cols)
        self.draw_hint(scr, ox, y + rows, cols)
        self.draw_log(scr, ox, y + rows + 1, self.log)
        if self.paused:
            self.draw_help(scr)

    def draw_arena(self, scr: Screen, ox: int, y: int, scene: Courtyard) -> None:
        m = self.match
        assert m
        s = self.fighter_scale(scene)
        order = (1, 0) if m.f[0].phase in ("recover", "windup") else (0, 1)
        cv = Canvas(scene.cols, scene.rows)
        for i in order:
            b, v = m.f[i], self.views[i]
            face = 1 if i == 0 else -1
            jitter = math.sin(self.t * 60) * .8 if b.phase == "windup" and b.order and b.order.tell else 0
            x = self.dot_x(v.x) + jitter
            if self.state == "intro":
                # Walk in from the title positions before the clock starts.
                start = self.start_column(scene.cols, i) * 2
                travel = min(1.0, self.state_t / 1.1)
                x = start + (x - start) * travel
            if b.spec in (SUB_ZERO, SCORPION):
                floor = y + scene.rows - 2 - round(v.lift * s / 4)
                action = v.action
                if self.state == "intro" and self.state_t < 1.1 and int(self.state_t * 6) % 2:
                    action = "walk"
                draw_ninja(scr, b.spec, ox + round(x / 2), floor, face, action, v.flash > 0, top=y)
            else:
                draw_fighter(cv, b.spec, x, scene.ground, face, v.pose, s, v.lift * s,
                             v.flash > 0, self.t, math.sin(self.t * 3.2 + i * 2) * .7)
            if b.armor > 0 or b.charged:
                for k in range(16):
                    a = k * math.tau / 16 + self.t * 2
                    cv.dot(self.dot_x(v.x) + math.cos(a) * 17 * s, scene.ground - 24 * s + math.sin(a) * 25 * s,
                           b.spec.accent)
        for shot in m.shots:
            h = {"high": 36, "mid": 26, "low": 8}[shot.order.move.height] * s
            draw_shot(cv, shot.order.move.name, self.dot_x(shot.x), scene.ground - h, shot.dir,
                      m.f[shot.owner].spec.color, self.t)
        self.fx.draw(cv, scene.ground)
        cv.blit(scr, ox, y)

    def draw_hud(self, scr: Screen, ox: int, y: int, cols: int) -> None:
        match = self.match if self.state != "title" else None
        mid = ox + cols // 2
        width = cols // 2 - 8
        for i, spec in enumerate((SUB_ZERO, SCORPION)):
            x = mid + 5 if i else mid - 4 - width
            hp = trail = 1.0
            tag = "PUSH START" if i else "00 WINS"
            if match:
                b = match.f[i]
                spec, hp, trail = b.spec, b.hp_frac, self.views[i].hp
                tag = f"{b.wins:02} WINS"
                power = f"{int(b.energy):3}% ENERGY"
                scr.put(x if i else x + width - len(power), y, power, spec.color)
            scr.put(x + (width - len(tag) if i else 0), y, tag, GOLD, bold=True)
            name = f" {spec.name.upper()} "
            bar = name.rjust(width) if i else name.ljust(width)
            full, ghost = math.ceil(hp * width), math.ceil(trail * width)
            for k, ch in enumerate(bar):
                n = width - 1 - k if i else k
                bg = hp_color(hp) if n < full else 131 if n < ghost else 236
                scr.put(x + k, y + 1, ch, 16 if n < ghost else TEXT, bg, True)
        clock = math.ceil(match.clock) if match else 99
        scr.center(y + 1, f"{clock:02}", ALERT, bold=True)

    def draw_labels(self, scr: Screen, ox: int, y: int, cols: int) -> None:
        m = self.match
        assert m
        pad = (cols - 80) / 2
        for wx, wy, text, color, _ in self.fx.words:
            scr.put(int(ox + pad + wx - len(text) / 2), int(y + max(0, wy)), text, color, bold=True)
        mid = ox + cols // 2
        for i, b in enumerate(m.f):                       # telegraph
            if self.state == "fight" and b.phase == "windup" and b.order and b.order.tell:
                mv = b.order.move
                tip = "GRAB" if mv.name == "grab" else "BREAKER" if mv.breaks else mv.height.upper()
                left = max(0, min(5, math.ceil(b.t / .25)))
                text = f" {tip} {'!' * left:<5}"
                scr.put(int(ox + pad + b.x - len(text) / 2), y, text, 16, {"HIGH": 215, "MID": 222, "LOW": 117}
                        .get(tip, 203), True)

        def banner(text: str, color: int, dy: int = 0) -> None:
            scr.put(mid - len(text) // 2 - 1, y + 2 + dy, f" {text} ", color, bold=True)

        if self.state == "over":
            if m.winner is None:
                banner("DEAD EVEN", GOLD)
            else:
                banner("FINISHED!" if self.phrase_ok else f"{m.f[m.winner].spec.name.upper()} WINS", GOLD)
        elif self.state == "lastword":
            goal, typed = self.me.last_word, self.prompt.text.lower()
            banner(f"LAST WORD  {max(0, LAST_WORD_TIME - self.state_t):.1f}", ALERT)
            x = mid - len(goal) // 2
            scr.put(x - 1, y + 4, " " * (len(goal) + 2))
            for k, ch in enumerate(goal):
                ok = typed[k:k + 1] == ch
                scr.put(x + k, y + 4, ch, 150 if ok else ALERT if k < len(typed) else 255, bold=True)

    def draw_hint(self, scr: Screen, x: int, y: int, cols: int) -> None:
        if self.state == "lastword":
            text = self.note or "Type the line above and press enter to finish in style."
            scr.put(x, y, text, ALERT if self.note else GOLD)
            return
        energy = self.match.f[0].energy if self.match else 0
        for mv in BASICS:
            scr.put(x, y, mv.key, PROMPT)
            word = mv.name if cols >= 110 else mv.name[:5]
            scr.put(x + 1, y, "·" + word, DIM)
            x += len(word) + 3
            if cols < 110 and mv.name == "block":
                break
        for mv in self.me.specials:
            scr.put(x, y, mv.key, PROMPT if mv.cost <= energy else 238)
            scr.put(x + 1, y, "·" + mv.name, self.me.color if mv.cost <= energy else 238)
            x += len(mv.name) + 3

    def draw_help(self, scr: Screen) -> None:
        w, h = 74, 22
        x, y = (scr.cols - w) // 2, max(0, (scr.rows - h) // 2 - 1)
        for r in range(h):
            scr.put(x, y + r, " " * w, bg=235)
        def put(dx: int, dy: int, text: str, color: int = TEXT, bold: bool = False) -> None:
            scr.put(x + dx, y + dy, text, color, 235, bold)
        put(2, 1, "PAUSED", GOLD, True)
        put(10, 1, "type moves and press enter; several at once make a combo: p k u", TEXT)
        for i, mv in enumerate(BASICS):
            put(2, 3 + i, mv.key, PROMPT, True)
            put(4, 3 + i, f"{mv.name:<10}{mv.blurb}", TEXT)
        for i, mv in enumerate(self.me.specials):
            put(36, 3 + i * 2, mv.key, PROMPT, True)
            put(38, 3 + i * 2, f"{mv.name:<10}{mv.cost} energy, {mv.height if mv.dmg and mv.kind != 'heal' else 'self'}",
                self.me.color)
            put(38, 4 + i * 2, mv.blurb, DIM)
        put(36, 10, "HIGH", 215, True)
        put(41, 10, "duck or block")
        put(36, 11, "LOW", 117, True)
        put(41, 11, "jump or block")
        put(36, 12, "BREAKER / GRAB", 203, True)
        put(51, 12, "do not block")
        for i, line in enumerate((
                "Whole words hit 25% harder: 'uppercut' beats 'u' if you have time.",
                "Block at the last moment for a perfect block that stuns them.",
                "Repeating a move weakens it. Four hits in a row knocks them down.",
                "Win the final round by KO and you get the last word: type it to win big.")):
            put(2, 14 + i, line, TEXT)
        put(2, 19, "enter or esc", PROMPT)
        put(15, 19, "back to the fight", DIM)
        put(36, 19, "quit", PROMPT)
        put(41, 19, "leave the game", DIM)
        put(2, 20, "ascii", PROMPT)
        put(15, 20, "toggle text art", DIM)
        put(36, 20, "select", PROMPT)
        put(43, 20, "choose another fighter", DIM)

    def draw_result(self, scr: Screen) -> None:
        y = max(1, scr.rows // 2 - 10)
        logo(scr, y, compact=True)
        assert self.match
        win = self.match.f[1 if self.lost else 0].spec
        self.portrait(scr, win, scr.cols // 2 - 20, y + 4, 40, True)
        if self.lost:
            scr.center(y + 18, f"{win.name} holds the courtyard. You reached bout {self.rung + 1} of {len(self.ladder)}.", TEXT)
        else:
            scr.center(y + 18, f"{win.name} wins the tournament!", GOLD, bold=True)
        scr.center(y + 19, f"score {self.score:,}", GOLD)
        scr.center(y + 20, "enter: rematch    other: pick a fighter    quit: leave" if self.lost
                   else "enter: pick a fighter    quit: leave", DIM)
        self.draw_prompt(scr, scr.cols // 2 - 8, y + 21)


# -------------------------------------------------------------- terminal
def run(game: Game) -> None:
    fd = sys.stdin.fileno()
    saved = termios.tcgetattr(fd)

    def stop(*_: Any) -> None:
        raise KeyboardInterrupt

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGHUP, stop)
    out = sys.stdout
    try:
        tty.setcbreak(fd)
        out.write("\x1b[?1049h\x1b[?25l\x1b[2J")
        scr: Optional[Screen] = None
        last = time.monotonic()
        while not game.quit:
            size = os.get_terminal_size(out.fileno())
            if not scr or (scr.cols, scr.rows) != tuple(size):
                scr = Screen(size.columns, size.lines)
                out.write("\x1b[0m\x1b[2J")
            game.draw(scr)
            out.write(scr.flush())
            out.flush()
            wait = max(0.0, last + 1 / FPS - time.monotonic())
            if select.select([fd], [], [], wait)[0]:
                data = os.read(fd, 1024)
                if not data:
                    break
                while unfinished(data) and select.select([fd], [], [], .05)[0]:
                    more = os.read(fd, 1024)
                    if not more:
                        break
                    data += more
                for k in decode(data.decode("utf-8", "ignore")):
                    game.key(k)
            now = time.monotonic()
            game.update(min(.1, now - last))
            last = now
    except KeyboardInterrupt:
        pass
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, saved)
        try:
            out.write("\x1b[0m\x1b[?25h\x1b[?1049l")
            out.flush()
        except OSError:
            pass


def main() -> None:
    ap = argparse.ArgumentParser(prog="mkombat", description="A fighting game you play by typing.")
    ap.add_argument("fighter", nargs="?", help="start straight away as: " + ", ".join(f.name for f in ROSTER))
    ap.add_argument("--level", type=int, choices=range(1, 5), default=1, help="starting difficulty (default 1)")
    ap.add_argument("--watch", action="store_true", help="watch two CPUs fight")
    ap.add_argument("--ascii", action="store_true", help="classic text-art look")
    args = ap.parse_args()
    Canvas.ascii = args.ascii
    pick = find_fighter(args.fighter) if args.fighter else None
    if args.fighter and not pick:
        ap.error(f"no fighter called {args.fighter!r}")
    if not (sys.stdin.isatty() and sys.stdout.isatty()):
        sys.exit("mkombat needs an interactive terminal")
    run(Game(args.level - 1, pick, args.watch))
