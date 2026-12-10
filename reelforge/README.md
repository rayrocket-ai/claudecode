# ReelForge

A self-hosted agentic video editor. Give it long-form footage; get back ranked
vertical reels and finished YouTube episodes — trimmed, de-duplicated, captioned,
zoomed, and scored, with every editorial decision written down where you can
argue with it.

Runs on your own server. Your footage never leaves it.

## The idea

**The EDL is the product; the MP4 is a build artifact.**

Every editorial decision — each cut, zoom, caption, emoji, transition — is
written to a reviewable, diffable JSON edit decision list. Rendering is a pure
function of `(source, EDL)`.

That one choice buys four things:

- **Edits you can argue with.** "Why did you cut there?" has an answer in the file.
- **Reproducible renders.** Same EDL, same bytes out. Re-render at any resolution.
- **Tests without ffmpeg.** Editorial logic is validated against golden EDLs in CI.
- **Something to learn from.** Diffing what the brain proposed against what you
  accepted is the only signal a system can actually improve on.

That last one is why this exists rather than being an install of something else.
See [docs/TOOL-COMPARISON.md](docs/TOOL-COMPARISON.md) for the survey of
OpenMontage, video-use, HyperFrames, Remotion, Higgsfield and Descript, and what
each one is missing.

## Pipeline

```
inbox/ ──watcher──► ingest → analyse ──► BRAIN → EDL → render → QC ──► outbox/
        (automatic, cached)                ▲                     │
                                           └── memory/playbook ◄─┘ ── /reel-feedback
```

The **watcher** pre-warms the slow deterministic half the moment a file lands —
probe, audio extract, transcribe, silence/scene/energy/face analysis — throttled
so it never starves the rest of the box. By the time you SSH in, an hour-long
source is already transcribed and planning is instant.

The **brain** reads a timestamped transcript, a filmstrip contact sheet, and
cheap signal summaries — never raw frames — and emits hook candidates, story
beats, repeated takes, filler spans, emotional peaks, and clip scores.

The **composer** turns those into an EDL under deterministic craft rules
(minimum shot length, breath padding, zoom cadence, safe areas, emoji ceiling)
read from `memory/playbook.md`. That file is the seam where learning enters the
render.

**QC** samples frames either side of every cut and checks for visual jumps,
audio pops, caption overflow, orphaned words, black frames, and loudness drift —
then repairs the EDL and re-renders, up to three attempts.

## Status

| Phase | | |
|---|---|---|
| 0 | Scaffold, tool comparison, `/reel-doctor`, installer | **done** |
| 1 | Hetzner bring-up: watcher, systemd, Syncthing, retention | **done** |
| 2 | Ingest, analyse, WhisperX adapter, content-hash cache | **done** |
| 3 | EDL schema, parallel ffmpeg renderer, ASS captions, emoji | **done** |
| 4 | The brain + `/reels` end to end | **done** |
| 5 | `/vlog` — chapters, b-roll slots, music, metadata, thumbnails | **done** |
| 6 | QC self-eval loop with auto-repair | **done** |
| 7 | Sound effects, ducked music bed, animated overlays (HyperFrames and Remotion both proven) | **done** |
| 8 | `memory/`, `/reel-feedback` — the learning loop | **done** |
| 9b | `/reel-study` — learn cut cadence, pauses, captions, loudness and length from reference videos | **done** |
| 11 | **Remotion render engine** (default; ffmpeg fallback) — `docs/REMOTION.md` | **done** |
| 12 | **Standalone editor agent** — `reelforge edit`, `/edit`, the `video-editor` agent | **done** |
| 9 | MCP server + LibreChat front end — edit from any browser | |
| 10 | Open-Generative-AI adapter — b-roll, intros, thumbnails | |

## Install

```bash
git clone https://github.com/rayrocket-ai/claudecode
cd claudecode/reelforge
./scripts/install.sh          # ffmpeg, faster-whisper, fonts, python env
./scripts/server-setup.sh     # server mode: inbox, systemd, Syncthing, tmux
cp config.example.toml config.toml
```

Then from Claude Code, `/reel-doctor` to verify.

## Edit a video

```bash
reelforge edit video.mp4 --count 3      # vertical reels
reelforge edit video.mp4 --mode vlog    # a YouTube episode
```

One command does the whole job: transcribe, decide what to keep, compose,
render with Remotion, inspect and repair with QC. It calls Claude directly,
so it runs with no interactive session: from cron, the inbox watcher, or a
phone over SSH. Put `ANTHROPIC_API_KEY=...` in `~/.reelforge/env`.

The model's decision is saved as JSON before anything is composed. Read it,
correct it, and replay it with `--decision` without paying for another call.

Inside Claude Code, `/edit video.mp4` hands the same job to the
`video-editor` agent. In that case Claude itself is the brain, so no API key
is needed. Both paths share the editorial prompts in `agents/` and the same
renderer, so they don't drift apart.

