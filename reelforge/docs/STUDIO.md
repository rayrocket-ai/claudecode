# The studio: a video agent

```
topic ─► script ─► voice ─► photos ─► motion ─► render ─► package ─► Metricool draft
 list      (web       your     Commons   3D parts   chip      caption,    you approve
 trend     search,    cloned   (free     on every   captions, credits,    it there
 your reel sources)   voice)   licences) word       CTA       AI flags
```

Each reel is a **job**: a folder `outbox/studio/<series>/<date>-<slug>/`
with every intermediate file and a `job.json` saying how far it got. A job
stops after any stage and resumes later, so a failed render never pays for
the script or the voice twice.

Nothing is posted. The last step is a Metricool **draft** (`draft: true`,
`autoPublish: false`), with the AI disclosure set on every network that has
one (`isAiGenerated`, `isAigc`, `isAiGeneratedContent`), because the voice
is a clone and the picture is generated.

## Two series

| | `ai-tech` | `real-estate` |
|---|---|---|
| look | `space` theme | `paper` theme |
| trending window | AI releases, last 7 days | Toronto / GTA / Barrie housing news, last 14 days |
| sources it must cite | the company's own post, the paper, the filing | TRREB, CREA, the Barrie board, Bank of Canada, CMHC, Statistics Canada |
| CTA | FOLLOW FOR AI, EXPLAINED | BUY ON THE DECADE, NOT THE DAY |
| caption | | adds "Perspective, not financial or legal advice. Ray Homes Real Estate, eXp Realty, Brokerage." |

The shipped files are in `studio/series/`. To change one, copy it to
`~/reelforge/studio/series/<name>.json` and edit the copy, which wins. A new
series is a new file there.

Both series are held to the same rules: no invented numbers (every price,
rate, statistic and date comes from a cited source), no promises of
returns, no advice, no fake urgency, no client details.

## Topics: three sources, in the series' order

- **list**: `reelforge studio topics ai-tech --add "Chips you can run at home"`.
  The file is `~/reelforge/studio/topics/<series>.txt`, one topic a line. A
  topic leaves the list once its script is written.
- **repurpose**: set `repurpose_dir` in the series to the folder of your own
  reels. Each one not yet remade becomes the brief: its point and best line
  are kept, the rest tightened, and it comes back as an animated explainer.
- **trending**: the scriptwriter searches the web for the series' window,
  picks the story with the best hook that is not in the history, and cites
  the pages.

`~/reelforge/studio/history.jsonl` records every job, so no angle repeats.

## The voice

Once:

```bash
reelforge studio clone-voice --sample my-reel-1.mp4 --sample my-reel-2.mp4 --name "Ray"
```

It takes up to three minutes of your speech from those reels, makes an
ElevenLabs instant clone and saves the id to `~/reelforge/studio/voice.json`.
Each script is then read with timestamps, and those character timings become
the word timings that drive both the captions and the animation, the same
way a transcript does for filmed footage.

Already have a clone in ElevenLabs? Use it instead of making another:

```bash
reelforge studio voice                          # your cloned and professional voices
reelforge studio voice --use <voice_id>
```

**Plan.** ElevenLabs only reads with a cloned voice on a paid plan: Starter
or above for an instant clone, Creator or above for a professional clone.
On the free plan every request with a clone is refused, and the job stops
at the voice stage with that message; stock voices work on any plan.

`--voice none` skips ElevenLabs: the script is timed at reading pace and the
reel is silent. Use it to check the picture.

## Keys

| key | where | used for |
|---|---|---|
| `ELEVENLABS_API_KEY` | box: `~/reelforge/env`, mode 600; cloud: a network secret for `api.elevenlabs.io` | the voice |
| `ANTHROPIC_API_KEY` | box only | the script and the motion spec, when no Claude session is driving |

Never paste either into a chat. Inside a Claude session, `/studio` needs
no Anthropic key: the session is the brain.

## Running it

**In Claude Code**: `/studio ai-tech`, `/studio real-estate "Barrie in
December"`, then `/studio publish` to turn every ready reel into a draft.
Publishing uploads the video to Google Drive and passes the Drive link to
Metricool, which fetches it. Drive has to be linked in Metricool once
(Metricool: Settings, Connections, Google Drive); no public web server is
needed.

**On the box, unattended**: one timer per series runs overnight with the
API key:

```bash
cp server/systemd/reelforge-studio@.* ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now reelforge-studio@ai-tech.timer reelforge-studio@real-estate.timer
```

The reels wait in `outbox/studio/`, which Syncthing brings to the Mac; run
`/studio publish` there (or in any Claude session that can see them) to
make the drafts. `reelforge studio ready --media-base https://...` fills in
the media URL instead, if you serve the outbox over HTTPS yourself.

## Commands

```bash
reelforge studio series                       # the series, queue sizes, reels made
reelforge studio topics <series> [--add T]    # the list, and reels not yet remade
reelforge studio next <series>                # the next topic and the scriptwriter's brief
reelforge studio run <series> [--topic T] [--source list|repurpose|trending]
                     [--script s.json] [--spec m.json] [--voice clone|none]
                     [--no-photos] [--stop-after STAGE] [--draft]
reelforge studio run --job <folder> [--spec m.json]   # resume
reelforge studio jobs [<series>]              # every job and where it stopped
reelforge studio ready [<series>]             # upload + draft plan for each finished reel
reelforge studio mark --job <folder> --status drafted|posted|rejected [--note URL]
```

## What a job folder holds

| file | stage |
|---|---|
| `script.json` | the script, beats, caption, hashtags, photo searches, sources |
| `voice.mp3`, `words.json` | the voice and its word timings |
| `photos/`, `credits.json` | photos with free licences, and their credits |
| `motion-request.md`, `motion.json`, `motion.md` | the brief, the spec, the density report |
| `animation.mp4`, `source.mp4` | the silent animation, then with the voice under it |
| `final.edl.json`, `final.mp4` | the edit (chip captions, a whoosh per scene, the CTA) and the reel |
| `post.json`, `caption.txt` | the post: caption with disclaimer, credits and tags; sources; networks |

## Limits worth knowing

- Photos come from Wikimedia Commons only, and only public domain, CC0,
  CC BY and CC BY-SA files. When none is found, the object is drawn. The
  credit line goes into the caption.
- The density budget is checked; a spec that still falls short after one
  retry is rendered anyway and the shortfall is written to the job's
  notes, because a draft you can look at beats no draft.
- A cloned voice is your voice saying words you did not say. Every reel is
  a draft for that reason: read the script before you approve it.
