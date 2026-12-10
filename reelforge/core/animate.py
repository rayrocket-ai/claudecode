"""Animated explainers: a script becomes scenes of moving parts, timed to the words.

Studied from reference 4 (docs/REFERENCE-FORMATS.md). The creator there has
an agent turn a script into short animated clips -- a chip whose cores light
up as the voice says "6,144 CUDA cores", a laptop whose revenue counter runs
to $1,000,000, a terminal line typing itself -- and he shows the recipe:

1. **Script -> scenes.** The script is broken into beats (hook, problem,
   shift, proof, CTA), each a few seconds long.
2. **A density budget per scene.** His table, which this module enforces:

   ======================== ============================ =====================
   What                     Required                     Per second
   ======================== ============================ =====================
   Key animations           3+ per scene, 1 per 0.75 s   about 1.3 a second
   Kinds of move            4+ per scene, 1 per 0.6 s    about 1.7 a second
   Actions on every word    2+ on every word, 2.5 avg    about 8-10 a second
   Components together      12+ per scene                --
   Scenes with real 3D      at least half the video      --
   ======================== ============================ =====================

   A *key animation* is a chain: one component acts, another answers, and the
   result can be read ("the cores light up -> the counter runs to 6,144").
3. **Real objects, not guesses.** For each thing named, find a real photo and
   build the 3D object from it. Here a photo becomes the face of a 3D slab
   that can tilt, lift, explode into layers and reassemble; without a photo
   the object is drawn procedurally (chip, laptop, phone, stack).
4. **An animation engine.** He uses GSAP; ReelForge already draws with
   Remotion, which is the same idea made frame-exact -- every frame is a pure
   function of time, so a render is repeatable. The GSAP eases are in ease.ts.

As everywhere in ReelForge, Python decides and Remotion draws. The spec (from
the motion-designer agent, or written by hand) says *what* moves on *which
word*; this module resolves words to frames, adds the per-word micro actions,
checks the budget, and hands Remotion a timeline it only has to play.

The per-word actions are generated here rather than asked of the model:
"something reacts on every word" is a rule, and rules belong in code. Each
word gets a *tick* on the component the voice is about and a *spark* on
another, so the frame never sits still while someone is talking.
"""

from __future__ import annotations

import copy
import json
import math
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

FPS = 30
WIDTH, HEIGHT = 1080, 1920

# ---------------------------------------------------------------------------
# the rubric (reference 4's table)
# ---------------------------------------------------------------------------

KEY_MIN, KEY_EVERY = 3, 0.75
MOVES_MIN, MOVE_EVERY = 4, 0.6
ACTIONS_PER_WORD_MIN, ACTIONS_PER_WORD_AVG = 2, 2.5
PARTS_MIN = 12
SHARE_3D = 0.5
SCENE_MAX = 10.0       # his beats run 3-9 s; longer than this, split the beat
WORDS_PER_SECOND = 3.4  # "the voice says 3-4 words a second", for scripts with no audio

BEATS = ("hook", "problem", "shift", "proof", "point", "cta")
THEMES = ("space", "paper", "dark")
CAMERAS = ("static", "push", "pull", "orbit", "pan", "tilt", "rise")

# What each kind of component is, how many visible parts it counts as when
# the budget asks for "components working together", and whether it is a
# real 3D object. Composite kinds count their parts because that is what the
# viewer sees move: a node grid of six agents is six cards and six beams.
KINDS: dict[str, dict[str, Any]] = {
    "headline": {"parts": 1, "three_d": False},
    "terminal": {"parts": 1, "three_d": False},
    "pill":     {"parts": 1, "three_d": False},
    "icon":     {"parts": 1, "three_d": False},
    "counter":  {"parts": 1, "three_d": False},
    "chart":    {"parts": 2, "three_d": False},   # axes, line
    "beam":     {"parts": 1, "three_d": False},
    "image":    {"parts": 1, "three_d": False},   # a flat picture card
    "photo":    {"parts": 1, "three_d": True},    # a photo built into a 3D slab (+1 per layer)
    "chip":     {"parts": 4, "three_d": True},    # board, package, die, core grid
    "laptop":   {"parts": 3, "three_d": True},    # base, keyboard, screen
    "phone":    {"parts": 2, "three_d": True},    # body, screen
    "stack":    {"parts": 0, "three_d": True},    # one per layer
    "nodes":    {"parts": 0, "three_d": True},    # one per node, one per beam
}

