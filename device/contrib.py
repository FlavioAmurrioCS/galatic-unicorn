"""Static GitHub contribution graph for the idle screen (temporary).

LEVELS holds 7 rows (Sun..Sat) of 53 weeks, oldest week on the left; each digit
is GitHub's contribution level 0-4. Extracted from a photo of the profile page,
so levels are approximate.
"""

LEVELS = (
    "00000001000000000000100000002000001000001000210013400",
    "21001101100111101101101101111111111111102112111333211",
    "11001111111101111111111110111111111111122111221223144",
    "10001111111111101001111001101111111111111111221401222",
    "11001111111101110111110111100111111011112112212421023",
    "00001011011101101110100001011011101211211212422244012",
    "00000100100000000001001000000000100000001102100023000",
)

# LED colours per level: GitHub's greens, darkened for the LEDs. Level 0 is a
# faint grey so the empty grid stays visible.
COLOURS = ((3, 4, 5), (0, 40, 12), (0, 90, 25), (20, 160, 45), (60, 255, 90))

TOP = 2  # 7 rows centred on the 11-pixel-high display

_pens = None


def draw(gfx):
    """Draw the graph into gfx (doesn't clear or update the display)."""
    global _pens
    if _pens is None:
        _pens = [gfx.create_pen(*c) for c in COLOURS]
    for y, row in enumerate(LEVELS):
        for x, level in enumerate(row):
            gfx.set_pen(_pens[ord(level) - 48])
            gfx.pixel(x, TOP + y)
