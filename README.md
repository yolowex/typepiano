# TypePiano

    pip install pygame
    python piano.py

Use a QWERTY layout. The app opens full screen (F11 toggles). F1 on the menu is free play.

## Song format (press F11, then drag a .json onto the menu)

    {"title": "My Song", "bpm": 100, "phrases": ["C4 D4 E4:2", "R:1 G3:0.5 C#4"]}

NOTE:beats (beats default to 1), R = rest, C4 = middle C. Use # for sharps
(write Bb as A#). One note at a time (no chords). Keep phrases to 4-10 notes.

## Notes for agents
- keymap.py: all key bindings (one row per octave).
- learner.py: course order and pass marks, independent of pygame.
- piano.py: audio, drawing, input. 

Optional "left": ["C3:4 G3:4"] adds a left-hand part (same beats per phrase as "phrases"). Here "R" inside a string still means rest.
Course progress is saved in course.json.