# Moves. Entrances make a hidden component appear; holds change it and keep
# the change; beats play and return. Some only make sense on some kinds.
ENTRANCES = ("pop", "rise", "drop", "slide-left", "slide-right", "flip", "unfold",
             "zoom-in", "spin-in", "assemble", "type", "draw")
HOLDS = ("explode", "orbit", "tilt", "lift", "glow", "count", "highlight", "light-up",
         "connect", "dim", "exit")
BEATS_MOVES = ("pulse", "shake", "wobble", "bounce", "shine")
MOVES = ENTRANCES + HOLDS + BEATS_MOVES
MICRO = ("tick", "spark")

ONLY_ON: dict[str, tuple[str, ...]] = {
    "type": ("terminal", "headline"),
    "highlight": ("terminal", "headline"),
    "count": ("counter",),
    "draw": ("chart", "beam"),
    "connect": ("beam", "nodes"),
    "light-up": ("chip", "nodes", "stack", "laptop", "phone"),
    "explode": ("photo", "chip", "stack", "nodes", "laptop"),
    "assemble": ("photo", "chip", "stack", "nodes", "laptop"),
    # Fading a 3D object would flatten it (see Animate.tsx), so only flat parts dim.
    "dim": ("headline", "terminal", "pill", "icon", "counter", "chart", "beam", "image"),
}

DEFAULT_DUR: dict[str, float] = {
    **{m: 0.45 for m in ENTRANCES}, "assemble": 0.8, "type": 1.0, "draw": 0.9,
    "explode": 0.7, "orbit": 1.6, "tilt": 0.6, "lift": 0.5, "glow": 0.5, "count": 1.2,
    "highlight": 0.35, "light-up": 1.0, "connect": 0.8, "dim": 0.35, "exit": 0.3,
    **{m: 0.35 for m in BEATS_MOVES}, "tick": 0.22, "spark": 0.3,
}

MOTION_SCHEMA: dict[str, Any] = {
    "type": "object",
    "required": ["scenes"],
    "properties": {
        "title": {"type": "string"},
        "theme": {"type": "string", "enum": list(THEMES),
                  "description": "space: dark sky, grid and planets; paper: off-white board; "
                                 "dark: near-black with a faint grid"},
        "scenes": {
            "type": "array",
            "description": "In order. Scene N starts at word `first` and runs until the next "
                           "scene's first word; together they cover every word",
            "items": {
                "type": "object",
                "required": ["beat", "first", "components", "actions"],
                "properties": {
                    "beat": {"type": "string", "enum": list(BEATS)},
                    "first": {"type": "integer", "description": "Index of the scene's first word"},
                    "camera": {"type": "string", "enum": list(CAMERAS)},
                    "components": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "required": ["id", "kind"],
                            "properties": {
                                "id": {"type": "string"},
                                "kind": {"type": "string", "enum": list(KINDS)},
                                "x": {"type": "number", "description": "Centre, 0-1 of width"},
                                "y": {"type": "number", "description": "Centre, 0-1 of height"},
                                "w": {"type": "number", "description": "Width, 0-1 of frame width"},
                                "z": {"type": "number", "description": "Depth in px, + is nearer"},
                                "rx": {"type": "number", "description": "Tilt back, degrees (3D kinds)"},
                                "rz": {"type": "number", "description": "Turn, degrees"},
                                "text": {"type": "string",
                                         "description": "headline: [bracket] words get a box; terminal: "
                                                        "the line typed; pill/icon: the label/glyph"},
                                "highlight": {"type": "string",
                                              "description": "terminal: the word drawn on a coloured box"},
                                "value": {"type": "number", "description": "counter: the end value"},
                                "prefix": {"type": "string"}, "suffix": {"type": "string"},
                                "src": {"type": "string", "description": "photo/image: file from the asset list"},
                                "layers": {"type": "array", "items": {"type": "string"},
                                           "description": "photo/stack: labels (stack) or extra image "
                                                          "files (photo) that explode apart"},
                                "items": {"type": "array", "items": {"type": "string"},
                                          "description": "nodes: one label per node"},
                                "to": {"type": "string", "description": "beam/nodes: id it points at"},
                                "from": {"type": "string", "description": "beam: id it starts from"},
                                "screen": {"type": "string", "description": "laptop/phone: chart, text or a "
                                                                            "component id to show"},
                                "cores": {"type": "integer", "description": "chip: cores drawn (4-64)"},
                                "label": {"type": "string"},
                            },
                        },
                    },
                    "actions": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "required": ["word", "target", "move"],
                            "properties": {
                                "word": {"type": "integer", "description": "Starts on this word"},
                                "offset": {"type": "number", "description": "Seconds after the word starts"},
                                "target": {"type": "string"},
                                "move": {"type": "string", "enum": list(MOVES)},
                                "dur": {"type": "number"},
                                "then": {
                                    "type": "object",
                                    "description": "The answer that makes this a key animation: another "
                                                   "component reacts when this move lands",
                                    "required": ["target", "move"],
                                    "properties": {"target": {"type": "string"},
                                                   "move": {"type": "string", "enum": list(MOVES)},
                                                   "dur": {"type": "number"},
                                                   "result": {"type": "string",
                                                              "description": "What the viewer reads, e.g. "
                                                                             "'6,144 cores'"}},
                                },
                            },
                        },
                    },
                },
            },
        },
    },
}


