---
description: Animated explainer — a script (or a span of an edit) becomes scenes of moving 3D parts, timed to the words
argument-hint: <script text | @script.txt | edit.edl.json --from A --to B> [--photos ...] [--place card|full]
allowed-tools: Read, Write, Edit, Glob, Bash(reelforge:*), Bash(python3:*), Bash(ffmpeg:*), Bash(ffprobe:*), Task
---

# Animate $ARGUMENTS

Launch the **motion-designer** agent with the words (a script, or an edit and
the span to animate) and any photos of the things named.

It breaks the words into beats, builds each scene from moving parts and runs
`reelforge animate --spec ...` until the density budget passes, then renders.
Pull a frame from each scene and look at it before reporting: nothing
overlapping, text readable at the size it will be shown (a card beside the
speaker is under half the frame's width), the result labels saying the right
numbers.

If the user wants it inside an edit, `--place card` puts it in a floating card
beside the speaker for that span; `--place full` covers the frame. Then render
the new EDL (`reelforge render`).

## Without Claude Code

```bash
reelforge animate --script @script.txt --photos chip.jpg board.jpg --render
reelforge animate --edl reel.edl.json --from 4.5 --to 19 --place card
reelforge render reel-animated.edl.json
```

See `docs/ANIMATE.md`.
