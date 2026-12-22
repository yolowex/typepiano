import array, glob, json, math, os, random, shutil, sys
import pygame
from keymap import NOTE_KEYS, OCTAVE_KEYS
from learner import Learner, HANDS

HERE = os.path.dirname(os.path.abspath(__file__))
SONGS = os.path.join(HERE, "songs")
NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
LOW, HIGH, RATE = 24, 119, 22050          # C1..B8
BG, FG, DIM = (18, 20, 30), (235, 235, 245), (130, 135, 160)
BLUE, GREEN, RED, GOLD = (70, 160, 255), (80, 220, 130), (240, 80, 90), (250, 200, 60)
PURPLE = (190, 110, 255)
ROW_COLORS = [(190, 110, 255), BLUE, GREEN, GOLD]

def midi(name):
    return NAMES.index(name[:-1]) + 12 * (int(name[-1]) + 1)

def load_song(path):
    with open(path, encoding="utf-8") as f:
        raw = json.load(f)
    if "notes" in raw:
        notes = [(int(n["pitch"]), float(n["start"]), float(n["duration"]), n.get("hand", "R"))
                 for n in raw["notes"]]
        spans = [tuple(x) for x in raw.get("spans", [])]
        if not spans and notes:
            spans = [(min(n[1] for n in notes), max(n[1]+n[2] for n in notes))]
    else:
        notes, spans = [], []
        for hand, key in (("R", "phrases"), ("L", "left")):
            beat = 0.0
            for text in raw.get(key, []):
                first = beat
                for token in text.split():
                    name, _, length = token.partition(":")
                    length = float(length or 1)
                    if length <= 0: raise ValueError("length must be above 0")
                    if name != "R":
                        if not LOW <= midi(name) <= HIGH: raise ValueError(f"{name} is out of range")
                        notes.append((midi(name), beat, length, hand))
                    beat += length
                if hand == "R": spans.append((first, beat))
    notes.sort(key=lambda n: n[1])
    bpm = float(raw["bpm"])
    if not any(n[3] == "R" for n in notes) or bpm <= 0:
        raise ValueError("needs right-hand notes and a positive bpm")
    if any(not LOW <= n[0] <= HIGH or n[2] <= 0 or n[3] not in ("R","L") for n in notes):
        raise ValueError("invalid MIDI note data")
    return {"title":str(raw["title"]), "bpm":bpm, "notes":notes, "spans":spans,
            "two_hands":any(n[3] == "L" for n in notes)}


def read_varlen(data, pos):
    value = 0
    while True:
        if pos >= len(data): raise ValueError("truncated MIDI event")
        byte = data[pos]; pos += 1
        value = (value << 7) | (byte & 0x7f)
        if not byte & 0x80: return value, pos

