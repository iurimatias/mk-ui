"""Combat rules. No drawing, no input, no wall clock: call update(dt)."""
from collections import deque
from dataclasses import dataclass
from typing import Any, Deque, Dict, List, Optional, Tuple

from .roster import Fighter, Move

WORLD = 80.0            # arena width in columns
EDGE = 7.0              # how close to the wall a fighter can stand
BODY = 9.0              # fighters cannot overlap closer than this
ROUND_TIME = 99.0
MAX_ENERGY = 100.0
QUEUE_LIMIT = 5
FULL_WORD_BONUS = 1.25  # typing "uppercut" rather than "u"
PERFECT_WINDOW = 0.40   # block this late and the attacker reels
COMBO_LIMIT = 4         # then the victim is knocked down, and safe
SHOT_SPEED = 62.0
ACTIVE_STANCES = ("block", "duck", "jump")


@dataclass
class Order:
    move: Move
    full: bool = False
    tell: float = 0.0    # extra wind-up, used by the CPU so attacks can be read


@dataclass
class Shot:
    owner: int
    order: Order
    x: float
    dir: int
    boost: float


class Brawler:
    def __init__(self, spec: Fighter, side: int):
        self.spec = spec
        self.side = side
        self.wins = 0
        self.reset()

    def reset(self) -> None:
        self.hp = float(self.spec.hp)
        self.energy = 40.0
        self.x = 23.0 if self.side == 0 else 57.0
        self.phase = "idle"   # idle windup recover stun down block duck jump
        self.t = 0.0          # time left in phase
        self.age = 0.0        # time spent in phase
        self.order: Optional[Order] = None
        self.queue: Deque[Order] = deque()
        self.combo = 0        # hits landed in a row
        self.armor = 0.0
        self.charged = False
        self.recent: Deque[str] = deque(maxlen=3)
        self.landed = 0
        self.total = 0.0

    @property
    def hp_frac(self) -> float:
        return max(0.0, self.hp / self.spec.hp)

    def enter(self, phase: str, t: float) -> None:
        self.phase, self.t, self.age = phase, t, 0.0


