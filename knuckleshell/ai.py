"""CPU opponent. It telegraphs, so a human typing has time to answer."""
import random
from dataclasses import dataclass
from typing import Optional

from .engine import Match, Order


@dataclass(frozen=True)
class Level:
    name: str
    tell: float        # seconds of warning before an attack
    think: float       # average pause between decisions
    guard: float       # chance to defend against an attack it sees
    chain: float       # chance to follow up a hit


LEVELS = [
    Level("rookie", 1.35, 2.1, .12, .10),
    Level("steady", 1.15, 1.75, .20, .20),
    Level("sharp", .98, 1.5, .28, .32),
    Level("ruthless", .68, 1.0, .45, .55),
]


class CPU:
    def __init__(self, side: int, level: Level, rng: Optional[random.Random] = None):
        self.side, self.level = side, level
        self.rng = rng or random.Random()
        self.wait = 1.2
        self.judged: Optional[Order] = None   # the enemy order we already reacted to

    def update(self, match: Match, dt: float) -> None:
        me, foe = match.f[self.side], match.f[1 - self.side]
        rng, lv = self.rng, self.level
        self.wait -= dt
        moves = {m.name: m for m in me.spec.moves}

        # Defend: one roll per incoming attack.
        threat = foe.order if foe.phase == "windup" else None
        if threat and threat is not self.judged and me.phase in ("idle", "windup"):
            self.judged = threat
            m = threat.move
            near = match.gap <= m.reach + m.lunge
            if m.kind in ("strike", "shot", "ground") and near and me.phase == "idle" \
                    and rng.random() < lv.guard:
                pick = "block"
                if m.breaks:
                    pick = "jump"
                elif m.height == "high" and rng.random() < .5:
                    pick = "duck"
                elif m.height == "low" and rng.random() < .5:
                    pick = "jump"
                match.command(self.side, [Order(moves[pick])])
                self.wait = max(self.wait, .5)
                return

        if me.phase != "idle" or me.queue:
            # Follow up while the foe is still reeling.
            if me.phase == "recover" and not me.queue and foe.phase == "stun" and me.combo \
                    and me.order and me.order.move.kind == "strike" and me.age < dt * 1.5 \
                    and rng.random() < lv.chain:
                match.command(self.side, [Order(moves[rng.choice(("punch", "kick"))])])
            return
        if self.wait > 0:
            return
        self.wait = lv.think * rng.uniform(.6, 1.4)

        ready = [m for m in me.spec.specials if m.cost <= me.energy]
        options = []
        for m in ready:
            if m.kind == "heal":
                w = 3 if me.hp_frac < .6 else 0
            elif m.kind in ("armor", "charge"):
                w = 0 if me.armor or me.charged else 1.2
            elif m.kind == "strike":
                w = 2.5 if match.gap <= m.reach + m.lunge else 0
            else:
                w = 2.5 if match.gap > 16 else .6
            options.append((m, w))
        if match.gap > 13:
            options.append((moves["advance"], 5))
        else:
            for name, w in (("punch", 3), ("kick", 3), ("sweep", 2.2), ("uppercut", 1.6),
                            ("grab", 3 if foe.phase == "block" else 1), ("retreat", .7)):
                if moves[name].kind == "step" or match.gap <= moves[name].reach:
                    options.append((moves[name], w))
        options = [(m, w) for m, w in options if w > 0] or [(moves["advance"], 1)]
        move = rng.choices([m for m, _ in options], [w for _, w in options])[0]
        tell = lv.tell if move.kind in ("strike", "shot", "ground") else 0
        match.command(self.side, [Order(move, tell=tell)])