def parse_midi(path):
    """Parse standard MIDI (format 0/1) without external packages."""
    data = open(path, "rb").read()
    if len(data) < 14 or data[:4] != b"MThd": raise ValueError("not a valid MIDI file")
    import struct
    header_len = int.from_bytes(data[4:8], "big")
    fmt, track_count, division = struct.unpack(">HHH", data[8:14])
    if fmt not in (0, 1): raise ValueError("only standard MIDI format 0 or 1 is supported")
    if division & 0x8000 or division == 0: raise ValueError("SMPTE-time MIDI files are not supported")
    pos = 8 + header_len
    tempos, raw_notes = [(0, 500000)], []
    for track_no in range(track_count):
        if data[pos:pos+4] != b"MTrk": raise ValueError("invalid MIDI track")
        size = int.from_bytes(data[pos+4:pos+8], "big")
        track = data[pos+8:pos+8+size]; pos += 8 + size
        p = tick = running = 0
        active = {}
        while p < len(track):
            delta, p = read_varlen(track, p); tick += delta
            if p >= len(track): break
            status = track[p]
            if status & 0x80:
                p += 1
                if status < 0xf0: running = status
            else:
                if not running: raise ValueError("invalid MIDI running status")
                status = running
            if status == 0xff:
                if p >= len(track): break
                kind = track[p]; p += 1
                length, p = read_varlen(track, p)
                payload = track[p:p+length]; p += length
                if kind == 0x51 and length == 3: tempos.append((tick, int.from_bytes(payload, "big")))
                continue
            if status in (0xf0, 0xf7):
                length, p = read_varlen(track, p); p += length; continue
            if status >= 0xf0:
                p += {0xf1:1, 0xf2:2, 0xf3:1}.get(status, 0); continue
            command, channel = status & 0xf0, status & 0x0f
            if p + 2 > len(track): break
            a, b = track[p], track[p+1]; p += 2
            key = (channel, a)
            if command == 0x90 and b:
                active.setdefault(key, []).append(tick)
            elif command == 0x80 or (command == 0x90 and not b):
                queue = active.get(key, [])
                if queue:
                    start = queue.pop(0)
                    if tick > start: raw_notes.append((start, tick, a))
    if not raw_notes: raise ValueError("MIDI contains no playable notes")
    tempos.sort()
    def seconds_at(target):
        elapsed, last_tick, tempo = 0.0, 0, 500000
        for at, new_tempo in tempos:
            if at > target: break
            if at > last_tick:
                elapsed += (at-last_tick) * tempo / division / 1000000
                last_tick = at
            tempo = new_tempo
        return elapsed + (target-last_tick) * tempo / division / 1000000
    events = []
    for start, end, pitch in raw_notes:
        a, b = seconds_at(start)*2, seconds_at(end)*2
        if LOW <= pitch <= HIGH and b > a:
            events.append({"pitch":pitch,"start":round(a,5),"duration":round(b-a,5),
                           "hand":"L" if pitch < 60 else "R"})
    if not events: raise ValueError("MIDI notes are outside TypePiano's C1-B8 range")
    # Trim leading silence so the first note is visible when the song opens.
    first_beat = min((n["start"] for n in events if n["hand"] == "R"), default=min(n["start"] for n in events))
    for n in events:
        n["start"] = round(n["start"] - first_beat, 5)
    if not any(n["hand"] == "R" for n in events):
        for n in events: n["hand"] = "R"
    return {"title":os.path.splitext(os.path.basename(path))[0].replace("_"," ").title(),
            "bpm":120,"notes":events,
            "spans":[(0.0,max(n["start"]+n["duration"] for n in events))]}

def sound(freq, seconds, decay, volume):
    parts = [(h, a) for h, a in ((1, 1), (2, .4), (3, .15)) if freq * h < 10000]
    step = 2 * math.pi * freq / RATE
    buf = array.array("h", (int(volume * min(1, i / 150) * math.exp(-decay * i / RATE)
                                * sum(a * math.sin(h * step * i) for h, a in parts))
                            for i in range(int(RATE * seconds))))
    return pygame.mixer.Sound(buffer=buf.tobytes())