class MotionError(ValueError):
    """The spec cannot be built. Says what is wrong."""


# ---------------------------------------------------------------------------
# words
# ---------------------------------------------------------------------------

@dataclass
class Word:
    text: str
    start: float
    end: float


def words_from_script(script: str, *, rate: float = WORDS_PER_SECOND) -> list[Word]:
    """Time a script with no recording: an even pace, with breaths at punctuation."""
    words: list[Word] = []
    t = 0.0
    step = 1.0 / rate
    for token in script.split():
        dur = step * max(0.6, min(1.8, len(token) / 5))
        words.append(Word(token, round(t, 3), round(t + dur * 0.9, 3)))
        t += dur + (0.25 if token.endswith((".", "?", "!", ":")) else 0.08 if token.endswith(",") else 0)
    return words


def words_from_edl(edl, start: float, end: float) -> list[Word]:
    """The edit's caption words between two output times, on a clock that starts at 0."""
    out = []
    for w in edl.captions.words:
        if w.start >= start - 1e-6 and w.start < end:
            out.append(Word(w.text, round(w.start - start, 3), round(min(w.end, end) - start, 3)))
    return out


def numbered(words: list[Word]) -> str:
    """The words as the motion designer reads them: index, time, word."""
    return "\n".join(f"{i:>3} {w.start:6.2f}s  {w.text}" for i, w in enumerate(words))


# ---------------------------------------------------------------------------
# building
# ---------------------------------------------------------------------------

@dataclass
class Scene:
    beat: str
    first: int
    last: int
    start: float
    end: float
    camera: str
    components: list[dict]
    actions: list[dict]          # resolved: start/dur seconds, chain ids
    three_d: bool = False
    parts: int = 0

    @property
    def dur(self) -> float:
        return round(self.end - self.start, 3)


@dataclass
class Motion:
    title: str
    theme: str
    words: list[Word]
    scenes: list[Scene]
    duration: float
    notes: list[str] = field(default_factory=list)


def _parts(comp: dict) -> int:
    kind = comp["kind"]
    if kind == "nodes":
        n = len(comp.get("items") or []) or 6
        return n * (2 if comp.get("to") else 1)
    if kind == "stack":
        return max(1, len(comp.get("layers") or [])) or 3
    if kind == "photo":
        return 1 + len(comp.get("layers") or [])
    return KINDS[kind]["parts"]


def _resolve_path(raw: str, base: Path | None) -> str:
    p = Path(raw).expanduser()
    if not p.is_absolute() and base is not None:
        p = base / p
    return str(p.resolve())


