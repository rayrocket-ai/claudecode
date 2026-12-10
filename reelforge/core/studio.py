"""The studio: an agent that makes a reel from a topic, start to finish.

    topic -> script -> voice -> photos -> motion -> render -> package -> draft

Each video is a **job**: a folder under ``outbox/studio/<series>/`` that holds
every intermediate file and a ``job.json`` saying how far it got. A job can
stop after any stage and be picked up again -- which is how it runs inside a
Claude session, where the session itself writes the script and the motion
spec between two ``reelforge studio`` calls, and how a failed render is
retried without paying for the script or the voice twice.

**Series** keep two channels apart: each has its own voice brief, audience,
look, hashtags, call to action, topic queue and history. Topics come from
three places, in the order the series lists them:

- ``list``      -- the user's own queue, ``studio/topics/<series>.txt``;
- ``repurpose`` -- one of the user's own reels not yet remade (its words become
  the brief);
- ``trending``  -- the scriptwriter searches the web for what this audience is
  talking about this week, and cites what it found.

Nothing here posts anything. The package ends at a Metricool *draft* that the
user approves by hand; ``status`` in ``job.json`` records where it stands.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import re
import subprocess
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Callable

REPO_SERIES = Path(__file__).resolve().parents[1] / "studio" / "series"
SOURCES = ("list", "repurpose", "trending")
STAGES = ("script", "voice", "photos", "motion", "render", "package")
STATUSES = ("working", "ready", "drafted", "posted", "rejected", "failed")
#: A cloned voice reads at about this pace; it sizes the script to the length.
VOICE_WPS = 2.6
#: The chip captions sit across this band of the frame (top, bottom, 0-1 of
#: height). The motion designer is told to keep its components clear of it.
CAPTION_BAND = (0.74, 0.86)
REEL_EXTS = (".mp4", ".mov", ".m4v")
HISTORY_KEEP = 40


class StudioError(RuntimeError):
    """A job could not continue. Says what to fix."""


# ---------------------------------------------------------------------------
# series
# ---------------------------------------------------------------------------

@dataclass
class Series:
    name: str
    title: str = ""
    niche: str = ""
    audience: str = ""
    voice: str = ""                    # how the script should sound
    rules: list[str] = field(default_factory=list)   # what it must never say
    sources: list[str] = field(default_factory=lambda: ["list", "trending"])
    trending: str = ""                 # what "trending" means for this audience
    repurpose_dir: str = ""            # where the user's own reels live
    length: tuple[float, float] = (35.0, 55.0)
    theme: str = "space"
    accent: str = ""
    hashtags: list[str] = field(default_factory=list)
    cta: list[str] = field(default_factory=list)  # stacked end boxes
    keyword: str = ""                  # "Comment KEYWORD" when the CTA uses one
    disclaimer: str = ""               # appended to every caption
    networks: list[str] = field(default_factory=lambda: ["instagram", "tiktok", "youtube"])
    photos: bool = True

    @classmethod
    def from_dict(cls, data: dict) -> "Series":
        known = {f for f in cls.__dataclass_fields__}
        clean = {k: v for k, v in data.items() if k in known}
        if "length" in clean:
            low, high = clean["length"]
            clean["length"] = (float(low), float(high))
        series = cls(**clean)
        bad = [s for s in series.sources if s not in SOURCES]
        if bad:
            raise StudioError(f"series {series.name}: unknown topic source(s) {bad}; "
                              f"use {', '.join(SOURCES)}")
        return series

    @property
    def words(self) -> tuple[int, int]:
        low, high = self.length
        return int(low * VOICE_WPS), int(high * VOICE_WPS)


def series_dir(root: Path) -> Path:
    return root / "studio" / "series"


def list_series(root: Path) -> list[str]:
    names = {p.stem for p in REPO_SERIES.glob("*.json")}
    names |= {p.stem for p in series_dir(root).glob("*.json")}
    return sorted(names)


def load_series(name: str, root: Path) -> Series:
    """The user's copy under ``~/reelforge/studio/series`` wins over the shipped one."""
    for path in (series_dir(root) / f"{name}.json", REPO_SERIES / f"{name}.json"):
        if path.is_file():
            data = json.loads(path.read_text(encoding="utf-8"))
            data.setdefault("name", name)
            return Series.from_dict(data)
    raise StudioError(f"no series {name!r}; have {', '.join(list_series(root)) or 'none'}")