class Match:
    def __init__(self, left: Fighter, right: Fighter):
        self.f = [Brawler(left, 0), Brawler(right, 1)]
        self.shots: List[Shot] = []
        self.clock = ROUND_TIME
        self.round = 1
        self.over = False
        self.winner: Optional[int] = None
        self.events: List[Tuple[str, Dict[str, Any]]] = []

    # -- helpers ---------------------------------------------------------
    def emit(self, kind: str, **data: Any) -> None:
        self.events.append((kind, data))

    def drain(self) -> List[Tuple[str, Dict[str, Any]]]:
        out, self.events = self.events, []
        return out

    @property
    def gap(self) -> float:
        return abs(self.f[0].x - self.f[1].x)

    def new_round(self) -> None:
        self.round += 1
        self.clock, self.over, self.winner = ROUND_TIME, False, None
        self.shots = []
        for b in self.f:
            b.reset()

    # -- commands --------------------------------------------------------
    def parse(self, side: int, line: str) -> Tuple[List[Order], List[str]]:
        table = self.f[side].spec.lookup()
        orders, bad = [], []
        for tok in line.lower().replace(",", " ").split():
            hit = table.get(tok)
            if hit:
                orders.append(Order(hit[0], hit[1] and hit[0].dmg > 0))
            else:
                bad.append(tok)
        return orders, bad

    def command(self, side: int, orders: List[Order]) -> int:
        """Queue orders; returns how many were dropped because the queue is full."""
        b, dropped = self.f[side], 0
        for o in orders:
            if len(b.queue) < QUEUE_LIMIT:
                b.queue.append(o)
            else:
                dropped += 1
        return dropped

    # -- simulation ------------------------------------------------------
    def update(self, dt: float) -> None:
        if self.over:
            return
        self.clock = max(0.0, self.clock - dt)
        # Alternate who goes first so neither side wins every tie.
        order = (0, 1) if int(self.clock * 60) % 2 else (1, 0)
        for i in order:
            self._tick(i, dt)
            if self.over:
                return
        self._shots(dt)
        if not self.over and self.clock <= 0:
            a, b = self.f[0].hp_frac, self.f[1].hp_frac
            self._finish(None if abs(a - b) < 1e-9 else (0 if a > b else 1), "time")

    def _finish(self, winner: Optional[int], how: str) -> None:
        self.over, self.winner = True, winner
        self.shots = []
        if winner is None:
            for b in self.f:
                b.wins += 1
        else:
            self.f[winner].wins += 1
            if how == "ko":
                self.f[1 - winner].enter("down", 99)
        self.emit("round_over", winner=winner, how=how)

    def _tick(self, i: int, dt: float) -> None:
        b = self.f[i]
        b.energy = min(MAX_ENERGY, b.energy + 4.5 * dt)
        b.armor = max(0.0, b.armor - dt)
        b.t -= dt
        b.age += dt

        if b.phase == "windup" and b.order and b.order.move.lunge and b.t < .22:
            self._shift(i, b.order.move.lunge * dt / .22)
        if b.phase in ("block", "duck") and b.queue and b.age > .30:
            b.t = 0
        if b.t > 0 or b.phase == "idle" and not b.queue:
            return
        if b.phase == "windup" and b.order:
            order = b.order
            b.enter("recover", order.move.recover * b.spec.speed)
            self._resolve(i, order)
            return
        if b.phase != "idle":
            if b.phase == "stun":
                self.f[1 - i].combo = 0
            b.enter("idle", 0)
            b.order = None
        if b.queue:
            self._begin(i, b.queue.popleft())

    def _begin(self, i: int, order: Order) -> None:
        b, m = self.f[i], order.move
        if m.cost > b.energy:
            self.emit("no_energy", side=i, move=m)
            return
        b.energy -= m.cost
        b.order = order
        if m.kind in ACTIVE_STANCES:
            b.enter(m.kind, m.recover)
        else:
            b.enter("windup", m.startup * b.spec.speed + order.tell)
        self.emit("start", side=i, move=m, full=order.full)

    def _shift(self, i: int, amount: float) -> None:
        """Move toward (+) or away from (-) the opponent."""
        b, o = self.f[i], self.f[1 - i]
        facing = 1 if b.side == 0 else -1
        if amount > 0:
            amount = min(amount, max(0.0, self.gap - BODY))
        b.x = min(WORLD - EDGE, max(EDGE, b.x + facing * amount))
        # sides never swap
        if (o.x - b.x) * facing < BODY:
            b.x = o.x - facing * BODY

    def _resolve(self, i: int, order: Order) -> None:
        b, m = self.f[i], order.move
        if m.kind == "step":
            return
        if m.kind == "heal":
            gained = min(m.dmg * (FULL_WORD_BONUS if order.full else 1), b.spec.hp - b.hp)
            b.hp += gained
            self.emit("heal", side=i, amount=gained)
        elif m.kind == "armor":
            b.armor = 5.0
            self.emit("buff", side=i, move=m)
        elif m.kind == "charge":
            b.charged = True
            self.emit("buff", side=i, move=m)
        elif m.kind == "shot":
            facing = 1 if i == 0 else -1
            self.shots.append(Shot(i, order, b.x + facing * 6, facing, self._boost(i, order)))
        elif m.kind == "strike" and self.gap > m.reach:
            self.emit("whiff", side=i, move=m, why="range")
        else:
            self._strike(i, order, self._boost(i, order))

    def _boost(self, i: int, order: Order) -> float:
        b = self.f[i]
        boost = b.spec.power * (FULL_WORD_BONUS if order.full else 1.0)
        boost *= (1.0, .75, .5, .35)[b.recent.count(order.move.name)]
        b.recent.append(order.move.name)
        if b.charged:
            boost *= 2
            b.charged = False
        return boost

    def _shots(self, dt: float) -> None:
        for s in list(self.shots):
            s.x += s.dir * SHOT_SPEED * dt
            target = self.f[1 - s.owner]
            if (target.x - s.x) * s.dir <= 3:
                self.shots.remove(s)
                self._strike(s.owner, s.order, s.boost)
                if self.over:
                    return

    def _strike(self, i: int, order: Order, boost: float) -> None:
        a, d, m = self.f[i], self.f[1 - i], order.move
        if d.phase == "down":
            self.emit("whiff", side=i, move=m, why="down")
            return
        if d.phase == "duck" and (m.height == "high" or m.name == "grab"):
            self.emit("whiff", side=i, move=m, why="duck")
            return
        if d.phase == "jump" and (m.height == "low" or m.name == "grab"):
            self.emit("whiff", side=i, move=m, why="jump")
            return

        dmg = m.dmg * boost * (.5 if d.armor > 0 else 1)
        if d.phase == "block" and not m.breaks:
            d.energy = min(MAX_ENERGY, d.energy + 8)
            if d.age <= PERFECT_WINDOW:
                if m.kind == "strike":
                    a.queue.clear()
                    a.enter("stun", .80)
                d.t = 0
                self.emit("perfect", side=1 - i, move=m)
                return
            dmg *= .2
            d.hp -= dmg
            self._push(1 - i, m.push * .5)
            self.emit("blocked", side=1 - i, move=m, dmg=dmg)
        else:
            broke = d.phase == "block"
            a.combo = a.combo + 1 if d.phase == "stun" else 1
            d.combo = 0
            d.hp -= dmg
            a.landed += 1
            a.energy = min(MAX_ENERGY, a.energy + 7)
            d.energy = min(MAX_ENERGY, d.energy + 4)
            self._push(1 - i, m.push)
            if d.armor <= 0:
                d.queue.clear()
                d.order = None
                if a.combo >= COMBO_LIMIT:
                    d.enter("down", 1.0)
                else:
                    d.enter("stun", m.stun)
            self.emit("hit", side=i, move=m, dmg=dmg, combo=a.combo, full=order.full,
                      broke=broke)
        a.total += dmg
        if d.hp <= 0:
            d.hp = 0
            self._finish(i, "ko")

    def _push(self, i: int, amount: float) -> None:
        self._shift(i, -amount)