#: Headlines are drawn this size (Remotion: fontSize = 0.115 x their width),
#: centred on their y, and wrap; the margin keeps a wrapped one on screen.
HEADLINE_SIZE = 0.115
HEADLINE_W = 0.9
FRAME_MARGIN = 0.07   # room for the camera: a push scales the stage past the frame edge


def headline_height(c: dict, *, width: int = WIDTH, height: int = HEIGHT) -> float:
    """How tall a headline draws, 0-1 of frame height, from how its words wrap."""
    w_px = float(c.get("w") or HEADLINE_W) * width
    size = HEADLINE_SIZE * w_px
    lines, used = 1, 0.0
    for token in str(c.get("text") or "").split():
        word = (len(token.strip("[]")) * 0.68 + 0.24) * size   # heavy caps, plus the word gap
        if used and used + word > w_px:
            lines, used = lines + 1, 0.0
        used += word
    return lines * 1.08 * size / height


def _keep_in_frame(c: dict) -> str | None:
    """Move a headline that would wrap off the top or bottom back inside the frame."""
    half = headline_height(c) / 2
    y = float(c.get("y", 0.5))
    lo, hi = FRAME_MARGIN + half, 1 - FRAME_MARGIN - half
    fixed = min(max(y, lo), hi)
    if abs(fixed - y) > 1e-3:
        c["y"] = round(fixed, 3)
        return f"headline {c.get('id')!r} moved from y {y:.2f} to {fixed:.2f} so it stays on screen"
    return None