# ---------------------------------------------------------------------------
# topics and history
# ---------------------------------------------------------------------------

@dataclass
class Topic:
    kind: str                       # list | repurpose | trending
    text: str = ""
    reel: str = ""                  # repurpose: the reel being remade

    def label(self) -> str:
        return self.text or (Path(self.reel).name if self.reel else "this week's trend")


def topics_path(root: Path, series: str) -> Path:
    return root / "studio" / "topics" / f"{series}.txt"


def read_topics(root: Path, series: str) -> list[str]:
    path = topics_path(root, series)
    if not path.is_file():
        return []
    return [ln.strip() for ln in path.read_text(encoding="utf-8").splitlines()
            if ln.strip() and not ln.strip().startswith("#")]


def add_topics(root: Path, series: str, topics: list[str]) -> list[str]:
    path = topics_path(root, series)
    path.parent.mkdir(parents=True, exist_ok=True)
    have = read_topics(root, series)
    new: list[str] = []
    for t in (t.strip() for t in topics):
        if t and t not in have and t not in new:
            new.append(t)
    if new:
        with path.open("a", encoding="utf-8") as fh:
            fh.writelines(t + "\n" for t in new)
    return have + new


def drop_topic(root: Path, series: str, topic: str) -> None:
    path = topics_path(root, series)
    if not path.is_file():
        return
    lines = path.read_text(encoding="utf-8").splitlines()
    kept, dropped = [], False
    for ln in lines:
        if not dropped and ln.strip() == topic.strip():
            dropped = True
            continue
        kept.append(ln)
    path.write_text("\n".join(kept) + ("\n" if kept else ""), encoding="utf-8")


def history_path(root: Path) -> Path:
    return root / "studio" / "history.jsonl"


def history(root: Path, series: str | None = None) -> list[dict]:
    path = history_path(root)
    if not path.is_file():
        return []
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            continue
        if series is None or row.get("series") == series:
            rows.append(row)
    return rows


def record(root: Path, row: dict) -> None:
    path = history_path(root)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(row) + "\n")


def unused_reels(series: Series, root: Path) -> list[Path]:
    """The user's own reels in ``repurpose_dir`` that no job has remade yet."""
    if not series.repurpose_dir:
        return []
    folder = Path(series.repurpose_dir).expanduser()
    if not folder.is_dir():
        return []
    done = {row.get("reel") for row in history(root)}
    reels = [p for p in sorted(folder.rglob("*"), key=lambda p: p.stat().st_mtime, reverse=True)
             if p.suffix.lower() in REEL_EXTS and "studio" not in p.parts and str(p) not in done]
    return reels


def pick_topic(series: Series, root: Path, *, topic: str | None = None,
               source: str | None = None) -> Topic:
    """What to make next: a given topic, else the first source with something in it."""
    if topic:
        return Topic(kind="list", text=topic.strip())
    order = [source] if source else series.sources
    for kind in order:
        if kind == "list":
            queue = read_topics(root, series.name)
            if queue:
                return Topic(kind="list", text=queue[0])
        elif kind == "repurpose":
            reels = unused_reels(series, root)
            if reels:
                return Topic(kind="repurpose", reel=str(reels[0]))
        elif kind == "trending":
            return Topic(kind="trending")
    raise StudioError(
        f"nothing to make for {series.name}: the topic list is empty"
        + (", no unused reels" if "repurpose" in order else "")
        + (" and trending is off" if "trending" not in order else "")
        + f". Add topics with: reelforge studio topics {series.name} --add \"...\"")


# ---------------------------------------------------------------------------
# the script
# ---------------------------------------------------------------------------