See [docs/SERVER-RUNBOOK.md](docs/SERVER-RUNBOOK.md) for the Hetzner setup,
including how to reach it from a phone.

## Turn an edit into a post, and a reel into carousels

```bash
# split screen: "write this → get this" prompts, or a diagram walked by pan/zoom,
# seam captions, and a "Comment KEYWORD" end card
reelforge post reel.edl.json --assets result.mp4 diagram.png --keyword EDIT --render

# Instagram carousels (1080×1350 slides + caption), from a brief or from a reel that worked
reelforge carousel --problem "..." --context @context.md --idea "..." --variants 3
reelforge carousel --from-reel reel.edl.json --keyword CAROUSEL
```

## One camera, edited like several

```bash
reelforge camera reel.edl.json --style multicam --render     # close-ups, hand details, pro moves
reelforge angles export reel-camera.edl.json --count 3        # side/overhead/orbit via your AI video tool
```

The voice runs on unbroken while the picture cuts between shot sizes, each
with its own push, pan, sway or foreground edge. Angles no crop can contain
are exported to a generative video tool and locked back onto the voice. In
Claude Code: `/camera` (the `camera-director` agent). See
[docs/VIRTUAL-CAMERA.md](docs/VIRTUAL-CAMERA.md).

## Talking head with cards, and animated explainers

```bash
# hook title, section headers, floating cards, logo tags, CTA boxes, small chip captions
reelforge post reel.edl.json --spec cards.json --render          # "format": "cards"

# a script (or a span of the edit) becomes scenes of moving 3D parts, timed to the words
reelforge animate --edl reel.edl.json --from 4.5 --to 19 --place card
reelforge render reel-animated.edl.json
```

Every explainer is checked against a density budget measured from a reference
reel: key animations, kinds of move, actions per word, components per scene,
share of real 3D. In Claude Code: `/animate` (the `motion-designer` agent).
See [docs/ANIMATE.md](docs/ANIMATE.md).

In Claude Code, posts and carousels are `/post` (the `post-designer` agent) and `/carousel`
(the `carousel-writer` agent). Colours and the handle come from
`~/reelforge/memory/brand.json`. The formats, measured from reference
reels, are in [docs/REFERENCE-FORMATS.md](docs/REFERENCE-FORMATS.md).

## The studio: a video agent

```bash
reelforge studio clone-voice --sample my-reel.mp4      # once: your voice, via ElevenLabs
reelforge studio run ai-tech                           # topic -> script -> voice -> animation -> reel
reelforge studio run real-estate --topic "What the rate hold means for Barrie buyers"
reelforge studio ready                                 # what is waiting to become a Metricool draft
```

Two series (AI & tech; Ray Homes real estate), each with its own voice brief,
rules, look, hashtags and call to action. Topics come from your list, your own
reels, or the web (cited). Every reel ends as a Metricool **draft** for you to
approve; nothing posts itself. In Claude Code: `/studio <series>` (the
`scriptwriter` and `motion-designer` agents) and `/studio publish`. See
[docs/STUDIO.md](docs/STUDIO.md).

## Design notes worth knowing

**Emoji render as PNG overlays, not ASS glyphs.** libass colour-emoji support
depends on fontconfig in ways that fail silently on headless Linux — which is
exactly what a server is. Rasterising to PNG is deterministic and lets us
animate them.

**Auto-reframe uses per-span crop centres, not per-frame tracking.** Per-frame
face tracking jitters. A median focus point per span, eased between spans, reads
as intentional camera work.

**Segments render in parallel, then concat.** On a CPU-only box this is the
single biggest speed win available, far more than encoder tuning.

**Hardware is detected, never assumed.** `core/hardware.py` picks the whisper
model, compute type, parallelism and encoder. Moving to a GPU box later changes
speed, not code.

**`core/` is a library; every front end is a thin wrapper.** Slash commands, the
MCP server, and the watcher all call the same functions. That is what lets you
drive the same editor from Claude Code over SSH, from a LibreChat browser tab on
your phone, or unattended from the inbox — without three implementations of the
truth.

## Layout

```
commands/    slash commands (/edit, /reels, /vlog, /reel-study, /reel-doctor, /reel-feedback)
             -- linked into Claude Code via the repo's .claude/commands
agents/      subagents: video-editor (the whole job), editor (picks reel moments),
             producer (shapes episodes), critic (QC), post-designer, carousel-writer,
             camera-director, motion-designer, scriptwriter -- linked via .claude/agents
remotion/    the Remotion render engine (React compositions; npm install here)
skills/      ffmpeg recipes, caption styles, platform specs
core/        the engine: ingest, analyse, compose, render, qc, hardware
server/      inbox watcher, systemd units, retention
schema/      edl.schema.json -- the contract
remotion/    premium overlay compositions
memory/      style profile, playbook, decision log -- your taste, persisted
evals/       fixtures and golden EDLs
```
