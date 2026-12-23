import random
import unittest

from knuckleshell.ai import CPU, LEVELS
from knuckleshell.app import Game, decode, unfinished
from knuckleshell.draw import Canvas, Screen
from knuckleshell.engine import BODY, EDGE, QUEUE_LIMIT, WORLD, Match
from knuckleshell.roster import ROSTER, SCORPION, SUB_ZERO, find_fighter

DT = 1 / 30


def close(a=0, b=1):
    m = Match(ROSTER[a], ROSTER[b])
    m.f[0].x, m.f[1].x = 35, 45
    return m


def play(m, seconds):
    out = []
    for _ in range(int(seconds / DT)):
        m.update(DT)
        out += m.drain()
    return out


def order(m, side, text):
    orders, bad = m.parse(side, text)
    assert not bad, bad
    m.command(side, orders)


def kinds(events):
    return [k for k, _ in events]


class Rules(unittest.TestCase):
    def test_slide_and_spear(self):
        m = Match(SUB_ZERO, SCORPION)
        orders, bad = m.parse(0, "z 1 slide")
        self.assertEqual(bad, [])
        self.assertEqual([o.move.name for o in orders], ["slide"] * 3)
        self.assertEqual([o.full for o in orders], [False, False, True])
        order(m, 0, "z")
        self.assertIn("hit", kinds(play(m, .6)))
        self.assertLess(m.gap, 34)
        m = Match(SUB_ZERO, SCORPION)
        order(m, 1, "1")
        play(m, .5)
        self.assertEqual(m.shots[0].order.move.name, "spear")
        play(m, .6)
        self.assertEqual(m.f[0].hp, 86)

    def test_parse(self):
        m = close()
        orders, bad = m.parse(0, "p, UPPERCUT nope 1")
        self.assertEqual([o.move.name for o in orders], ["punch", "uppercut", "anchor"])
        self.assertEqual([o.full for o in orders], [False, True, False])
        self.assertEqual(bad, ["nope"])

    def test_full_word_hits_harder(self):
        dmg = []
        for word in ("u", "uppercut"):
            m = close()
            order(m, 0, word)
            dmg.append(next(d["dmg"] for k, d in play(m, 1) if k == "hit"))
        self.assertAlmostEqual(dmg[1] / dmg[0], 1.25)

    def test_range(self):
        m = Match(ROSTER[0], ROSTER[1])
        order(m, 0, "p")
        self.assertEqual([d["why"] for k, d in play(m, 1) if k == "whiff"], ["range"])

    def test_duck_and_jump(self):
        for attack, dodge, safe in (("p", "d", True), ("s", "j", True), ("k", "d", False), ("s", "d", False),
                                    ("k", "j", False), ("g", "d", True), ("g", "j", True)):
            m = close()
            order(m, 1, dodge)
            order(m, 0, attack)
            self.assertEqual("hit" not in kinds(play(m, .7)), safe, (attack, dodge))

    def test_block_perfect_and_breaker(self):
        m = close()
        order(m, 1, "b")
        play(m, .5)
        order(m, 0, "k")
        hit = [d for k, d in play(m, .8) if k == "blocked"]
        self.assertTrue(hit and hit[0]["dmg"] < 3)
        m = close()
        order(m, 0, "u")
        play(m, .4)
        order(m, 1, "b")
        self.assertIn("perfect", kinds(play(m, .4)))
        self.assertEqual(m.f[0].phase, "stun")
        m = close()
        order(m, 1, "b")
        order(m, 0, "g")
        self.assertTrue([d for k, d in play(m, .8) if k == "hit"][0]["broke"])

    def test_combo_ends_in_knockdown(self):
        m = close(3, 0)
        m.f[0].energy = 100
        top = 0
        for _ in range(40):
            if not m.f[0].queue:
                order(m, 0, "a p")
            top = max([top] + [d["combo"] for k, d in play(m, .1) if k == "hit"])
        self.assertLessEqual(top, 4)

    def test_queue_limit_and_energy(self):
        m = close()
        self.assertEqual(m.command(0, m.parse(0, "p " * 8)[0]), 8 - QUEUE_LIMIT)
        m = close()
        m.f[0].energy = 0
        order(m, 0, "1")
        self.assertIn("no_energy", kinds(play(m, .2)))

    def test_time_out(self):
        m = close()
        m.f[1].hp -= 10
        m.clock = .05
        play(m, .2)
        self.assertEqual((m.over, m.winner), (True, 0))

    def test_invariants_in_cpu_fights(self):
        for seed in range(30):
            rng = random.Random(seed)
            m = Match(rng.choice(ROSTER), rng.choice(ROSTER))
            cpus = [CPU(i, LEVELS[seed % 4], rng) for i in (0, 1)]
            for _ in range(int(101 / DT)):
                for c in cpus:
                    c.update(m, DT)
                m.update(DT)
                a, b = m.f
                self.assertGreaterEqual(b.x - a.x, BODY - 1e-6)
                self.assertTrue(EDGE - 1e-6 <= a.x and b.x <= WORLD - EDGE + 1e-6, (a.x, b.x))
                for f in m.f:
                    self.assertTrue(0 <= f.hp <= f.spec.hp and 0 <= f.energy <= 100)
            self.assertTrue(m.over)