def build(spec: dict, words: list[Word], *, base: Path | None = None, tail: float = 0.5) -> Motion:
    """Resolve a spec against timed words. Raises :class:`MotionError` on a broken spec."""
    if not words:
        raise MotionError("no words to animate: give a script or a span of the edit with captions")
    theme = spec.get("theme", "space")
    if theme not in THEMES:
        raise MotionError(f"unknown theme {theme!r}; use one of {', '.join(THEMES)}")
    raw_scenes = sorted(spec.get("scenes") or [], key=lambda s: int(s.get("first", 0)))
    if not raw_scenes:
        raise MotionError("the spec has no scenes")
    notes: list[str] = []
    if int(raw_scenes[0].get("first", 0)) != 0:
        notes.append("first scene moved to start on word 0")
        raw_scenes[0] = {**raw_scenes[0], "first": 0}
    total = round(words[-1].end + tail, 3)

    scenes: list[Scene] = []
    for i, raw in enumerate(raw_scenes):
        first = int(raw["first"])
        last = int(raw_scenes[i + 1]["first"]) - 1 if i + 1 < len(raw_scenes) else len(words) - 1
        if not 0 <= first <= last < len(words):
            raise MotionError(f"scene {i + 1} covers words {first}-{last}, outside 0-{len(words) - 1} "
                              "or empty: scenes must start on increasing word indices")
        start = 0.0 if i == 0 else words[first].start
        end = words[last + 1].start if last + 1 < len(words) else total
        beat = raw.get("beat", "point")
        if beat not in BEATS:
            raise MotionError(f"scene {i + 1}: unknown beat {beat!r}")
        camera = raw.get("camera", "push")
        if camera not in CAMERAS:
            raise MotionError(f"scene {i + 1}: unknown camera {camera!r}")

        comps = []
        ids: dict[str, dict] = {}
        for c in raw.get("components") or []:
            c = copy.deepcopy(c)
            if c.get("kind") not in KINDS:
                raise MotionError(f"scene {i + 1}: component {c.get('id')!r} has unknown kind {c.get('kind')!r}")
            cid = str(c.get("id") or "")
            if not cid or cid in ids:
                raise MotionError(f"scene {i + 1}: component ids must be present and unique ({cid!r})")
            if c["kind"] == "photo":
                if not c.get("src"):
                    raise MotionError(f"scene {i + 1}: photo {cid!r} needs a src image")
                c["src"] = _resolve_path(c["src"], base)
                c["layers"] = [_resolve_path(x, base) for x in c.get("layers") or []]
                for path in [c["src"], *c["layers"]]:
                    if not Path(path).exists():
                        raise MotionError(f"scene {i + 1}: photo {cid!r} image not found: {path}")
            if c["kind"] == "image":
                if not c.get("src"):
                    raise MotionError(f"scene {i + 1}: image {cid!r} needs a src")
                c["src"] = _resolve_path(c["src"], base)
                if not Path(c["src"]).exists():
                    raise MotionError(f"scene {i + 1}: image {cid!r} not found: {c['src']}")
            if c["kind"] == "headline":
                moved = _keep_in_frame(c)
                if moved:
                    notes.append(f"scene {i + 1}: {moved}")
            ids[cid] = c
            comps.append(c)
        for c in comps:
            for ref in ("to", "from"):
                if c.get(ref) and c["kind"] in ("beam", "nodes") and c[ref] not in ids:
                    raise MotionError(f"scene {i + 1}: {c['id']!r} points {ref} {c[ref]!r}, "
                                      "which is not in the scene")
        if not comps:
            raise MotionError(f"scene {i + 1} has no components")

        def resolve(a: dict, t0: float, chain: int | None) -> dict:
            target = a.get("target")
            if target not in ids:
                raise MotionError(f"scene {i + 1}: action targets {target!r}, which is not in the scene")
            move = a.get("move")
            if move not in MOVES:
                raise MotionError(f"scene {i + 1}: unknown move {move!r}")
            kind = ids[target]["kind"]
            if move in ONLY_ON and kind not in ONLY_ON[move]:
                raise MotionError(f"scene {i + 1}: {move!r} does not apply to a {kind} "
                                  f"(only {', '.join(ONLY_ON[move])})")
            dur = float(a.get("dur") or DEFAULT_DUR[move])
            return {"target": target, "move": move, "start": round(t0, 3),
                    "dur": round(max(0.1, dur), 3), "chain": chain,
                    "result": str(a.get("result", ""))}

        actions: list[dict] = []
        for n, a in enumerate(raw.get("actions") or []):
            w = int(a.get("word", first))
            if not first <= w <= last:
                notes.append(f"scene {i + 1}: an action on word {w} is outside the scene "
                             f"({first}-{last}); moved to word {min(max(w, first), last)}")
                w = min(max(w, first), last)
            t0 = (start if w == first else words[w].start) + float(a.get("offset", 0.0))
            then = a.get("then")
            head = resolve(a, t0, n if then else None)
            actions.append(head)
            if then:
                if then.get("target") == a.get("target"):
                    raise MotionError(f"scene {i + 1}: a key animation's answer must come from a "
                                      f"different component (both are {a.get('target')!r})")
                actions.append(resolve(then, head["start"] + head["dur"] * 0.8, n) | {"answer": True})
        for a in actions:
            if a["start"] + a["dur"] > end + 0.5:
                a["dur"] = round(max(0.1, end + 0.5 - a["start"]), 3)

        scene = Scene(beat=beat, first=first, last=last, start=round(start, 3), end=round(end, 3),
                      camera=camera, components=comps, actions=actions)
        scene.three_d = any(KINDS[c["kind"]]["three_d"] for c in comps)
        scene.parts = sum(_parts(c) for c in comps)
        _add_micro(scene, words)
        scenes.append(scene)

    return Motion(title=str(spec.get("title", "")), theme=theme, words=words, scenes=scenes,
                  duration=total, notes=notes)


def _add_micro(scene: Scene, words: list[Word]) -> None:
    """Two small actions on every word: a tick on what the voice is about, a spark elsewhere."""
    comps = [c["id"] for c in scene.components]
    authored = sorted((a for a in scene.actions if not a.get("micro")), key=lambda a: a["start"])
    for k, idx in enumerate(range(scene.first, scene.last + 1)):
        w = words[idx]
        t = scene.start if idx == scene.first else w.start
        focus = comps[0]
        for a in authored:
            if a["start"] <= t + 0.05:
                focus = a["target"]
        other = comps[(k + 1) % len(comps)] if len(comps) > 1 else focus
        if other == focus and len(comps) > 1:
            other = comps[(k + 2) % len(comps)]
        scene.actions.append({"target": focus, "move": "tick", "start": round(t, 3),
                              "dur": DEFAULT_DUR["tick"], "chain": None, "micro": True, "result": ""})
        scene.actions.append({"target": other, "move": "spark", "start": round(t + 0.06, 3),
                              "dur": DEFAULT_DUR["spark"], "chain": None, "micro": True, "result": ""})


