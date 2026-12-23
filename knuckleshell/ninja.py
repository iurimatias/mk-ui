"""Layered text sprites, drawn facing right and mirrored for player two."""
from .draw import Screen
from .roster import Fighter

MIRROR = str.maketrans(r"/\()<>[]{}╭╮╰╯╱╲╞╡╘╛", r"\/)(><][}{╮╭╯╰╲╱╡╞╛╘")

# Offsets are relative to the belt. Each run includes the negative space
# inside its outline so that scenery doesn't show through a fighter.
TORSO = (
    (0, -5, "╭╌╌╮"),
    (-4, -4, "____╯ ˉ╡"),
    (-4, -3, "╲≡╪╲  ╚╡╱╪"),
    (-3, -2, "╲≡╪╲ ╱╪╱"),
    (-2, -1, "╲╪≡V≡╪╱"),
    (-2,  0, "╞═◈═╡"),
)
LEGS = (
    (-3, 1, "/ ╞≡╡ \\"),
    (-4, 2, "/  ╞≡╡  \\"),
    (-5, 3, "╭╪╮╱╘╪╛╲╭╪╮"),
    (-5, 4, "╲╪╡     ╲╪╡"),
    (-5, 5, " ╘╛_     ╘╛_"),
)
STRIDE = (
    (-3, 1, "/ [=] \\"),
    (-3, 2, "| [=]  \\__"),
    (-3, 3, "[=]/  \\[=]"),
    (-3, 4, "|=|    [=]"),
    (-3, 5, "[_]_   [_]_"),
)
CROUCH = (
    (-4, 1, "/  [=]  \\"),
    (-5, 2, "[=] /_\\ [=]"),
    (-5, 3, "[_]_    [_]_"),
)
KICK = (
    (0, 0, "\\_____[====]_]"),
    (0, 1, "/-----'"),
    (-2, 1, "|="),
    (-3, 2, "/ |"),
    (-4, 3, "[=]"),
    (-4, 4, "|=|"),
    (-4, 5, "[_]_"),
)
LOW_KICK = (
    (-4, 1, "/  [=]_______"),
    (-5, 2, "[=] /___[====]_]"),
    (-5, 3, "[_]_"),
)
GUARD = ((-4, -2, "/"), (-5, -1, "{≡"), (-5, 0, "'=)"))
RAISED = ((-6, -5, ".-."), (-6, -4, "{≡}"), (-7, -3, "\\≡|"),
          (-7, -2, "╰≡≡}"))
FRONT = ((5, -2, "\\"), (5, -1, "{"), (4, 0, "/="), (4, 1, "{)"))
ARMS = {
    "punch": ((5, -3, "───[====]{)"), (5, -2, "───'")),
    "grab": ((5, -3, "___[===]{"), (5, -2, "---[===]{")),
    "cast": ((5, -3, "___[===]{"), (5, -2, "---[===]{")),
    "upper": ((5, -3, "/"), (5, -4, "[=]"), (5, -5, "[=]"), (5, -6, "{)")),
    "win": ((5, -3, "/"), (5, -4, "[=]"), (5, -5, "[=]"), (5, -6, "{)")),
    "block": ((5, -4, "{)"), (4, -3, "[=]"), (4, -2, "[=]"), (3, -1, "=/")),
    "cock": ((4, -2, "\\_"), (3, -1, "{)=}")),
    "stun": ((5, -2, "\\"), (6, -1, "\\={)")),
}


def draw_ninja(scr: Screen, spec: Fighter, x: int, floor: int, face: int,
               pose: str = "idle", flash: bool = False, *, top: int = 0, compact: bool = False) -> None:
    """Draw a pose with both feet anchored to the same ground line."""
    belt = floor - 5
    if pose in ("duck", "sweep", "jump", "cock_leg"):
        belt += 2

    def paint(parts) -> None:
        for dx, dy, run in parts:
            if belt + dy < top:
                continue
            if face < 0:
                run = run.translate(MIRROR)
            for i, ch in enumerate(run):
                color = spec.color
                if ch in "(){}ˉ":
                    color = 180
                elif ch in "._-/\\|'" and dy >= -3:
                    color = 245
                elif ch in "╭╮╌╯╰_" and dy < -3:
                    color = spec.accent
                elif ch in "◈#V╲╱":
                    color = spec.dark
                scr.put(x + face * (dx + i), belt + dy, ch, 231 if flash else color)

    if pose == "down":
        paint(((-8, 4, ".--. __==___       "), (-8, 5, "'[#]'==[=]___[===]_]")))
        return
    legs = {"kick": KICK, "walk": STRIDE, "sweep": LOW_KICK,
            "duck": CROUCH, "jump": CROUCH, "cock_leg": CROUCH}.get(pose, LEGS)
    paint(legs)
    paint(TORSO)
    raised = spec.name == "Scorpion" or pose in ("block", "buff", "win")
    paint(RAISED if raised and not compact else GUARD)
    paint(ARMS.get(pose, FRONT))
