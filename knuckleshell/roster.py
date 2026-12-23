"""Moves and fighters. All tuning numbers live here."""
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple


@dataclass(frozen=True)
class Move:
    name: str                 # full word the player can type
    key: str                  # short alias
    kind: str                 # strike | shot | ground | block | duck | jump | step | armor | charge | heal
    label: str = ""           # what the log prints
    dmg: float = 0
    startup: float = 0.25     # seconds before it lands
    recover: float = 0.30     # seconds stuck afterwards
    reach: float = 11         # columns
    height: str = "mid"       # high (duck it) | mid | low (jump it)
    cost: int = 0             # energy
    stun: float = 0.40
    push: float = 2
    lunge: float = 0          # columns travelled before hitting
    breaks: bool = False      # goes through a block
    pose: str = "punch"
    blurb: str = ""


def _m(*args, **kw) -> Move:
    return Move(*args, **kw)


BASICS: List[Move] = [
    _m("punch", "p", "strike", "Punch", 5, .18, .20, 12, "high", stun=.38, push=1, pose="punch",
       blurb="fast, high"),
    _m("kick", "k", "strike", "Kick", 8, .32, .32, 14, "mid", stun=.42, push=3, pose="kick",
       blurb="longer, mid"),
    _m("sweep", "s", "strike", "Sweep", 7, .36, .38, 13, "low", stun=.60, push=2, pose="sweep",
       blurb="low, jump it"),
    _m("uppercut", "u", "strike", "Uppercut", 13, .52, .55, 11, "high", stun=.70, push=6, pose="upper",
       blurb="heavy, high"),
    _m("grab", "g", "strike", "Grab", 9, .34, .45, 10, "mid", stun=.55, push=9, breaks=True, pose="grab",
       blurb="beats block"),
    _m("block", "b", "block", "Block", startup=0, recover=1.5, pose="block", blurb="hold guard"),
    _m("duck", "d", "duck", "Duck", startup=0, recover=1.1, pose="duck", blurb="under highs"),
    _m("jump", "j", "jump", "Jump", startup=0, recover=.80, pose="jump", blurb="over lows"),
    _m("advance", "a", "step", "Advance", startup=.22, recover=0, lunge=11, pose="walk", blurb="step in"),
    _m("retreat", "r", "step", "Retreat", startup=.22, recover=0, lunge=-11, pose="walk", blurb="step out"),
]


@dataclass(frozen=True)
class Fighter:
    name: str
    title: str
    color: int                # main 256-colour
    dark: int                 # shaded limbs
    accent: int
    hp: float
    speed: float              # <1 is faster
    power: float
    bulk: float               # limb thickness
    specials: Tuple[Move, ...]
    last_word: str
    bio: str = ""

    @property
    def moves(self) -> List[Move]:
        return BASICS + list(self.specials)

    def lookup(self) -> Dict[str, Tuple[Move, bool]]:
        """token -> (move, typed in full?)"""
        table: Dict[str, Tuple[Move, bool]] = {}
        for m in self.moves:
            table[m.key] = (m, False)
            table[m.name] = (m, True)
        for index, move in enumerate(self.specials, 1):
            table[str(index)] = (move, False)
        return table


ROSTER: List[Fighter] = [
    Fighter("Brine", "salvage diver", 37, 30, 179, 108, 1.10, 1.08, 1.25, (
        _m("anchor", "1", "strike", "Anchor Drop", 17, .75, .60, 17, "mid", 35, .75, 8, 0, True, "upper",
           "breaks guard"),
        _m("geyser", "2", "ground", "Geyser", 11, .60, .45, 99, "low", 30, .70, 3, pose="cast",
           blurb="erupts below them"),
        _m("ballast", "3", "armor", "Ballast", 0, .25, .20, cost=30, pose="buff",
           blurb="half damage for 5s"),
    ), "salt keeps every secret", "Slow boots, brass hat, long memory."),
    Fighter("Quill", "paper courier", 209, 167, 255, 88, .94, .90, .85, (
        _m("flock", "1", "shot", "Paper Flock", 10, .35, .35, 99, "high", 25, .55, 4, pose="cast",
           blurb="folded birds, any range"),
        _m("crease", "2", "strike", "Crease", 11, .30, .40, 12, "low", 25, .60, 3, 30, pose="sweep",
           blurb="folds flat, slides in"),
        _m("papercut", "3", "strike", "Papercut", 15, .28, .55, 13, "mid", 35, .60, 4, 4, pose="punch",
           blurb="three quick slashes"),
    ), "signed sealed and flattened", "Delivers on time. Delivers hard."),
    Fighter("Moss", "runaway garden", 107, 64, 218, 114, 1.08, 1.12, 1.40, (
        _m("root", "1", "ground", "Taproot", 6, .50, .40, 99, "low", 25, 1.25, 0, pose="cast",
           blurb="long hold, any range"),
        _m("boulder", "2", "shot", "Boulder", 14, .65, .50, 99, "mid", 35, .65, 8, pose="grab",
           blurb="slow and heavy"),
        _m("bloom", "3", "heal", "Bloom", 13, .60, .30, cost=40, pose="buff",
           blurb="regrow some health"),
    ), "everything becomes soil", "Was a park. Got bored."),
    Fighter("Tempo", "street drummer", 141, 97, 215, 100, .93, 1.03, 1.0, (
        _m("bass", "1", "shot", "Bass Drop", 9, .40, .40, 99, "mid", 25, .50, 14, pose="cast",
           blurb="shoves them away"),
        _m("offbeat", "2", "strike", "Offbeat", 8, .16, .35, 12, "mid", 25, 1.05, 1, 5, pose="kick",
           blurb="quick stun"),
        _m("crescendo", "3", "charge", "Crescendo", 0, .30, .15, cost=30, pose="buff",
           blurb="next hit x2"),
    ), "count me in and count you out", "Hears every punch a bar early."),
]

SUB_ZERO = Fighter("Sub-Zero", "ice ninja", 45, 38, 159, 100, 1, 1, 1, (
    _m("slide", "z", "strike", "Slide", 11, .32, .40, 13, "low", 18, .55, 3, 28,
       pose="sweep", blurb="low sliding kick"),
    _m("ice", "2", "shot", "Ice Blast", 9, .45, .45, 99, "high", 30, 1.2, 2,
       pose="cast", blurb="freezes on impact"),
    _m("frost", "3", "armor", "Frost Armor", cost=30, pose="buff", blurb="half damage for 5s"),
), "chill out", "Cold hands, colder punchlines.")

SCORPION = Fighter("Scorpion", "fire ninja", 220, 178, 252, 100, 1, 1, 1, (
    _m("spear", "1", "shot", "Spear", 14, .45, .50, 99, "mid", 30, .75, 0,
       pose="cast", blurb="throw a chained blade"),
    _m("flame", "2", "ground", "Flame", 10, .55, .45, 99, "low", 25, .55, 3,
       pose="cast", blurb="fire from below"),
    _m("sting", "3", "strike", "Sting", 13, .35, .5, 14, "mid", 30, .6, 4, 7, True,
       "kick", "breaks guard"),
), "point taken", "A sharp tongue and a sharper spear.")

ROSTER.extend((SUB_ZERO, SCORPION))


def find_fighter(text: str) -> Optional[Fighter]:
    text = text.strip().lower().replace("-", "")
    if text.isdigit() and 1 <= int(text) <= len(ROSTER):
        return ROSTER[int(text) - 1]
    hits = [f for f in ROSTER if text and f.name.lower().replace("-", "").startswith(text)]
    return hits[0] if len(hits) == 1 else None