SCRIPT_SCHEMA: dict[str, Any] = {
    "type": "object",
    "required": ["title", "script", "caption", "hashtags", "photos", "sources", "why"],
    "properties": {
        "title": {"type": "string",
                  "description": "Short internal title, also the YouTube Shorts title (under 70 chars)"},
        "topic": {"type": "string", "description": "The topic as it was finally framed"},
        "why": {"type": "string", "description": "One sentence: why this angle, for this audience, now"},
        "script": {"type": "string",
                   "description": "The voiceover, exactly as it will be read: plain sentences, "
                                  "numbers written as they are said, no stage directions, no emoji"},
        "beats": {"type": "array", "description": "The script cut into hook/problem/shift/proof/cta",
                  "items": {"type": "object", "required": ["beat", "text"],
                            "properties": {"beat": {"type": "string"}, "text": {"type": "string"}}}},
        "caption": {"type": "string",
                    "description": "The post caption: a first line that earns the tap, two to four "
                                   "short lines, the call to action. No hashtags here"},
        "hashtags": {"type": "array", "items": {"type": "string"}, "maxItems": 8},
        "photos": {"type": "array", "maxItems": 4,
                   "description": "Real objects worth showing as photos, as Wikimedia Commons "
                                  "search terms (e.g. 'NVIDIA H100', 'Barrie Ontario waterfront')",
                   "items": {"type": "object", "required": ["query"],
                             "properties": {"query": {"type": "string"},
                                            "why": {"type": "string"}}}},
        "sources": {"type": "array",
                    "description": "Where every fact and number in the script came from",
                    "items": {"type": "object", "required": ["title", "url"],
                              "properties": {"title": {"type": "string"}, "url": {"type": "string"},
                                             "claim": {"type": "string",
                                                       "description": "The line in the script it backs"}}}},
    },
}


def script_request(series: Series, topic: Topic, *, past: list[str], reel_text: str = "") -> str:
    low, high = series.words
    parts = [f"Write the next reel for the series **{series.title or series.name}**.",
             f"Niche: {series.niche}" if series.niche else "",
             f"Audience: {series.audience}" if series.audience else "",
             f"How it sounds: {series.voice}" if series.voice else "",
             f"Length: {series.length[0]:.0f}-{series.length[1]:.0f} seconds read aloud, "
             f"so {low}-{high} words of script.",
             ("Never:\n" + "\n".join(f"- {r}" for r in series.rules)) if series.rules else "",
             f"End on this call to action: {' / '.join(series.cta)}" if series.cta else "",
             f"Hashtags usually include: {' '.join(series.hashtags)}" if series.hashtags else ""]
    if topic.kind == "list":
        parts.append(f"## Topic\n\n{topic.text}")
    elif topic.kind == "trending":
        parts.append("## Topic\n\nFind it. Search the web for what this audience is talking about "
                     f"this week{': ' + series.trending if series.trending else ''}. Pick the one "
                     "story with the strongest hook that has not been covered below, and cite the "
                     "pages you used in `sources`.")
    else:
        parts.append("## Topic\n\nRemake this reel of the user's own as an animated explainer. "
                     "Keep its point and its best line; tighten everything else. It is their "
                     "material, so no outside sources are needed unless you add a fact.\n\n"
                     f"```\n{reel_text.strip()[:6000]}\n```")
    if past:
        parts.append("## Already made -- do not repeat these angles\n\n"
                     + "\n".join(f"- {t}" for t in past[-HISTORY_KEEP:]))
    return "\n\n".join(p for p in parts if p)


_NUMBER = re.compile(r"\d")


def check_script(payload: dict, series: Series, topic: Topic) -> list[str]:
    problems = []
    script = " ".join(str(payload.get("script", "")).split())
    words = len(script.split())
    low, high = series.words
    if words < low * 0.85:
        problems.append(f"the script is {words} words; it needs at least {low} to run "
                        f"{series.length[0]:.0f}s")
    if words > high * 1.1:
        problems.append(f"the script is {words} words; keep it under {high} so it runs "
                        f"under {series.length[1]:.0f}s")
    if topic.kind == "trending" and not [s for s in payload.get("sources") or [] if s.get("url")]:
        problems.append("a trending topic needs the pages it came from in `sources`")
    if _NUMBER.search(script) and topic.kind != "repurpose" and not payload.get("sources"):
        problems.append("the script states numbers but cites no source for them")
    if re.search(r"[\[\(]\s*(pause|beat|music|sfx|cut)", script, re.I):
        problems.append("the script has stage directions; it is read aloud word for word")
    return problems