class App(unittest.TestCase):
    def test_title_and_live_hud(self):
        g = Game(seed=1)
        scr = Screen(120, 39)
        g.draw(scr)
        rows = scr.text().splitlines()
        self.assertIn("PRESS ANY KEY TO FIGHT!", rows[8])
        self.assertIn("PUSH START", rows[10])
        self.assertEqual(rows[11].split(), ["SUB-ZERO", "99", "SCORPION"])
        self.assertEqual(rows[-1], "mkombat> █")
        self.assertEqual(sum(cell[2] == 71 for cell in scr.cells[11]), 104)
        g.key("enter")
        self.assertEqual([f.spec for f in g.match.f], [SUB_ZERO, SCORPION])
        g.match.f[1].hp /= 2
        g.match.clock = 57
        g.draw(scr)
        self.assertIn("57", scr.text().splitlines()[11])
        self.assertNotIn("blocked the attack", scr.text())
        self.assertEqual(sum(cell[2] == 71 for cell in scr.cells[11]), 52)

    def test_compact_title_and_selection(self):
        g = Game()
        scr = Screen(80, 24)
        g.draw(scr)
        self.assertIn("PRESS ANY KEY TO FIGHT!", scr.text())
        self.assertIn("mkombat> █", scr.text())
        g.key(decode("\t")[0])
        g.draw(scr)
        for fighter in ROSTER:
            self.assertIn(fighter.name.upper(), scr.text())
        g.submit("scorpion")
        self.assertEqual([f.spec for f in g.match.f], [SCORPION, SUB_ZERO])
        self.assertIs(find_fighter("subzero"), SUB_ZERO)

    def test_decode(self):
        self.assertEqual(decode("a\x1b[A\x7f\r\x1b"), ["a", "up", "backspace", "enter", "esc"])

    def test_split_escape(self):
        for data, want in ((b"\x1b", True), (b"p\x1b[", True), (b"\x1b[1;5", True), (b"\x1b[A", False),
                           (b"\x1b[Ap", False), (b"p k", False)):
            self.assertEqual(unfinished(data), want, data)

    def test_every_word_is_unique(self):
        for f in ROSTER:
            words = [w for m in f.moves for w in (m.key, m.name)]
            self.assertEqual(len(words), len(set(words)))
        self.assertIs(find_fighter("mo"), ROSTER[2])

    def test_watch_mode_draws_at_many_sizes(self):
        g = Game(level=2, watch=True, seed=5)
        sizes = [(80, 24), (100, 30), (132, 42), (200, 60), (60, 20)]
        for i in range(30 * 200):
            g.update(DT)
            if i % 11 == 0:
                scr = Screen(*sizes[i // 11 % len(sizes)])
                g.draw(scr)
                scr.flush()

    def test_ascii_mode(self):
        g = Game(pick=ROSTER[2], seed=2)
        scr = Screen(100, 30)
        try:
            g.submit("ascii")
            g.update(DT)
            g.draw(scr)
            self.assertFalse([c for c in scr.text() if 0x2800 <= ord(c) < 0x2900])
        finally:
            Canvas.ascii = False

    def test_last_word_then_whole_ladder(self):
        g = Game(pick=ROSTER[1], seed=1)
        scr = Screen(80, 24)
        for i in range(30 * 200):
            g.update(DT)
            if i % 5 == 0:
                g.draw(scr)
            if g.state == "fight":
                foe = g.match.f[1]
                foe.hp = min(foe.hp, 1)
                if not g.match.f[0].queue:
                    g.submit("flock a k")
            elif g.state == "lastword":
                g.submit("wrong")
                self.assertEqual(g.state, "lastword")
                g.submit(g.me.last_word)
            elif g.state == "result":
                break
        self.assertEqual(g.state, "result")
        self.assertFalse(g.lost)
        self.assertGreater(g.score, 3000)


if __name__ == "__main__":
    unittest.main()