# ---------------------------------------------------------------------------
# the budget
# ---------------------------------------------------------------------------

@dataclass
class SceneCheck:
    index: int
    beat: str
    dur: float
    keys: int
    keys_needed: int
    moves: int
    moves_needed: int
    repeats: list[str]
    per_word_min: int
    per_word_avg: float
    parts: int
    three_d: bool

    @property
    def problems(self) -> list[str]:
        out = []
        if self.keys < self.keys_needed:
            out.append(f"{self.keys} key animations, needs {self.keys_needed} "
                       f"({KEY_MIN}+ and one per {KEY_EVERY}s)")
        if self.moves < self.moves_needed:
            out.append(f"{self.moves} kinds of move, needs {self.moves_needed} "
                       f"({MOVES_MIN}+ and one per {MOVE_EVERY}s)")
        if self.repeats:
            out.append("same move twice on one component: " + ", ".join(self.repeats))
        if self.per_word_min < ACTIONS_PER_WORD_MIN:
            out.append(f"a word with only {self.per_word_min} action(s), needs {ACTIONS_PER_WORD_MIN}+")
        if self.per_word_avg < ACTIONS_PER_WORD_AVG:
            out.append(f"{self.per_word_avg:.1f} actions per word, needs {ACTIONS_PER_WORD_AVG} on average")
        if self.parts < PARTS_MIN:
            out.append(f"{self.parts} components, needs {PARTS_MIN}+ working together")
        if self.dur > SCENE_MAX:
            out.append(f"{self.dur:.1f}s long: split the beat (scenes run 3-9 s)")
        return out


@dataclass
class Report:
    scenes: list[SceneCheck]
    share_3d: float
    duration: float

    @property
    def problems(self) -> list[str]:
        out = [f"scene {s.index} ({s.beat}): {p}" for s in self.scenes for p in s.problems]
        if self.share_3d < SHARE_3D:
            out.append(f"only {self.share_3d:.0%} of the video is real 3D, needs {SHARE_3D:.0%}+ "
                       "(photo, chip, laptop, phone, stack or nodes)")
        return out

    @property
    def ok(self) -> bool:
        return not self.problems

    def table(self) -> str:
        """The reference's table, filled in."""
        rows = ["| # | beat | s | key anims | kinds of move | actions/word (min, avg) | components | 3D |",
                "|---|---|---|---|---|---|---|---|"]
        for s in self.scenes:
            rows.append(f"| {s.index} | {s.beat} | {s.dur:.1f} | {s.keys}/{s.keys_needed} | "
                        f"{s.moves}/{s.moves_needed} | {s.per_word_min}, {s.per_word_avg:.1f} | "
                        f"{s.parts}/{PARTS_MIN} | {'yes' if s.three_d else 'no'} |")
        rows.append(f"\nReal 3D: {self.share_3d:.0%} of {self.duration:.1f}s (needs {SHARE_3D:.0%}+)")
        return "\n".join(rows)


def check(motion: Motion) -> Report:
    checks = []
    three_d_time = 0.0
    for n, sc in enumerate(motion.scenes, 1):
        authored = [a for a in sc.actions if not a.get("micro")]
        keys = len({a["chain"] for a in authored if a.get("chain") is not None})
        kinds = {a["move"] for a in authored if a["move"] != "exit"}
        seen: dict[tuple[str, str], int] = {}
        for a in authored:
            if a["move"] in BEATS_MOVES:
                continue      # a beat is meant to recur; holds and entrances are not
            seen[(a["target"], a["move"])] = seen.get((a["target"], a["move"]), 0) + 1
        repeats = sorted(f"{m} on {t}" for (t, m), c in seen.items() if c > 1)
        counts = []
        for idx in range(sc.first, sc.last + 1):
            w0 = sc.start if idx == sc.first else motion.words[idx].start
            w1 = motion.words[idx + 1].start if idx + 1 < len(motion.words) else sc.end
            if idx == sc.last:
                w1 = sc.end
            counts.append(sum(1 for a in sc.actions if w0 - 1e-6 <= a["start"] < w1 - 1e-6))
        checks.append(SceneCheck(
            index=n, beat=sc.beat, dur=sc.dur, keys=keys,
            keys_needed=max(KEY_MIN, math.ceil(sc.dur / KEY_EVERY - 1e-9)),
            moves=len(kinds), moves_needed=max(MOVES_MIN, math.ceil(sc.dur / MOVE_EVERY - 1e-9)),
            repeats=repeats, per_word_min=min(counts) if counts else 0,
            per_word_avg=sum(counts) / len(counts) if counts else 0.0,
            parts=sc.parts, three_d=sc.three_d))
        if sc.three_d:
            three_d_time += sc.dur
    return Report(scenes=checks, share_3d=three_d_time / motion.duration if motion.duration else 0.0,
                  duration=motion.duration)