# ---------------------------------------------------------------------------
# jobs
# ---------------------------------------------------------------------------

def slug(text: str, n: int = 48) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:n].strip("-") or "reel"


@dataclass
class Job:
    dir: Path
    series: str
    topic: dict
    stage: str = ""                    # the last stage that finished
    status: str = "working"
    created: str = ""
    title: str = ""
    notes: list[str] = field(default_factory=list)
    usage: list[dict] = field(default_factory=list)
    files: dict[str, str] = field(default_factory=dict)

    @property
    def path(self) -> Path:
        return self.dir / "job.json"

    def save(self) -> "Job":
        data = asdict(self)
        data["dir"] = str(self.dir)
        self.path.write_text(json.dumps(data, indent=2), encoding="utf-8")
        return self

    @classmethod
    def load(cls, folder: Path) -> "Job":
        path = Path(folder) / "job.json"
        if not path.is_file():
            raise StudioError(f"{folder} is not a studio job (no job.json)")
        data = json.loads(path.read_text(encoding="utf-8"))
        data["dir"] = Path(data["dir"])
        return cls(**data)

    def done(self, stage: str) -> bool:
        return bool(self.stage) and STAGES.index(self.stage) >= STAGES.index(stage)

    def mark(self, stage: str) -> None:
        if not self.done(stage):
            self.stage = stage
        self.save()

    def file(self, name: str) -> Path:
        return self.dir / name


def new_job(series: Series, topic: Topic, root: Path, *, today: dt.date | None = None) -> Job:
    today = today or dt.date.today()
    base = root / "outbox" / "studio" / series.name
    name = f"{today.isoformat()}-{slug(topic.label())}"
    folder = base / name
    n = 2
    while folder.exists():
        folder = base / f"{name}-{n}"
        n += 1
    folder.mkdir(parents=True)
    return Job(dir=folder, series=series.name, topic=asdict(topic),
               created=dt.datetime.now().isoformat(timespec="seconds")).save()


def jobs(root: Path, *, series: str | None = None, status: str | None = None) -> list[Job]:
    base = root / "outbox" / "studio"
    out = []
    for path in sorted(base.glob("*/*/job.json")):
        try:
            job = Job.load(path.parent)
        except (StudioError, json.JSONDecodeError, TypeError):
            continue
        if (series is None or job.series == series) and (status is None or job.status == status):
            out.append(job)
    return out


# ---------------------------------------------------------------------------
# stages that need no model
# ---------------------------------------------------------------------------

#: Where the series call to action sits while it is up (x0, y0, x1, y1, 0-1).
CTA_BOX = (0.0, 0.06, 0.62, 0.34)


def cta_window(duration: float) -> tuple[float, float]:
    """When the end boxes are up: the last 12% of the reel, 2-4 seconds."""
    dur = min(4.0, max(2.0, duration * 0.12))
    return round(max(0.0, duration - dur), 3), round(dur, 3)


def motion_request(words, photos: list[str], topic: str, series: Series,
                   duration: float | None = None) -> str:
    from . import animate as anim

    top, bottom = CAPTION_BAND
    text = (anim.request(words, photos=photos, topic=topic, place="full")
            + f"\n## Layout\n\nCaptions are drawn across the band y {top:.2f}-{bottom:.2f} "
              "of the frame. Keep every component's centre above y "
              f"{top - 0.06:.2f}, and nothing tall enough to reach into the band.\n")
    if series.cta and duration:
        at, _ = cta_window(duration)
        x0, y0, x1, y1 = CTA_BOX
        text += (f"From {at:.1f}s to the end, the call-to-action boxes cover the top left "
                 f"(x {x0:.2f}-{x1:.2f}, y {y0:.2f}-{y1:.2f}). Any scene still on screen then "
                 f"keeps its components centred below y {y1 + 0.06:.2f} (and above the "
                 "captions): the last scene is the cta beat, simple and low in the frame.\n")
    return text + f"Theme: {series.theme}.\n"


