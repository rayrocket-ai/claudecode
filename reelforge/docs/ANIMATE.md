# Animated explainers

`reelforge animate` turns words into scenes of moving parts: a chip whose
cores light up as the voice says "6,144 cores", a laptop whose revenue line
draws itself, a grid of agents beaming into one machine, a counter running to
$1,000,000. It is the ability reference 4 sells (see
[REFERENCE-FORMATS.md](REFERENCE-FORMATS.md)), built the ReelForge way:
the motion-designer agent decides, Python checks, and Remotion draws.

```bash
# from a script (timed at ~3.4 words a second; the render is silent)
reelforge animate --script @script.txt --photos board.jpg chip.jpg --render

# from a span of an edit, timed to the speaker's own words, dropped in as a card
reelforge animate --edl reel.edl.json --from 4.5 --to 19 --place card
reelforge render reel-animated.edl.json

# with a spec you wrote or edited: check it, then render
reelforge animate --script @script.txt --spec mine.json          # prints the budget
reelforge animate --script @script.txt --spec mine.json --render
```

Outputs, beside the edit (or in `--outdir`):

| file | what |
|---|---|
| `<name>-animate.json` | the motion spec |
| `<name>-animate.md` | Script → Scenes: each beat, each move on its time, and the budget table |
| `<name>-animate.mp4` | the render, 1080×1920, silent (the voice is the edit's) |
| `<name>-animated.edl.json` | with `--place`: the edit with the explainer in it |

## How it works

1. **Words.** From the edit's captions (already in output seconds), or from a
   script paced at an even rate with a breath at each full stop.
2. **Scenes.** The agent splits the words into beats — hook, problem, shift,
   proof, point, CTA — each 3–9 s, starting where a new idea starts.
3. **Components and moves.** Each scene places parts (headline, terminal,
   pill, icon, counter, chart, beam, image, photo, chip, laptop, phone,
   stack, nodes) and times moves on words. A move with a `then` is a *key
   animation*: one part acts, another answers, and a `result` label says what
   the viewer should read.
4. **Two reactions on every word, added in code.** A *tick* on the part the
   voice is about and a *spark* on another, so nothing sits still while
   someone is talking. This is how "2+ actions on every word" is guaranteed
   instead of hoped for.
5. **The budget.** `animate.check` scores every scene against reference 4's
   table. Below it, the CLI sends the problems back to the agent once, and
   refuses to render (unless you pass `--force`).
6. **Drawing.** The `Animate` composition (`remotion/src/animate/`). Scenes
   overlap by six frames, and each has a camera move (push, pull, orbit, pan,
   tilt, rise). 3D objects are CSS boxes with six faces, so layers really
   separate when something explodes. 3D objects are never given a filter
   or partial opacity, because either one flattens them into one plane.

## Moves

| kind | moves |
|---|---|
| entrances (hidden until one plays) | pop, rise, drop, slide-left, slide-right, flip, unfold, zoom-in, spin-in, assemble, type, draw |
| holds (change and keep) | explode, orbit, tilt, lift, glow, count, highlight, light-up, connect, dim, exit |
| beats (play and return) | pulse, shake, wobble, bounce, shine |

Some moves only apply to some kinds (`animate.ONLY_ON`):

- type and highlight: text
- count: counters
- draw: charts and beams
- light-up, explode and assemble: the composite objects
- dim: flat parts only

## Real objects

Pass photos with `--photos`. The agent builds a named physical thing as a
`photo` component, so the viewer recognises the real part. A photo is the face
of a slab with thickness. Its `layers` (more photos) float apart above it on
`explode` and come back on `assemble`.

Without a photo, the agent uses the procedural chip, laptop, phone or stack,
labelled honestly. It never presents a generic chip as a specific product.
