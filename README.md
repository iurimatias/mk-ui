# MKombat

A command-line fighting game in a moonlit courtyard. The opening screen shows
Sub-Zero and Scorpion with a sample command history. Press Enter to start
that matchup, Tab to pick any of the six fighters, or Esc to quit.

![MKombat title screen rendered at 120 by 39 cells](mkombat-title.png)

```bash
./mkombat
```

Needs Python 3.9+ on macOS or Linux and a 256-colour terminal of at least 80x24.
For the full title and sample transcript, use 120 columns by 39 rows with a
monospace font such as Menlo. Smaller windows use a compact layout.
No packages to install.

| Option | What it does |
| --- | --- |
| `./mkombat subzero` | start as Sub-Zero against Scorpion |
| `./mkombat scorpion` | play the reverse matchup |
| `./mkombat quill` | skip the menus and fight as Quill |
| `./mkombat --level 3` | start harder (1 to 4) |
| `./mkombat --watch` | watch two CPUs fight |
| `./mkombat --ascii` | classic text-art look (or type `ascii` while playing) |

## How to fight

Type moves and press enter. Put several on one line for a combo: `a p k u`.

| Key | Move | | Key | Move |
| --- | --- | --- | --- | --- |
| `p` | punch, high | | `b` | block |
| `k` | kick, mid | | `d` | duck, avoids highs |
| `s` | sweep, low | | `j` | jump, avoids lows |
| `u` | uppercut, high, heavy | | `a` | advance |
| `g` | grab, beats block | | `r` | retreat |

`1` `2` `3` are your fighter's specials and cost energy. Sub-Zero can also
type `z` for Slide. Try `z z p` to slide twice and follow up with a punch.
Scorpion's `1` throws a spear. Use `select` during a fight to change fighters
and restart the ladder.

![Scorpion hits Sub-Zero with Flame for 12% damage in the moonlit courtyard](mkombat-flame.png)

To try this sequence, run `./mkombat scorpion`. Enter `spear`, then `r` to
retreat. When your energy reaches 25%, enter `flame` to strike from below.

- **Whole words hit 25% harder.** `uppercut` beats `u` if you have time to type it.
- **Watch the warning over the CPU's head.** HIGH: duck. LOW: jump. GRAB or BREAKER: don't block.
- **Block at the last moment** for a perfect block that stuns the attacker.
- **Mix it up.** Repeated moves get weaker, and four hits in a row knocks them down.
- **Get the last word.** Win the deciding round by KO, then type the line shown.

`help` or esc pauses. Up arrow recalls a line (without the whole-word bonus). `quit` leaves.

## Code

- `roster.py`: fighters, moves and every tuning number
- `engine.py`: the rules, with no drawing or input
- `ai.py`: the CPU and its four levels
- `draw.py`, `scene.py`: terminal rendering, arena and effects
- `ninja.py` draws the two masked fighters
- `app.py`: screens, prompt and main loop

```bash
python3 -m unittest discover -s tests
```