def cta_clashes(motion, duration: float) -> list[str]:
    """Components the end boxes would cover, as problems the designer can fix."""
    at, _ = cta_window(duration)
    x0, y0, x1, y1 = CTA_BOX
    out = []
    for i, sc in enumerate(motion.scenes, 1):
        if sc.end <= at:
            continue
        for c in sc.components:
            x, y = float(c.get("x", 0.5)), float(c.get("y", 0.5))
            if x0 <= x <= x1 and y0 <= y <= y1 + 0.04:
                out.append(f"scene {i} ({sc.beat}): {c.get('id', c.get('kind'))} at "
                           f"({x:.2f}, {y:.2f}) sits under the call-to-action boxes after "
                           f"{at:.1f}s; move it below y {y1 + 0.06:.2f}")
    return out


def mux(animation: Path, voice: Path | None, dst: Path, duration: float) -> Path:
    """The animation with the voice under it -- the 'footage' the edit is cut from.

    With no voice (``--voice none``), a silent track keeps every later stage
    the same: the renderer and QC always expect audio.
    """
    cmd = ["ffmpeg", "-y", "-v", "error", "-i", str(animation)]
    if voice is not None:
        cmd += ["-i", str(voice)]
    else:
        cmd += ["-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo"]
    cmd += ["-map", "0:v:0", "-map", "1:a:0", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
            "-ar", "48000", "-t", f"{duration:.3f}", str(dst)]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0 or not dst.exists():
        raise StudioError("could not put the voice under the animation:\n" + result.stderr[-600:])
    return dst


def build_edl(source: Path, words, duration: float, series: Series, scene_starts: list[float]):
    """One segment, the whole thing: chip captions, a whoosh per scene, the series CTA."""
    from . import post as post_mod
    from .edl import EDL, Audio, Captions, CaptionWord, Framing, Segment, SoundEffect, Target

    edl = EDL(source=str(source),
              target=Target(platform="reels", aspect="9:16", max_dur=max(90.0, duration + 1)),
              segments=[Segment(id="s1", src_in=0.0, src_out=round(duration, 3),
                                why="studio voiceover")],
              framing=[Framing(seg="s1")],
              captions=Captions(style="chip", words=[
                  CaptionWord(text=w.text, start=round(w.start, 3), end=round(w.end, 3))
                  for w in words if w.start < duration]),
              audio=Audio(music=None),
              sfx=[SoundEffect(at=round(t, 3), name="whoosh", gain_db=-14.0, why="scene change")
                   for t in scene_starts if 0.3 < t < duration - 0.5])
    spec: dict = {"format": "full", "why": "studio explainer"}
    if series.cta:
        at, dur = cta_window(duration)
        spec["cta"] = {"at": at, "dur": dur, "lines": list(series.cta)}
    edl, notes = post_mod.apply(edl, spec)
    edl.captions.style = "chip"
    edl.notes = "; ".join(notes)
    return edl


