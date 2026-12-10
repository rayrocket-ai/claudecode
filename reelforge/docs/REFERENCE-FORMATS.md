# Reference formats

Reference reels were studied frame by frame and transcribed. The first two
are short-form lead magnets: show the thing, then "comment KEYWORD" to get it
by DM. Reference 4 (below) is a talking head with cards, and it sells
animated explainers. This
page records what they do and how ReelForge reproduces each part, so the
next reference can be compared against the same list.

## Shared shape

| | Reference 1, "write this → get this" | Reference 2, carousel skill explainer |
|---|---|---|
| Length | ~19 s (12 s of panels, 3 s end card, 4 s outro) | ~50 s |
| Layout | split: panel on top, speaker below | split: panel on top, speaker below |
| Top panel | a chat prompt types, then the result appears beside it | one wide diagram, the camera panning and pushing in across it |
| Panel changes | a new prompt → result pair every ~2 s; the pill flips every ~1 s | every 2–3 s (the pan moves on, or a new zoom) |
| Captions | none on the speaker; the seam pill carries the message | white text on a black bar sitting on the seam, 2–4 words |
| Silence | n/a (music-led) | **0 %**: every breath cut |
| Loudness | −13 LUFS | −14 LUFS |
| Ending | "Comment Edit" card, speaker live in a phone frame with captions, then a ~4 s dim Instagram outro | "Comment Carrusel" over the diagram's last node |

The script is the same in both. The hook promises the result ("with this
skill we publish 100+ carousels a month"). Three or more beats then show
how it works. The close names the keyword and what commenters get ("comment
CARRUSEL and I'll send you the same skill").

## How ReelForge does each part

| Part | Where | Notes |
|---|---|---|
| Split layout | `EDL.layout` (`kind: split`, `ratio`) | The speaker's crop is recomputed for the lower region's shape, so the face is framed rather than squashed. Remotion only: the ffmpeg engine warns and renders full frame. |
| Prompt → result panel | `TopClip(kind="prompt")` | Typing finishes at 85 % of the reveal point. The result springs in. The pill flips WRITE THIS → TO GET THIS. |
| Diagram pan | `TopClip(kind="image", pan_from, pan_to)` | `[x, y, zoom]`, eased in-out. Explainers drift left to right by default. |
| Seam captions | caption style `seam` | Centred on the split line, white on a full-width black bar. |
| End card | `EDL.end_card` | Keyword in the brand accent, subtitle pill, speaker kept live in a muted phone frame with its captions, then the outro with the handle (default 1 s; the reference holds ~4 s, so set `outro` for a slower close). |
| Loudness | `post.SOCIAL_LOUDNESS` = −14 | Applied by `reelforge post` for split formats and end cards. |
| Breath-tight cutting | the playbook's silence rules | Reference 2's 0 % silence is a pacing target for talking-head reels. `reelforge study` measures it. |

The cut detector under-counts cuts in split-screen references, because only
the top half changes. Count panel changes by eye or from the top half.

## Making one

```bash
reelforge edit take.mov --count 1          # cut the reel
reelforge post ~/reelforge/outbox/take-1.edl.json \
    --assets result.mp4 diagram.png --keyword EDIT --render
```

Or in Claude Code: `/edit take.mov`, then `/post <edl> <assets…>`.

## The ability Reference 2 sells: carousels

The carousel skill it describes takes three inputs (the audience's problem,
the context, and a carousel idea that already worked) or a reel that already
performed, and returns the design, hook, body and call to action ready to
post. ReelForge's version is `reelforge carousel` / `/carousel` with the
carousel-writer agent. It writes the copy, then Remotion draws 1080×1350
slides in the brand from `~/reelforge/memory/brand.json`. Several variants
per run, each a different angle, is what turns one idea into a month of
posts.

## Reference 4: talking head with cards, and the explainer clips it sells

An 87 s vertical reel, transcribed and read frame by frame. The speaker
explains how his agent makes animated explainer clips, with those clips
floating beside his head as proof. It ends on a phone filming a laptop that
plays them, then the platform's outro.

| Part | What it does | ReelForge |
|---|---|---|
| Hook title | 0–5 s: two lines in white boxes, black sans, the payoff words in red ("How to get your agent / to *make you videos* like this:"). No captions under it. | `post` format `cards`, `title` (graphic `title`). Captions step aside while it is up. |
| Floating cards | Portrait clips about 42 % of the width, top-right beside the head, changing every 2–3 s while the hook talks. A diagram (the script → scenes board) and a table appear the same way. | `cards`: graphic `card`, image or video, `anchor`, `width`. One at a time. |
| Section header | Pinned near the top for a whole point (~8–20 s): a question in white boxes and the answer on a yellow box ("The most valuable way you can all use AI agents:" / "generating organic attention"). | `headers` (graphic `header`). It ends where the call to action begins. |
| Captions | Small condensed capitals, 2–3 words on a dark plate, low-centre, the spoken word in yellow. | Caption style `chip` (Bebas Neue, ships with the Remotion project). |
| Logo tag | When a tool is named ("GSAP"): its name, heavy italic, on a black plate, top-left, ~2 s. | `tags` (graphic `tag`). Drops below a header that is up. |
| Proof | A phone filming the laptop screen playing the clips, captions continuing. | Shoot it, then use it as b-roll (`EDL.broll`). |
| Call to action | Stacked boxes top-left: "skill folder in / AI FOR SAVAGES" in yellow, then "LINK IN BIO" in green. | `cta` (graphic `cta`). Use it instead of an end card when the offer is in the bio. |

### The ability it sells: animated explainers

His recipe has four steps, and ReelForge implements each one
(`reelforge animate`, `/animate`, the `motion-designer` agent; see
[ANIMATE.md](ANIMATE.md)):

1. **Script → scenes.** The script is broken into beats (hook, problem,
   shift, proof, CTA) of 3–9 s. His board shows five beats for 30 s.
2. **A density budget.** His table, which `core/animate.py` checks:

   | What | Required | Per second |
   |---|---|---|
   | Key animations (one component acts → another answers → a readable result) | 3+ per scene, 1 per 0.75 s | ~1.3 |
   | Different kinds of move (never the same one twice in a scene) | 4+ per scene, 1 per 0.6 s | ~1.7 |
   | Actions on every word | 2+ per word, 2.5 on average | ~8–10 |
   | Components working together | 12+ per scene | — |
   | Scenes with real 3D | at least half the video | — |

3. **Real 3D from real photos.** Find what is being talked about, find a
   real photo of it, model the object from the photo, "so your agent's not
   just guessing". ReelForge builds the photo into a 3D slab that tilts,
   lifts and explodes into layers. With no photo, it draws a chip, laptop,
   phone or layer stack procedurally.
4. **An animation engine.** He names GSAP. ReelForge uses Remotion, which
   computes every frame directly from the time, so a render is repeatable.
   GSAP's eases (power, expo, back, elastic, bounce) are in `ease.ts`.
