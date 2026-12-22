"""The course (no pygame). Per phrase: right hand, left hand, both, each at
60/80/100% tempo. Then phrases are chained, then tested. Every step is timed."""
import json, os, time

PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "course.json")
HANDS = {"R": "Right hand", "L": "Left hand", "B": "Both hands"}
DAYS = [1, 3, 7, 21]

class Learner:
    def __init__(self, song):
        try:
            with open(PATH) as f:
                self.all = json.load(f)
        except (OSError, ValueError):
            self.all = {}
        self.s = self.all.setdefault(song["title"], {"step": 0, "fails": 0, "scores": [], "due": 0, "box": 0})
        hands = "RLB" if song["two_hands"] else "R"
        spans, self.steps = song["spans"], []
        def add(kind, hand, a, b, tempo, lit=True):
            self.steps.append({"kind": kind, "hand": hand, "a": a, "b": b, "tempo": tempo, "lit": lit})
        for i, (a, b) in enumerate(spans):
            for hand in hands:
                for tempo in (.6, .8, 1.0):
                    add(f"Phrase {i + 1}", hand, a, b, tempo)
            if i:
                for tempo in (.8, 1.0):
                    add(f"Phrases 1-{i + 1}", hands[-1], spans[0][0], b, tempo)
        for hand in hands:
            add("TEST", hand, spans[0][0], spans[-1][1], 1.0, False)

    def next_task(self):
        s, n = self.s, len(self.steps)
        if s["step"] >= n:  # finished: spaced review with the final test
            return dict(self.steps[-1], kind="REVIEW" if time.time() >= s["due"] else "Practice")
        t = dict(self.steps[s["step"]])
        if s["fails"] >= 2 and t["kind"] != "TEST":  # struggling: slow down
            t["tempo"] = round(max(.4, t["tempo"] - .1 * (s["fails"] - 1)), 2)
        return t

    def finish(self, t, score):
        s = self.s
        passed = score >= (.9 if t["kind"] in ("TEST", "REVIEW") else .8)
        s["scores"] = (s["scores"] + [round(score, 2)])[-40:]
        if passed and s["step"] < len(self.steps):
            s["step"], s["fails"] = s["step"] + 1, 0
            s["due"] = time.time() + 86400
        elif passed and t["kind"] == "REVIEW":
            s["box"] = min(s["box"] + 1, len(DAYS) - 1)
            s["due"] = time.time() + 86400 * DAYS[s["box"]]
        elif not passed:
            s["fails"] += 1
        self.save()
        return passed

    def jump(self, d):
        self.s["step"] = max(0, min(len(self.steps) - 1, self.s["step"] + d))
        self.s["fails"] = 0
        self.save()

    def save(self):
        with open(PATH, "w") as f:
            json.dump(self.all, f)

    def mastery(self):
        return min(1, self.s["step"] / len(self.steps))