def caption_text(payload: dict, series: Series, credits_line: str = "") -> str:
    tags = []
    for tag in [*(payload.get("hashtags") or []), *series.hashtags]:
        tag = "#" + tag.lstrip("#").replace(" ", "")
        if tag.lower() not in {t.lower() for t in tags} and len(tag) > 1:
            tags.append(tag)
    parts = [str(payload.get("caption", "")).strip()]
    if series.disclaimer:
        parts.append(series.disclaimer.strip())
    if credits_line:
        parts.append(credits_line)
    if tags:
        parts.append(" ".join(tags[:12]))
    return "\n\n".join(p for p in parts if p)


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def metricool_info(post: dict, *, media_url: str, when: str, timezone: str,
                   networks: list[str] | None = None) -> dict:
    """The ``info`` object for Metricool's createScheduledPost, always as a draft.

    ``draft`` is the whole point: it lands in the planner for the user to
    look at and approve; nothing publishes on its own. The AI flags are set
    on every network that has one, because the voice is a clone and the
    picture is generated.
    """
    networks = networks or post.get("networks") or ["instagram"]
    title = post.get("title", "")[:90]
    info: dict[str, Any] = {
        "autoPublish": False,
        "draft": True,
        "text": post.get("caption", ""),
        "media": [media_url] if media_url else [],
        "providers": [{"network": n} for n in networks],
        "publicationDate": {"dateTime": when, "timezone": timezone},
        "descendants": [],
        "firstCommentText": "",
        "shortener": False,
    }
    data = {
        "instagram": ("instagramData", {"type": "REEL", "showReelOnFeed": True, "isAiGenerated": True}),
        "tiktok": ("tiktokData", {"title": title, "isAigc": True, "privacyOption": "PUBLIC_TO_EVERYONE"}),
        "youtube": ("youtubeData", {"title": title[:100], "type": "short", "privacy": "public",
                                    "madeForKids": False, "isAiGeneratedContent": True}),
        "facebook": ("facebookData", {"type": "REEL", "title": title}),
        "threads": ("threadsData", {"isAiGenerated": True}),
        "linkedin": ("linkedinData", {}),
    }
    for n in networks:
        if n in data:
            key, value = data[n]
            info[key] = value
    return info


def publish_plan(job: Job, *, media_base: str = "") -> dict:
    """What a publisher needs for one ready job: the file, its hash, the post and the draft info."""
    video = job.file("final.mp4")
    post = json.loads(job.file("post.json").read_text(encoding="utf-8"))
    digest = sha256(video)
    url = ""
    if media_base:
        url = media_base.rstrip("/") + "/" + "/".join(video.relative_to(job.dir.parents[2]).parts)
    return {"job": str(job.dir), "series": job.series, "title": post.get("title", ""),
            "video": str(video), "bytes": video.stat().st_size, "sha256": digest,
            "drive_upload": {"title": f"{job.dir.name}.mp4", "contentMimeType": "video/mp4",
                             "disableConversionToGoogleType": True,
                             "base64Content": f"sha256:{digest}:{video}"},
            "media_url": url, "caption": post.get("caption", ""),
            "networks": post.get("networks", []),
            "info": metricool_info(post, media_url=url, when="", timezone="")}


def set_status(job: Job, status: str, note: str = "", root: Path | None = None) -> Job:
    if status not in STATUSES:
        raise StudioError(f"status must be one of {', '.join(STATUSES)}")
    job.status = status
    if note:
        job.notes.append(f"{status}: {note}")
    job.save()
    if root is not None:
        record(root, {"series": job.series, "job": str(job.dir), "title": job.title,
                      "status": status, "note": note,
                      "at": dt.datetime.now().isoformat(timespec="seconds")})
    return job


# ---------------------------------------------------------------------------
# the pipeline
# ---------------------------------------------------------------------------

@dataclass
class Tools:
    """Everything the pipeline reaches outside itself for, so tests can stand in for it."""

    brain: Any = None                                       # agent.Brain, when the model decides
    http: Any = None                                        # voice.Http, for ElevenLabs/Commons
    reel_text: Callable[[Path], str] | None = None          # a reel's words, for repurposing
    render_edl: Callable[[Path, Any, Path], dict] | None = None
    render_motion: Callable[[Any, Path], Path] | None = None
    log: Callable[[str], None] = print