def breakdown(motion: Motion, report: Report | None = None) -> str:
    """Script -> scenes, as the reference's board shows it, plus the budget."""
    report = report or check(motion)
    lines = [f"# Script -> Scenes{': ' + motion.title if motion.title else ''}", ""]
    for n, sc in enumerate(motion.scenes, 1):
        text = " ".join(w.text for w in motion.words[sc.first:sc.last + 1])
        lines.append(f"{n:02d} {sc.beat.upper()} ({sc.dur:.1f}s, camera {sc.camera}"
                     f"{', 3D' if sc.three_d else ''}): {text}")
        for a in sorted((a for a in sc.actions if not a.get("micro")), key=lambda a: a["start"]):
            arrow = "    -> " if a.get("answer") else "  "
            result = f"  [{a['result']}]" if a.get("result") else ""
            lines.append(f"{arrow}{a['start']:5.2f}s {a['move']} {a['target']}{result}")
    lines += ["", "## Density", "", report.table()]
    if report.problems:
        lines += ["", "## Below the budget", ""] + [f"- {p}" for p in report.problems]
    if motion.notes:
        lines += ["", "## Adjusted", ""] + [f"- {n}" for n in motion.notes]
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------------------
# props for the Remotion composition
# ---------------------------------------------------------------------------

def _f(seconds: float, fps: int) -> int:
    return int(round(seconds * fps))


def props(motion: Motion, *, assets: dict[str, str], accent: str = "#FF6B2C",
          fps: int = FPS, width: int = WIDTH, height: int = HEIGHT) -> dict:
    """Everything resolved to frames. ``assets`` maps image paths to staged names."""
    scenes = []
    for sc in motion.scenes:
        s0 = _f(sc.start, fps)
        comps = []
        for c in sc.components:
            c = dict(c)
            if c.get("src"):
                c["src"] = assets[c["src"]]
            if c["kind"] == "photo":
                c["layers"] = [assets[x] for x in c.get("layers") or []]
            comps.append(c)
        actions = [{"target": a["target"], "move": a["move"],
                    "from": _f(a["start"], fps) - s0, "duration": max(2, _f(a["dur"], fps)),
                    "result": a.get("result", "")}
                   for a in sorted(sc.actions, key=lambda a: a["start"])]
        scenes.append({"beat": sc.beat, "from": s0, "duration": max(1, _f(sc.end, fps) - s0),
                       "camera": sc.camera, "components": comps, "actions": actions,
                       "words": [{"text": w.text, "from": _f(w.start, fps) - s0}
                                 for w in motion.words[sc.first:sc.last + 1]]})
    return {"fps": fps, "width": width, "height": height,
            "durationInFrames": max(1, _f(motion.duration, fps)),
            "theme": motion.theme, "accent": accent, "scenes": scenes}


def image_paths(motion: Motion) -> list[str]:
    out: list[str] = []
    for sc in motion.scenes:
        for c in sc.components:
            for p in [c.get("src"), *(c.get("layers") or [] if c["kind"] == "photo" else [])]:
                if p and p not in out:
                    out.append(p)
    return out


