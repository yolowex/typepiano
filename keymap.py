"""THE ONLY FILE TO EDIT TO REMAP KEYS.
ROWS: (keys, octave). Keys go up one semitone at a time starting at C.
Octave 4 starts at middle C. Shift moves every row together."""
ROWS = [
    ("zxcvbnm,./", 3),     # C3..A3
    ("asdfghjkl;'\\", 4),  # C4..B4
    ("qwertyuiop[]", 5),   # C5..B5
    ("1234567890-=", 6),   # C6..B6
]
# other keyboard layouts: key pressed -> key it stands for
ALIASES = {"#": "\\"}      # UK: the # key sits where US has \