class App:
    def __init__(self):
        pygame.mixer.pre_init(RATE, -16, 1, 256, allowedchanges=0)
        pygame.init()
        pygame.mixer.set_num_channels(48)
        self.full = True
        self.set_screen()
        # Each hand owns an independent chromatic octave. Start one octave apart.
        self.hand_octaves = {"L": 2, "R": 3}
        self.keys = {}  # keycode -> (semitone, hand)
        for hand, chars in NOTE_KEYS.items():
            for semitone, char in enumerate(chars):
                self.keys[pygame.key.key_code(char)] = (semitone, hand)
        self.octave_controls = {
            pygame.key.key_code(char): action
            for action, char in OCTAVE_KEYS.items()
        }
        self.sounds = {}
        for m in range(LOW, HIGH + 1):
            if m % 8 == 0:
                pygame.event.pump()
                self.screen.fill(BG)
                self.text(f"Tuning the piano... {100 * (m - LOW) // (HIGH - LOW)}%", self.W // 2, self.H // 2, 48, center=True)
                pygame.display.flip()
            self.sounds[m] = sound(440 * 2 ** ((m - 69) / 12), 1.5, 2.5, 5000)
        self.ticks = [sound(1800, .04, 90, 5000), sound(1200, .04, 90, 3000)]
        self.metronome, self.message = True, ""
        self.held, self.flash, self.trails = {}, {}, []
        self.menu()

    def set_screen(self):
        self.screen = (pygame.display.set_mode((0, 0), pygame.FULLSCREEN) if self.full
                       else pygame.display.set_mode((1280, 720), pygame.RESIZABLE))
        pygame.display.set_caption("TypePiano")
        self.layout()

    def layout(self):
        self.W, self.H = self.screen.get_size()
        kh = int(self.H * .22)
        self.key_y = self.H - kh - 40
        self.top = 130
        self.ppb = (self.key_y - self.top) / 5  # pixels per beat
        whites = [m for m in range(LOW, HIGH + 1) if "#" not in NAMES[m % 12]]
        w = self.W / len(whites)
        self.rects = {m: pygame.Rect(int(i * w), self.key_y, max(2, int(w) - 1), kh)
                      for i, m in enumerate(whites)}
        for m in range(LOW, HIGH + 1):
            if m not in self.rects:
                self.rects[m] = pygame.Rect(int(self.rects[m - 1].right - w * .32), self.key_y, int(w * .64), int(kh * .62))

    def text(self, s, x, y, size=30, color=FG, center=False):
        img = pygame.font.Font(None, size).render(s, True, color)
        self.screen.blit(img, img.get_rect(midtop=(x, y)) if center else (x, y))

    def now(self):
        return pygame.time.get_ticks() / 1000

    def label(self, m):
        for code, (semitone, hand) in self.keys.items():
            if 12 * (self.hand_octaves[hand] + 1) + semitone == m:
                return pygame.key.name(code).upper()
        return ""

    def menu(self):
        self.mode, self.songs, self.sel = "menu", [], 0
        for path in sorted(glob.glob(os.path.join(SONGS, "*.json"))):
            try:
                self.songs.append(load_song(path))
            except Exception as e:
                self.message = f"Skipped {os.path.basename(path)}: {e}"
        self.mastery = [Learner(s).mastery() for s in self.songs]

    def import_song(self, path):
        try:
            ext = os.path.splitext(path)[1].lower()
            if ext in (".mid", ".midi"):
                raw = parse_midi(path)
                title = raw["title"]
                dest = os.path.join(SONGS, os.path.splitext(os.path.basename(path))[0] + ".json")
            elif ext == ".json":
                with open(path, encoding="utf-8") as f:
                    raw = json.load(f)
                title = load_song(path)["title"]
                dest = os.path.join(SONGS, os.path.basename(path))
                if os.path.exists(dest): raise ValueError("a song with that filename already exists")
            else:
                raise ValueError("choose a .mid, .midi, or .json file")

            # Learning starts with the right hand, so align imported material to
            # its first melody note rather than an earlier bass/accompaniment note.
            # Keep accompaniment that overlaps the melody entrance.
            if "notes" in raw:
                melody_starts = [float(n["start"]) for n in raw["notes"]
                                 if n.get("hand", "R") == "R"]
                if melody_starts:
                    first = min(melody_starts)
                    if first > 0:
                        kept = []
                        for note in raw["notes"]:
                            start = float(note["start"]) - first
                            end = start + float(note["duration"])
                            if end <= 0:
                                continue
                            note = dict(note)
                            note["start"] = round(max(0.0, start), 5)
                            note["duration"] = round(end - max(0.0, start), 5)
                            kept.append(note)
                        raw["notes"] = kept
                        raw["spans"] = [[0.0, round(max(
                            n["start"] + n["duration"] for n in kept), 5)]]
            with open(dest, "x", encoding="utf-8") as f:
                json.dump(raw, f, indent=2)
            self.menu()
            self.message = f"Imported {title}"
        except Exception as e:
            self.message = f"Import failed: {e}"

    def choose_song_file(self):
        try:
            import tkinter as tk
            from tkinter import filedialog
            root = tk.Tk(); root.withdraw(); root.attributes("-topmost", True)
            path = filedialog.askopenfilename(title="Import a song",
                filetypes=[("MIDI and TypePiano songs", "*.mid *.midi *.json"),
                           ("MIDI files", "*.mid *.midi"), ("JSON songs", "*.json")])
            root.destroy()
            if path: self.import_song(path)
        except Exception as e:
            self.message = f"File picker unavailable: {e}"

    def prepare(self):
        spans = self.song["spans"]
        if self.kind == "learn":
            self.task = self.learner.next_task()
        else:
            self.task = {"kind": "Full song", "hand": "B", "a": spans[0][0], "b": spans[-1][1], "tempo": 1.0, "lit": True}
        t = self.task
        part = [n for n in self.song["notes"] if t["a"] <= n[1] < t["b"]]
        self.notes = [n for n in part if t["hand"] in ("B", n[3])]
        self.backing = [n for n in part if n not in self.notes]
        self.speed = 1.0
        self.spb = 60 / (self.song["bpm"] * t["tempo"] * self.speed)
        self.start = t["a"]
        self.mode, self.message = "ready", ""
        self.hits = {}

    def change_speed(self, amount):
        """Change playback speed while keeping the current beat under the playhead."""
        self.speed = max(0.5, min(2.0, round(self.speed + amount, 2)))
        if self.mode in ("play", "demo"):
            current_beat = self.beat()
            self.spb = 60 / (self.song["bpm"] * self.task["tempo"] * self.speed)
            self.t0 = self.now() - (current_beat - self.start) * self.spb
        elif self.mode == "ready":
            self.spb = 60 / (self.song["bpm"] * self.task["tempo"] * self.speed)

    def begin(self, demo=False):
        self.mode = "demo" if demo else "play"
        self.auto = sorted(self.notes + self.backing, key=lambda n: n[1]) if demo else self.backing
        self.t0 = self.now() + 4 * self.spb  # four-beat count-in
        self.index = self.errors = 0
        self.hits, self.stops = {}, []
        self.tick, self.message = None, ""

    def beat(self):
        return self.start + (self.now() - self.t0) / self.spb

    def when(self, note):
        return self.t0 + (note[1] - self.start) * self.spb

    def finish(self):
        n = len(self.notes)
        acc = len(self.hits) / max(1, n + self.errors)
        timing = sum(self.hits.values()) / max(1, len(self.hits))
        score = acc * (.6 + .4 * timing)
        self.message = f"score {score:.0%}   notes {acc:.0%}   on beat {timing:.0%}"
        if self.kind == "learn":
            passed = self.learner.finish(self.task, score)
            self.message = ("PASSED   " if passed else "AGAIN   ") + self.message
        self.mode = "result"

    def press(self, m, hand=None):
        color = BLUE
        if self.mode == "play":
            near = [(abs(self.now() - self.when(x)), i) for i, x in enumerate(self.notes)
                    if x[0] == m and (hand is None or x[3] == hand) and i not in self.hits]
            d, i = min(near, default=(9, 0))
            if d <= .25:
                self.hits[i] = 1.0 if d <= .12 else .6
                color = GREEN
                self.message = "PERFECT" if d <= .12 else "EARLY" if self.now() < self.when(self.notes[i]) else "LATE"
            else:
                self.errors += 1
                color, self.message = RED, "MISS"
        self.flash[m] = (color, self.now() + .25)

    def key(self, k):
        if k in self.octave_controls:
            action = self.octave_controls[k]
            if action == "L_UP":
                self.hand_octaves["L"] = min(8, self.hand_octaves["L"] + 1)
            elif action == "L_MATCH":
                self.hand_octaves["L"] = max(1, self.hand_octaves["R"] - 1)
            elif action == "L_DOWN":
                self.hand_octaves["L"] = max(1, self.hand_octaves["L"] - 1)
            elif action == "R_UP":
                self.hand_octaves["R"] = min(8, self.hand_octaves["R"] + 1)
            elif action == "R_MATCH":
                self.hand_octaves["R"] = min(8, self.hand_octaves["L"] + 1)
            elif action == "R_DOWN":
                self.hand_octaves["R"] = max(1, self.hand_octaves["R"] - 1)
        elif k == pygame.K_F11:
            self.full = not self.full
            self.set_screen()
        elif k == pygame.K_F2:
            self.metronome = not self.metronome
        elif k in (pygame.K_LEFTBRACKET, pygame.K_MINUS, pygame.K_KP_MINUS) and self.mode in ("ready", "play", "demo", "result"):
            self.change_speed(-0.05)
        elif k in (pygame.K_RIGHTBRACKET, pygame.K_EQUALS, pygame.K_KP_PLUS) and self.mode in ("ready", "play", "demo", "result"):
            self.change_speed(0.05)
        elif k == pygame.K_ESCAPE:
            if self.mode == "menu":
                pygame.quit()
                sys.exit()
            self.message = ""
            self.menu()
        elif self.mode == "menu":
            if k == pygame.K_i:
                self.choose_song_file()
            elif pygame.K_1 <= k <= pygame.K_9 and k - pygame.K_1 < len(self.songs):
                self.sel = k - pygame.K_1
            elif k in (pygame.K_UP, pygame.K_DOWN) and self.songs:
                self.sel = (self.sel + (1 if k == pygame.K_DOWN else -1)) % len(self.songs)
            elif k == pygame.K_F1:
                self.mode, self.message = "free", ""
            elif k == pygame.K_F5:
                self.menu()
            elif k in (pygame.K_RETURN, pygame.K_SPACE, pygame.K_TAB) and self.songs:
                self.song = self.songs[self.sel]
                self.learner = Learner(self.song)
                self.kind = "learn" if k == pygame.K_RETURN else "song"
                self.prepare()
                if k == pygame.K_TAB:
                    self.begin(demo=True)
        elif self.mode == "ready" and self.kind == "learn" and k in (pygame.K_LEFT, pygame.K_RIGHT):
            self.learner.jump(1 if k == pygame.K_RIGHT else -1)
            self.prepare()
        elif k == pygame.K_SPACE and self.mode in ("ready", "demo"):
            self.begin()
        elif k == pygame.K_SPACE and self.mode == "result":
            self.prepare()
        elif k == pygame.K_TAB and self.mode in ("ready", "result"):
            if self.mode == "result":
                self.prepare()
            self.begin(demo=True)
        elif k in self.keys and k not in self.held:
            semitone, hand = self.keys[k]
            m = 12 * (self.hand_octaves[hand] + 1) + semitone
            if m in self.sounds:
                self.held[k] = (m, self.sounds[m].play())
                if self.mode == "free":
                    self.trails.append([m, self.now(), None, k])
                self.press(m, hand)

    def release(self, k):
        if k in self.held:
            _, ch = self.held.pop(k)
            if ch:
                ch.fadeout(180)
            for t in self.trails:
                if t[3] == k and t[2] is None:
                    t[2] = self.now()

    def update(self):
        if self.mode not in ("play", "demo"):
            return
        b = math.floor(self.beat() + .02)
        if b != self.tick:
            self.tick = b
            if self.metronome:
                self.ticks[0 if b % 4 == 0 else 1].play()
        while self.index < len(self.auto) and self.now() >= self.when(self.auto[self.index]):
            m, _, length, _ = self.auto[self.index]
            ch = self.sounds[m].play()
            if ch:
                ch.set_volume(1.0 if self.mode == "demo" else .4)
            self.stops.append((self.now() + length * self.spb * .95, ch))
            if self.mode == "demo":
                self.flash[m] = (BLUE, self.now() + length * self.spb * .8)
            self.index += 1
        for stop in [x for x in self.stops if x[0] <= self.now()]:
            if stop[1]:
                stop[1].fadeout(80)
            self.stops.remove(stop)
        if self.beat() > self.task["b"] + .5:
            if self.mode == "demo":
                self.mode = "ready"
            else:
                self.finish()

    def draw_notes(self):
        # one rule everywhere: a note's bottom edge reaches the keys exactly on its beat
        pos = self.beat() if self.mode in ("play", "demo") else self.start - 4
        for b in range(math.floor(pos), math.floor(pos) + 7):
            y = self.key_y - (b - pos) * self.ppb
            pygame.draw.line(self.screen, (110, 115, 150) if b % 4 == 0 else (48, 52, 72),
                             (0, y), (self.W, y), 3 if b % 4 == 0 else 1)
            self.text(str(b % 4 + 1), 6, y - 22, 26, DIM)
        for i, (m, beat, length, hand) in enumerate(self.notes):
            r = self.rects[m]
            h = max(14, int(length * self.ppb) - 5)
            box = pygame.Rect(r.x, int(self.key_y - (beat - pos) * self.ppb) - h, max(r.w, 20), h)
            color = GREEN if i in self.hits else PURPLE if hand == "L" else BLUE
            pygame.draw.rect(self.screen, color, box, border_radius=6)
            self.text(self.label(m) or "SHIFT", box.centerx, box.bottom - 22, 28, BG, True)

    def chart(self):
        scores = self.learner.s["scores"]
        self.text("Your learning curve", 30, self.top + 10, 26, DIM)
        pts = [(30 + i * 8, self.top + 130 - v * 100) for i, v in enumerate(scores)]
        if len(pts) > 1:
            pygame.draw.lines(self.screen, GREEN, False, pts, 3)

    def draw_beats(self):
        if self.mode in ("play", "demo"):
            b = self.beat()
        else:
            b = self.now() * (self.song["bpm"] if self.mode != "free" else 90) / 60
        for i in range(4):
            on = math.floor(b) % 4 == i
            size = 12 + (int(9 * (1 - b % 1)) if on else 0)
            x = self.W - 200 + i * 50
            pygame.draw.circle(self.screen, (GOLD if i == 0 else GREEN) if on else (60, 64, 85), (x, 45), size)
            self.text(str(i + 1), x, 75, 26, DIM, True)

    def draw(self):
        self.screen.fill(BG)
        area = pygame.Rect(0, self.top, self.W, self.key_y - self.top)
        self.screen.set_clip(area)
        if self.mode == "free":
            for m, on, off, _ in self.trails:
                r = self.rects[m]
                y = self.key_y - (self.now() - (off or self.now())) * 200
                h = max(6, ((off or self.now()) - on) * 200)
                pygame.draw.rect(self.screen, BLUE, (r.x, y - h, r.w, h), border_radius=5)
            self.trails = [t for t in self.trails if not t[2] or self.now() - t[2] < 4]
        elif self.mode == "menu":
            for i in range(40):  # drifting idle notes
                rng = random.Random(i)
                y = self.top + (self.now() * rng.randint(30, 90) + rng.randint(0, 900)) % area.h
                pygame.draw.rect(self.screen, (32, 46, 80), (rng.randrange(self.W), y, 18, 40), border_radius=6)
            first = max(0, self.sel - 7)
            for i, song in enumerate(self.songs[first:first + 8], first):
                self.text(f"{i + 1}.  {song['title']}   ({self.mastery[i]:.0%} learned)", self.W // 2,
                          self.top + 10 + (i - first) * 34, 34, GOLD if i == self.sel else FG, True)
        else:
            self.draw_notes()
            if self.kind == "learn" and self.mode in ("ready", "result"):
                self.chart()
        self.screen.set_clip(None)

        if self.mode == "menu":
            self.text("TypePiano", 20, 15, 72)
            self.text("UP/DOWN: choose   ENTER: learn   SPACE: play song   TAB: listen   F1: free play", 20, 70, 26, DIM)
            self.text("I: import MIDI/JSON   or drag a file here   F5: reload   ESC: quit", 20, 95, 26, DIM)
        elif self.mode == "free":
            self.text("Free play", 20, 15, 48)
            self.text("ESC: menu", 20, 65, 26, DIM)
        else:
            t = self.task
            step = (f"   step {min(self.learner.s['step'] + 1, len(self.learner.steps))}/{len(self.learner.steps)}"
                    if self.kind == "learn" else "")
            self.text(f"{self.song['title']}   |   {t['kind']}: {HANDS[t['hand']]}   |   {self.song['bpm'] * t['tempo'] * self.speed:.0f} BPM ({self.speed:.0%}){step}", 20, 15, 40)
            self.text({"ready": "SPACE: start   TAB: listen   LEFT/RIGHT: change step   [ ]: speed   F2: metronome   ESC: menu",
                       "demo": "Listening...   SPACE: your turn   [ ]: speed   F2: metronome",
                       "play": "[ ]: speed   F2: metronome   ESC: menu",
                       "result": "SPACE: next   TAB: listen   [ ]: speed   ESC: menu"}[self.mode],
                      20, 60, 26, DIM)
            if self.mode in ("play", "demo") and self.now() < self.t0:
                self.text(str(5 - math.ceil((self.t0 - self.now()) / self.spb)), self.W // 2, self.top + 40, 120, center=True)
        if self.mode != "menu":
            self.draw_beats()
        if self.message:
            self.text(self.message, self.W // 2, 92, 40, GOLD, True)
        self.text(
            f"Left octave: C{self.hand_octaves['L']} (T up, G = right - 1, B down)   |   "
            f"Right octave: C{self.hand_octaves['R']} (Y up, H = left + 1, N down)",
            self.W // 2, self.H - 28, 24, DIM, True
        )

        for hand, color in (("L", PURPLE), ("R", BLUE)):
            a = 12 * (self.hand_octaves[hand] + 1)
            z = a + 11
            if a in self.rects and z in self.rects:
                pygame.draw.rect(self.screen, color, (
                    self.rects[a].x, self.key_y - 6,
                    self.rects[z].right - self.rects[a].x - 2, 5
                ))
        down = {m for m, _ in self.held.values()}
        hints = set()
        if self.mode == "play" and self.task["lit"]:
            hints = {n[0] for i, n in enumerate(self.notes) if i not in self.hits and abs(self.now() - self.when(n)) <= .25}
        for m, r in sorted(self.rects.items(), key=lambda x: "#" in NAMES[x[0] % 12]):
            black = "#" in NAMES[m % 12]
            color = (35, 35, 45) if black else (240, 240, 240)
            if m in hints:
                color = GOLD
            flash = self.flash.get(m)
            if flash and (m in down or flash[1] > self.now()):
                color = flash[0]
            pygame.draw.rect(self.screen, color, r, border_radius=4)
            self.text(self.label(m), r.centerx, r.bottom - 24, 24, DIM, True)
            if m % 12 == 0:
                self.text(f"C{m // 12 - 1}", r.centerx, r.bottom - 46, 18, DIM, True)
        pygame.display.flip()

    def run(self):
        clock = pygame.time.Clock()
        while True:
            for e in pygame.event.get():
                if e.type == pygame.QUIT:
                    pygame.quit()
                    sys.exit()
                elif e.type == pygame.KEYDOWN:
                    self.key(e.key)
                elif e.type == pygame.KEYUP:
                    self.release(e.key)
                elif e.type == pygame.VIDEORESIZE:
                    self.layout()
                elif e.type == pygame.DROPFILE and self.mode == "menu":
                    self.import_song(e.file)
            self.update()
            self.draw()
            clock.tick(120)

if __name__ == "__main__":
    App().run()
