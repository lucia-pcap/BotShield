"""
Physical keyboard layout model and digraph distance computation.

Based on the standard QWERTY layout coordinates used by the BotShield capture
SDK (`web_login/static/collector.js`) and by the feature extractor
(`packages/hg_features/features.py`).
"""

from typing import Optional


# Relative key coordinates in rows and columns [row, column]
KEY_COORDINATES: dict[str, tuple[float, float]] = {
    # Number row (row 0)
    "`": (0.0, 0.0), "~": (0.0, 0.0),
    "1": (0.0, 1.0), "!": (0.0, 1.0),
    "2": (0.0, 2.0), "@": (0.0, 2.0),
    "3": (0.0, 3.0), "#": (0.0, 3.0),
    "4": (0.0, 4.0), "$": (0.0, 4.0),
    "5": (0.0, 5.0), "%": (0.0, 5.0),
    "6": (0.0, 6.0), "^": (0.0, 6.0),
    "7": (0.0, 7.0), "&": (0.0, 7.0),
    "8": (0.0, 8.0), "*": (0.0, 8.0),
    "9": (0.0, 9.0), "(": (0.0, 9.0),
    "0": (0.0, 10.0), ")": (0.0, 10.0),
    "-": (0.0, 11.0), "_": (0.0, 11.0),
    "=": (0.0, 12.0), "+": (0.0, 12.0),

    # Top QWERTY row (row 1)
    "q": (1.0, 1.5), "Q": (1.0, 1.5),
    "w": (1.0, 2.5), "W": (1.0, 2.5),
    "e": (1.0, 3.5), "E": (1.0, 3.5),
    "r": (1.0, 4.5), "R": (1.0, 4.5),
    "t": (1.0, 5.5), "T": (1.0, 5.5),
    "y": (1.0, 6.5), "Y": (1.0, 6.5),
    "u": (1.0, 7.5), "U": (1.0, 7.5),
    "i": (1.0, 8.5), "I": (1.0, 8.5),
    "o": (1.0, 9.5), "O": (1.0, 9.5),
    "p": (1.0, 10.5), "P": (1.0, 10.5),
    "[": (1.0, 11.5), "{": (1.0, 11.5),
    "]": (1.0, 12.5), "}": (1.0, 12.5),

    # Middle ASDF row (row 2)
    "a": (2.0, 1.7), "A": (2.0, 1.7),
    "s": (2.0, 2.7), "S": (2.0, 2.7),
    "d": (2.0, 3.7), "D": (2.0, 3.7),
    "f": (2.0, 4.7), "F": (2.0, 4.7),
    "g": (2.0, 5.7), "G": (2.0, 5.7),
    "h": (2.0, 6.7), "H": (2.0, 6.7),
    "j": (2.0, 7.7), "J": (2.0, 7.7),
    "k": (2.0, 8.7), "K": (2.0, 8.7),
    "l": (2.0, 9.7), "L": (2.0, 9.7),
    ";": (2.0, 10.7), ":": (2.0, 10.7),
    "'": (2.0, 11.7), '"': (2.0, 11.7),

    # Bottom ZXCV row (row 3)
    "z": (3.0, 2.2), "Z": (3.0, 2.2),
    "x": (3.0, 3.2), "X": (3.0, 3.2),
    "c": (3.0, 4.2), "C": (3.0, 4.2),
    "v": (3.0, 5.2), "V": (3.0, 5.2),
    "b": (3.0, 6.2), "B": (3.0, 6.2),
    "n": (3.0, 7.2), "N": (3.0, 7.2),
    "m": (3.0, 8.2), "M": (3.0, 8.2),
    ",": (3.0, 9.2), "<": (3.0, 9.2),
    ".": (3.0, 10.2), ">": (3.0, 10.2),
    "/": (3.0, 11.2), "?": (3.0, 11.2),

    # Space bar (row 4)
    " ": (4.0, 5.0),
}


def calculate_digram_distance(char1: Optional[str], char2: str) -> int:
    """
    Computes the physical keyboard distance category between two consecutive characters.

    Categories according to the BotShield specification:
        0: Same key (zero distance).
        1: Adjacent or nearby keys (maxDiff <= 1.5).
        2: Medium distance (maxDiff <= 3.0).
        3: Distant keys (maxDiff > 3.0, hand switch or extremes).

    If char1 is None (first key) or either key is not in the map, returns 2 (medium distance).
    """
    if char1 is None:
        return 2

    coord1 = KEY_COORDINATES.get(char1)
    coord2 = KEY_COORDINATES.get(char2)

    if not coord1 or not coord2:
        return 2

    r1, c1 = coord1
    r2, c2 = coord2

    row_diff = abs(r1 - r2)
    col_diff = abs(c1 - c2)
    max_diff = max(row_diff, col_diff)

    if row_diff == 0.0 and col_diff == 0.0:
        return 0
    if max_diff <= 1.5:
        return 1
    if max_diff <= 3.0:
        return 2
    return 3