def request(words: list[Word], *, photos: list[str], topic: str = "", place: str = "") -> str:
    """What the motion designer is asked."""
    dur = words[-1].end if words else 0.0
    photo_lines = "\n".join(f"- {p}" for p in photos) or "- (none: draw objects procedurally)"
    where = {"card": "It plays in a floating card beside the speaker's head, so keep text big.",
             "full": "It plays full screen over the speaker."}.get(place, "")
    return (
        f"Animate these {len(words)} words ({dur:.1f}s) as an explainer, scene by scene.\n"
        + (f"Topic: {topic}\n" if topic else "") + (where + "\n" if where else "")
        + f"\n## Photos you may build objects from\n\n{photo_lines}\n"
        + f"\n## The words (index, time, word)\n\n{numbered(words)}\n"
    )


def load_spec(text: str) -> dict:
    """A spec from JSON text, tolerating a fenced block around it."""
    text = text.strip()
    fenced = re.search(r"```(?:json)?\s*(\{.*\})\s*```", text, re.S)
    if fenced:
        text = fenced.group(1)
    try:
        return json.loads(text)
    except json.JSONDecodeError as exc:
        raise MotionError(f"the spec is not valid JSON: {exc}") from exc


# ---------------------------------------------------------------------------
# rendering, and putting the result into an edit
# ---------------------------------------------------------------------------

def render_cmd(project: Path, props_path: Path, public: Path, out: Path, *,
               browser: Path | None, concurrency: int = 2, draft: bool = False) -> list[str]:
    cmd = ["npx", "--no-install", "remotion", "render", "src/index.ts", "Animate", str(out),
           f"--props={props_path}", f"--public-dir={public}", f"--concurrency={max(1, concurrency)}",
           "--codec=h264", f"--crf={26 if draft else 17}", "--muted", "--overwrite", "--log=error"]
    if browser is not None:
        cmd.append(f"--browser-executable={browser}")
    return cmd


def render(motion: Motion, out: Path, *, accent: str = "#FF6B2C", draft: bool = False,
           concurrency: int = 2) -> Path:
    """Draw the explainer to ``out`` (H.264, silent: the voice is the edit's)."""
    import shutil
    import subprocess
    import tempfile

    from .render import remotion_renderer as rm

    ok, why = rm.available()
    if not ok:
        raise MotionError(f"explainers are drawn with Remotion, which is not ready: {why}")
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="reelforge-animate-") as tmp:
        job = Path(tmp)
        public = job / "public"
        public.mkdir()
        assets: dict[str, str] = {}
        for i, path in enumerate(image_paths(motion)):
            name = f"img-{i}{Path(path).suffix.lower() or '.png'}"
            shutil.copyfile(path, public / name)
            assets[path] = name
        props_path = job / "props.json"
        props_path.write_text(json.dumps(props(motion, assets=assets, accent=accent)), encoding="utf-8")
        result = subprocess.run(render_cmd(rm.project_dir(), props_path, public, out,
                                           browser=rm.find_browser(), concurrency=concurrency,
                                           draft=draft),
                                cwd=rm.project_dir(), capture_output=True, text=True)
        if result.returncode != 0 or not out.exists():
            raise MotionError("Remotion failed to draw the explainer:\n"
                              + (result.stderr or result.stdout)[-1500:])
    return out


PLACES = ("card", "full")


def place(edl, video: Path, at: float, dur: float, how: str = "card", *,
          anchor: str = "tr", width: float = 0.46):
    """Return a copy of ``edl`` with the explainer in it.

    *card*: floating beside the speaker's head, the voice carrying on under it
    -- how the reference shows its clips. *full*: over the whole frame, as
    b-roll.
    """
    from .edl import BRollSlot, Overlay

    if how not in PLACES:
        raise MotionError(f"place it as one of {', '.join(PLACES)}, not {how!r}")
    out = copy.deepcopy(edl)
    end = min(at + dur, out.duration)
    if end - at < 0.3:
        raise MotionError(f"no room for the explainer at {at:.2f}s in a {out.duration:.2f}s edit")
    if how == "card":
        out.overlays.append(Overlay(type="remotion", comp="card", at=round(at, 3),
                                    dur=round(end - at, 3), asset=str(Path(video).resolve()),
                                    anchor=anchor, props={"width": width}))
    else:
        out.broll.append(BRollSlot(start=round(at, 3), dur=round(end - at, 3),
                                   prompt="animated explainer", source=str(Path(video).resolve())))
    return out
