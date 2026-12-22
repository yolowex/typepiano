"""Only these keys play notes. Left/right groups map to the corresponding piano hands.
Each entry is (keys, starting octave, hand, semitone offset).
Left Shift lowers both hands by an octave; Right Shift raises both."""
ROWS = [
    ("zxcvb", 2, "L", 0),
    ("nm,./", 2, "R", 5),
    ("asdfg", 3, "L", 0),
    ("hjkl;'", 3, "R", 5),
    ("qwert", 4, "L", 0),
    ("yuiop", 4, "R", 5),
    ("12345", 5, "L", 0),
    ("6890-", 5, "R", 5),
]
ALIASES = {}
