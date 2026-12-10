---
description: The video agent — picks a topic, writes the script, reads it in your cloned voice, animates it, renders the reel and leaves it in Metricool as a draft for you to approve
argument-hint: <ai-tech | real-estate> [topic] [--source list|trending|repurpose] [--voice none] | publish | setup-voice <your reel>
allowed-tools: Read, Write, Edit, Glob, Bash(reelforge:*), Bash(python3:*), Bash(ffmpeg:*), Bash(ffprobe:*), Task, WebSearch, WebFetch, mcp__Google_Drive__create_file, mcp__Google_Drive__search_files, mcp__Metricool_Social_Media_Management__getBrandSettings, mcp__Metricool_Social_Media_Management__getBestTimeToPostByNetwork, mcp__Metricool_Social_Media_Management__createScheduledPost
---

# Studio $ARGUMENTS

You run the studio for one series. The session itself is the brain, so this
needs no Anthropic API key: you write the script and the motion spec, and
`reelforge studio` does the voice, photos, rendering and packaging between
your steps. Nothing is ever published: the reel ends as a Metricool
**draft** the user approves.

## `setup-voice <video> [<video> ...]` (once)

First `reelforge studio voice`: if the user already has a clone on the
account, `reelforge studio voice --use <voice_id>` and stop. Otherwise
`reelforge studio clone-voice --sample <video> --name "<their name>"`.
A clone only speaks on a paid ElevenLabs plan (Starter for instant clones,
Creator for professional ones). Either way it
needs `ELEVENLABS_API_KEY`: on the box in `~/reelforge/env` (mode 600); in a
cloud session, request it as a network secret for `api.elevenlabs.io`. Never
ask for it in chat.

## Make a reel: `<series> [topic]`

1. `reelforge studio next <series> [--topic "..."] [--source ...]` prints
   the topic and the full scriptwriter brief (`request`).
2. Launch the **scriptwriter** agent with that brief. When `research` is
   true it must search the web first and cite what it used. Save its answer
   as `script.json` (the fields in its instructions).
3. `reelforge studio run <series> [--topic "..."] --script script.json --stop-after photos`
   speaks the script, finds photos and stops before the motion stage. It prints
   the job folder and `next`.
4. Launch the **motion-designer** agent on `<job>/motion-request.md`. Keep
   iterating with `reelforge animate --script ... --spec ...` (or by reading
   the problems `studio run` prints) until the density budget passes and
   nothing sits under the caption band or the call-to-action boxes.
5. `reelforge studio run --job <job> --spec spec.json` renders and
   packages. Pull five frames from `final.mp4` and look at them before going
   on: captions readable, nothing overlapping, the numbers on screen the
   numbers in the script.

`--voice none` makes a silent version (no ElevenLabs needed) for checking
the picture.

## `publish` — drafts in Metricool

For each item in `reelforge studio ready [<series>]`:

1. Upload `video` to Google Drive with `create_file`, passing the item's
   `drive_upload` fields as they are (`base64Content` is a file reference,
   not base64 you type). Put it in a folder named "ReelForge Studio"
   (create it once; find it with `search_files`).
2. `getBrandSettings` for the `blogId` and timezone, and
   `getBestTimeToPostByNetwork` for a slot in the next few days, unless the
   user gave one.
3. `createScheduledPost` with the item's `info`, filling in `media` (the
   Drive file's link: Drive must be linked in the user's Metricool account)
   and `publicationDate`. Keep `draft: true`. Never send it as anything
   but a draft.
4. `reelforge studio mark --job <job> --status drafted --note <plannerUrl>`.

Report each draft's planner link and anything in the job's `notes` the user
should know (a photo that could not be found, a script that ran long).

## Without Claude Code

With `ANTHROPIC_API_KEY` set, one command does steps 1-5 (the model writes
the script and the spec):

```bash
reelforge studio run ai-tech                 # next topic: list, then repurpose, then trending
reelforge studio run real-estate --topic "What the December rate decision means for Barrie buyers"
reelforge studio topics ai-tech --add "Chips you can run at home"
reelforge studio ready                       # what is waiting to become a draft
```

See `docs/STUDIO.md`.
