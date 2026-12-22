# TypePiano

    pip install pygame
    python piano.py

Use a QWERTY layout. The app opens full screen (F11 toggles). F1 on the menu is free play.

## Import songs

From the full-screen menu, press **I** and choose a `.mid`, `.midi`, or TypePiano `.json` file. No need to switch out of fullscreen first. You can also drag a supported file onto the menu if your desktop environment sends file-drop events to fullscreen windows.

MIDI files are parsed inside TypePiano. Imported songs are converted and saved in `songs/` as JSON automatically. The importer supports standard MIDI format 0 and 1, tempo changes, and note durations. It assigns notes below middle C to the left hand and notes at/above middle C to the right hand as a practical starting split. Chords and overlapping notes are preserved. The app's playable range is C1-B8.

## TypePiano JSON song format

    {"title": "My Song", "bpm": 100, "phrases": ["C4 D4 E4:2", "R:1 G3:0.5 C#4"]}

NOTE:beats (beats default to 1), R = rest, C4 = middle C. Use # for sharps (write Bb as A#). Keep phrases to 4-10 notes.

Optional `left`: `["C3:4 G3:4"]` adds a left-hand part. Here `R` inside a string still means rest. Course progress is saved in `course.json`.

## Notes for agents
- keymap.py: all key bindings (one row per octave).
- learner.py: course order and pass marks, independent of pygame.
- piano.py: MIDI/JSON import, audio, drawing, and input.