def run(job: Job, series: Series, root: Path, tools: Tools, *,
        script: dict | None = None, spec: dict | None = None, voice_mode: str = "clone",
        photos: bool = True, stop_after: str | None = None, draft: bool = False,
        style_profile: str | None = None) -> Job:
    """Carry ``job`` as far as it can go, from wherever it stopped."""
    from . import animate as anim
    from . import photos as photos_mod
    from . import voice as voice_mod

    topic = Topic(**job.topic)
    log = tools.log

    def stop(stage: str) -> bool:
        return stop_after == stage

    # -- script ---------------------------------------------------------------
    if not job.done("script"):
        if script is None:
            if tools.brain is None:
                raise StudioError("no script given and no model to write one: pass --script, "
                                  "or set ANTHROPIC_API_KEY")
            reel_text = ""
            if topic.kind == "repurpose":
                if tools.reel_text is None:
                    raise StudioError("cannot read the reel to repurpose")
                reel_text = tools.reel_text(Path(topic.reel))
            past = [r.get("title", "") for r in history(root, series.name) if r.get("title")]
            ask = script_request(series, topic, past=past, reel_text=reel_text)
            for attempt in range(2):
                log(f"writing the script ({topic.kind})")
                decision = tools.brain.write_script(ask, research=topic.kind == "trending",
                                                    style_profile=style_profile)
                job.usage.append({"stage": "script", **decision.usage()})
                script = decision.payload
                problems = check_script(script, series, topic)
                if not problems:
                    break
                ask += ("\n\n## Your last script fell short -- fix these and resubmit\n\n"
                        + "\n".join(f"- {p}" for p in problems))
            else:
                job.notes.extend(f"script: {p}" for p in problems)
        else:
            problems = check_script(script, series, topic)
            job.notes.extend(f"script: {p}" for p in problems)
        job.title = str(script.get("title", "")).strip() or topic.label()
        job.file("script.json").write_text(json.dumps(script, indent=2), encoding="utf-8")
        job.files["script"] = "script.json"
        job.mark("script")
        if topic.kind == "list":
            drop_topic(root, series.name, topic.text)
        record(root, {"series": series.name, "job": str(job.dir), "title": job.title,
                      "topic": topic.text, "kind": topic.kind, "reel": topic.reel,
                      "status": "scripted", "at": dt.datetime.now().isoformat(timespec="seconds")})
        if stop("script"):
            return job
    script = json.loads(job.file("script.json").read_text(encoding="utf-8"))

    # -- voice ----------------------------------------------------------------
    words_path = job.file("words.json")
    if not job.done("voice"):
        if voice_mode == "clone":
            voice_id = voice_mod.load_voice(root / "studio" / "voice.json")
            if not voice_id:
                raise StudioError("no cloned voice yet: run `reelforge studio clone-voice "
                                  "--sample <your reel>` once, or use --voice none")
            log("speaking the script in the cloned voice")
            speech = voice_mod.speak(script["script"], voice_id, job.file("voice.mp3"),
                                     http=tools.http)
            words = [{"text": w.text, "start": w.start, "end": w.end} for w in speech.words]
            duration = speech.duration
            job.files["voice"] = "voice.mp3"
        elif voice_mode == "none":
            timed = anim.words_from_script(script["script"])
            words = [{"text": w.text, "start": w.start, "end": w.end} for w in timed]
            duration = round((timed[-1].end if timed else 0.0) + 0.6, 3)
            job.notes.append("voice: none -- timed at reading pace, the video is silent")
        else:
            raise StudioError("--voice is clone or none")
        words_path.write_text(json.dumps({"duration": duration, "words": words}, indent=2),
                              encoding="utf-8")
        job.files["words"] = "words.json"
        job.mark("voice")
        if stop("voice"):
            return job
    timing = json.loads(words_path.read_text(encoding="utf-8"))
    words = [anim.Word(w["text"], w["start"], w["end"]) for w in timing["words"]]
    duration = float(timing["duration"])

    # -- photos ---------------------------------------------------------------
    credits_path = job.file("credits.json")
    if not job.done("photos"):
        queries = [p["query"] for p in script.get("photos") or [] if p.get("query")]
        credits = []
        if photos and series.photos and queries:
            log(f"finding {len(queries)} photo(s)")
            found, credits, notes = photos_mod.fetch_all(queries, job.file("photos"), http=tools.http)
            job.notes.extend(notes)
        photos_mod.save_credits(credits, credits_path)
        job.files["credits"] = "credits.json"
        job.mark("photos")
    credits = [photos_mod.Credit(**c) for c in json.loads(credits_path.read_text(encoding="utf-8"))]
    photo_paths = [str(job.file("photos") / c.file) for c in credits]

    # -- motion ---------------------------------------------------------------
    spec_path = job.file("motion.json")
    request_path = job.file("motion-request.md")
    if not job.done("motion"):
        ask = motion_request(words, photo_paths, job.title, series, duration)
        request_path.write_text(ask, encoding="utf-8")
        job.files["motion_request"] = "motion-request.md"
        job.save()
        if stop("photos"):
            return job
        motion = report = None
        if spec is None and tools.brain is None:
            job.save()
            log(f"waiting for a motion spec: write one for {request_path} and resume "
                "with --spec")
            return job
        for attempt in range(2):
            if spec is None or attempt:
                if tools.brain is None:
                    break
                log("designing the motion")
                decision = tools.brain.design_motion(ask, style_profile=style_profile)
                job.usage.append({"stage": "motion", **decision.usage()})
                spec = decision.payload
            try:
                motion = anim.build(spec, words, base=job.dir)
                report = anim.check(motion)
            except anim.MotionError as exc:
                motion, report = None, None
                problems = [str(exc)]
            else:
                clashes = cta_clashes(motion, duration) if series.cta else []
                problems = report.problems + clashes
            if motion is not None and not problems:
                break
            ask += ("\n\n## Your last spec fell short -- fix these and resubmit the whole spec\n\n"
                    + "\n".join(f"- {p}" for p in problems))
        if motion is None:
            job.notes.append("motion: no spec built: " + "; ".join(problems))
            set_status(job, "failed", "motion spec did not build", root)
            return job
        if problems:
            job.notes.extend(f"motion (rendered anyway): {p}" for p in problems)
        spec_path.write_text(json.dumps(spec, indent=2), encoding="utf-8")
        job.file("motion.md").write_text(anim.breakdown(motion, report), encoding="utf-8")
        job.files["motion"] = "motion.json"
        job.mark("motion")
        if stop("motion"):
            return job
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    motion = anim.build(spec, words, base=job.dir)
    if series.theme and not spec.get("theme"):
        motion.theme = series.theme

    # -- render ---------------------------------------------------------------
    final = job.file("final.mp4")
    if not job.done("render"):
        if tools.render_motion is None or tools.render_edl is None:
            raise StudioError("no renderer available")
        log("drawing the animation")
        animation = tools.render_motion(motion, job.file("animation.mp4"))
        length = max(duration, words[-1].end + 0.4 if words else duration)
        voice_file = job.file("voice.mp3") if job.files.get("voice") else None
        source = mux(animation, voice_file, job.file("source.mp4"), length)
        edl = build_edl(source, words, length, series, [sc.start for sc in motion.scenes])
        edl_path = job.file("final.edl.json")
        edl.save(edl_path)
        log("rendering the reel")
        report = tools.render_edl(edl_path, edl, final)
        job.files.update({"animation": "animation.mp4", "source": "source.mp4",
                          "edl": "final.edl.json", "video": "final.mp4"})
        if not report.get("qc_clean", True):
            job.notes.extend(f"qc: {r}" for r in report.get("remaining", []))
        job.mark("render")
        if stop("render"):
            return job

    # -- package --------------------------------------------------------------
    credits_line = photos_mod.credits_text(credits)
    post = {"series": series.name, "title": job.title, "topic": job.topic,
            "caption": caption_text(script, series, credits_line),
            "networks": series.networks, "sources": script.get("sources") or [],
            "credits": [asdict(c) for c in credits], "video": str(final),
            "ai": {"voice": "cloned" if job.files.get("voice") else "none",
                   "picture": "generated"}}
    job.file("post.json").write_text(json.dumps(post, indent=2), encoding="utf-8")
    job.file("caption.txt").write_text(post["caption"] + "\n", encoding="utf-8")
    job.files.update({"post": "post.json", "caption": "caption.txt"})
    job.mark("package")
    set_status(job, "ready", "", root)
    log(f"ready: {final}")
    return job
