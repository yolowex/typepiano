"""Keyboard layout: physical left-side keys play the left hand; right-side keys play right.
Each row is (keys, starting octave, hand). Shift changes both hands' octaves."""
ROWS = [
    ("zxcvbnm", 2, "L"),
    ("asdfghj", 3, "L"),
    ("qwertyu", 4, "L"),
    ("1234567", 5, "L"),
    (",./", 3, "R"),
    ("kl;'\\\\", 4, "R"),
    ("iop[]", 5, "R"),
    ("890-=", 6, "R"),
]
# Other keyboard layouts: key pressed -> key it stands for.
ALIASES = {"#": "\\\\"}  # UK: the # key sits where US has backslash
