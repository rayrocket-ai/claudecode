"""Post formats: turn a finished edit into the layout it is published in.

Two formats studied from reference reels (docs/REFERENCE-FORMATS.md), plus
the plain one:

* **showcase** -- "write this -> get this". Split screen: a prompt types in a
  chat box on top, the result it produced springs in beside it, a pill on the
  seam says WRITE THIS then TO GET THIS. The speaker talks underneath.
* **explainer** -- split screen with one big diagram on top that the camera
  walks (pan and zoom) while the speaker explains it underneath.
* **cards** -- full frame, talking head with things stuck on it: a hook
  title in white boxes with the payoff words in red, a section header pinned
  to the top while a point is made, floating cards (the clip or still being
  talked about) beside the speaker's head, a logo tag when a tool is named,
  call-to-action boxes, and small condensed captions on a dark chip.
* **full** -- the edit as cut, full frame. Takes the same elements as
  *cards* when the spec gives them.

Every format can end on a "Comment KEYWORD" card: the comment-to-DM lead
magnet both references close with.

A *post spec* is a small JSON document -- written by hand, by the
post-designer agent inside Claude Code, or by ``Brain.design_post`` -- and
:func:`apply` folds it into an EDL. Times in the spec are **output** seconds
(the edit's own clock, the same clock as its captions), because that is what
someone watching the edit points at: "show the diagram while she says
'pipeline'" is a time in the edit, not in the raw footage.
"""

from __future__ import annotations

import copy
from pathlib import Path
from typing import Any

from .brand import Brand
from .edl import EDL, EndCard, Layout, Overlay, TopClip

FORMATS = ("showcase", "explainer", "cards", "full")

#: Formats that keep the full frame, so the stuck-on elements have room.
FULL_FRAME = ("cards", "full")

# Short-form platforms normalise to roughly -14 LUFS; both references were
# mastered at -13/-14. Mastering quieter just means the platform turns you up
# with its limiter instead of yours.
SOCIAL_LOUDNESS = -14.0

# An explainer still with no pan given drifts left to right and pushes in a
# little: enough motion to read as a camera, not enough to lose the reader.
DEFAULT_PAN = ((0.25, 0.5, 1.0), (0.75, 0.5, 1.12))

POST_SCHEMA: dict[str, Any] = {
    "type": "object",
    "required": ["format", "why"],
    "properties": {
        "format": {"type": "string", "enum": list(FORMATS),
                   "description": "showcase: prompt -> result panels; explainer: a "
                                  "diagram walked by pan/zoom; full: no top panel"},
        "why": {"type": "string",
                "description": "One sentence: why this format fits what is said"},
        "ratio": {"type": "number", "minimum": 0.3, "maximum": 0.7,
                  "description": "Share of the height the top panel takes (default 0.5)"},
        "top": {
            "type": "array",
            "description": "Top-panel clips in output seconds, in order, not overlapping",
            "items": {
                "type": "object",
                "required": ["at", "dur", "kind"],
                "properties": {
                    "at": {"type": "number"},
                    "dur": {"type": "number"},
                    "kind": {"type": "string", "enum": ["image", "video", "prompt"]},
                    "asset": {"type": "string",
                              "description": "Path of an image/video from the asset list"},
                    "pan_from": {"type": "array", "items": {"type": "number"},
                                 "minItems": 3, "maxItems": 3,
                                 "description": "[x, y, zoom]: focus point 0-1 and scale"},
                    "pan_to": {"type": "array", "items": {"type": "number"},
                               "minItems": 3, "maxItems": 3},
                    "text": {"type": "string",
                             "description": "The prompt typed in the chat box (prompt clips)"},
                    "result": {"type": "string",
                               "description": "Asset shown as the prompt's result"},
                    "label": {"type": "string", "description": "Default WRITE THIS"},
                    "result_label": {"type": "string", "description": "Default TO GET THIS."},
                    "reveal": {"type": "number", "minimum": 0.2, "maximum": 0.9,
                               "description": "Fraction of the clip before the result appears"},
                },
            },
        },
        "end_card": {
            "type": "object",
            "required": ["keyword"],
            "properties": {
                "keyword": {"type": "string",
                            "description": "One word, uppercase, that viewers comment"},
                "subtitle": {"type": "string",
                             "description": "What they get, e.g. 'and I'll DM you the prompts'"},
                "dur": {"type": "number", "description": "Seconds at the end (default 3.5)"},
                "outro": {"type": "number", "description": "Final seconds of handle + logo (default 1)"},
            },
        },
        "title": {
            "type": "object", "required": ["text"],
            "description": "cards/full: the hook title, white boxes, from 0s. Captions step "
                           "aside while it is up",
            "properties": {
                "text": {"type": "string",
                         "description": "Two short lines split by \\n; *star* the payoff words "
                                        "to draw them red, e.g. 'How to get your agent\\nto "
                                        "*make you videos* like this:'"},
                "dur": {"type": "number", "description": "Seconds (default 4)"},
            },
        },
        "headers": {
            "type": "array",
            "description": "cards/full: a section header pinned to the top while one point is made",
            "items": {"type": "object", "required": ["at", "dur", "text"],
                      "properties": {
                          "at": {"type": "number"}, "dur": {"type": "number"},
                          "text": {"type": "string", "description": "White box line(s), \\n splits"},
                          "highlight": {"type": "string",
                                        "description": "The answer, on a yellow box under it"}}},
        },
        "cards": {
            "type": "array",
            "description": "cards/full: floating cards beside the speaker's head, one at a time",
            "items": {"type": "object", "required": ["at", "dur", "asset"],
                      "properties": {
                          "at": {"type": "number"}, "dur": {"type": "number"},
                          "asset": {"type": "string", "description": "Image or video from the asset list"},
                          "anchor": {"type": "string", "enum": ["tr", "tl", "br", "bl", "c"],
                                     "description": "Default tr: beside the head, clear of the face"},
                          "width": {"type": "number", "minimum": 0.25, "maximum": 0.9,
                                    "description": "Fraction of frame width (default 0.42)"},
                          "aspect": {"type": "number",
                                     "description": "Height / width (default 1.78, portrait)"}}},
        },
        "tags": {
            "type": "array",
            "description": "cards/full: a tool or brand named out loud, on a black plate",
            "items": {"type": "object", "required": ["at", "text"],
                      "properties": {"at": {"type": "number"}, "dur": {"type": "number"},
                                     "text": {"type": "string"}}},
        },
        "cta": {
            "type": "object", "required": ["at", "lines"],
            "description": "cards/full: stacked call-to-action boxes, e.g. ['skill folder in\\n"
                           "AI FOR SAVAGES', 'LINK IN BIO']",
            "properties": {"at": {"type": "number"}, "dur": {"type": "number"},
                           "lines": {"type": "array", "items": {"type": "string"}}},
        },
        "caption_style": {"type": "string",
                          "description": "Override; split formats default to 'seam'"},
    },
}


class PostError(ValueError):
    """The spec cannot be applied. Says what is wrong."""


def _resolve(path: str, base: Path | None) -> str:
    if not path:
        return ""
    p = Path(path).expanduser()
    if not p.is_absolute() and base is not None:
        p = base / p
    return str(p.resolve())


def _triple(value, default) -> tuple[float, float, float]:
    if value is None:
        return default
    if len(value) != 3:
        raise PostError(f"a pan needs [x, y, zoom], got {value!r}")
    x, y, z = (float(v) for v in value)
    return (min(1.0, max(0.0, x)), min(1.0, max(0.0, y)), max(1.0, z))


def apply(edl: EDL, spec: dict, brand: Brand | None = None, *,
          base: Path | None = None) -> tuple[EDL, list[str]]:
    """Return a copy of ``edl`` laid out as ``spec`` says, plus notes on what was adjusted.

    Clips are clamped to the edit rather than rejected: a model that says a
    clip runs to 31s in a 30s edit meant "to the end", and refusing would
    turn a rounding error into a failed post.
    """
    brand = brand or Brand()
    fmt = spec.get("format", "full")
    if fmt not in FORMATS:
        raise PostError(f"unknown format {fmt!r}; use one of {', '.join(FORMATS)}")

    out = copy.deepcopy(edl)
    notes: list[str] = []
    total = out.duration
    if total <= 0:
        raise PostError("the edit has no duration; compose it before laying it out")

    if fmt in FULL_FRAME:
        out.layout = Layout()
        out.overlays = out.overlays + _elements(spec, total, base, notes)
    else:
        if any(spec.get(k) for k in ELEMENT_KEYS):
            notes.append("title/headers/cards/tags/cta are for the full-frame formats "
                         "(cards, full); dropped on a split layout")
        ratio = float(spec.get("ratio", 0.5))
        if not 0.3 <= ratio <= 0.7:
            notes.append(f"ratio {ratio} clamped to 0.3-0.7")
            ratio = min(0.7, max(0.3, ratio))
        top: list[TopClip] = []
        cursor = 0.0
        for i, raw in enumerate(sorted(spec.get("top") or [], key=lambda c: float(c["at"]))):
            kind = raw.get("kind", "image")
            at = max(float(raw["at"]), cursor)
            end = min(at + float(raw["dur"]), total)
            if end - at < 0.3:
                notes.append(f"top clip {i + 1} ({kind}) dropped: no room left in the edit")
                continue
            if at > float(raw["at"]) + 1e-6:
                notes.append(f"top clip {i + 1} moved to {at:.2f}s so clips do not overlap")
            clip = TopClip(at=round(at, 3), dur=round(end - at, 3), kind=kind,
                           asset=_resolve(raw.get("asset", ""), base),
                           text=str(raw.get("text", "")),
                           result=_resolve(raw.get("result", ""), base),
                           label=str(raw.get("label", "")),
                           result_label=str(raw.get("result_label", "")),
                           reveal=float(raw.get("reveal", 0.5)))
            pan_default = DEFAULT_PAN if fmt == "explainer" else ((0.5, 0.5, 1.0), (0.5, 0.5, 1.0))
            clip.pan_from = _triple(raw.get("pan_from"), pan_default[0])
            clip.pan_to = _triple(raw.get("pan_to"), pan_default[1])
            if kind == "prompt" and not clip.text.strip():
                raise PostError(f"top clip {i + 1} is a prompt with no text to type")
            if kind in ("image", "video") and not clip.asset:
                raise PostError(f"top clip {i + 1} ({kind}) has no asset")
            top.append(clip)
            cursor = end
        if not top:
            notes.append("no top clips: the panel shows the background colour only")
        out.layout = Layout(kind="split", ratio=ratio, top=top)
        # Lower-thirds, kinetic text and emoji are placed in full-frame
        # coordinates; on a split they land across the seam or in the panel.
        # Neither reference uses them -- the seam captions and the panel do
        # that job -- so they go, and the note says so.
        if out.overlays:
            notes.append(f"{len(out.overlays)} overlay(s) removed: the split layout's panel "
                         "and seam captions replace them")
            out.overlays = []

    caption_style = spec.get("caption_style") or (
        "seam" if fmt not in FULL_FRAME else "chip" if fmt == "cards" else None)
    if caption_style:
        out.captions.style = caption_style
        out.captions.position = None     # the seam style places itself on the split line

    card = spec.get("end_card")
    if card:
        keyword = str(card.get("keyword", "")).strip().strip('"').upper()
        if not keyword:
            raise PostError("end_card needs a keyword")
        dur = min(float(card.get("dur", 3.5)), total * 0.4)
        out.end_card = EndCard(keyword=keyword, at=round(total - dur, 3), dur=round(dur, 3),
                               subtitle=str(card.get("subtitle", "")),
                               handle=brand.handle,
                               outro=min(float(card.get("outro", 1.0)), dur / 2),
                               accent=brand.accent)
        if dur < float(card.get("dur", 3.5)):
            notes.append(f"end card shortened to {dur:.1f}s so it does not swallow the edit")
    else:
        out.end_card = None

    if fmt != "full" or card:
        out.target.loudness = SOCIAL_LOUDNESS
    return out, notes


ELEMENT_KEYS = ("title", "headers", "cards", "tags", "cta")

#: Where a tag sits (fraction of height) when a header is up at the same time.
TAG_BELOW_HEADER = 0.3


def _span(raw: dict, default_dur: float, total: float) -> tuple[float, float] | None:
    at = min(max(0.0, float(raw.get("at", 0.0))), total)
    end = min(at + float(raw.get("dur", default_dur)), total)
    return (round(at, 3), round(end - at, 3)) if end - at >= 0.3 else None


def _one_at_a_time(items: list[dict], default_dur: float, total: float, what: str,
                   notes: list[str]) -> list[tuple[float, float, dict]]:
    """Clamp to the edit and trim each item so it ends where the next begins."""
    placed: list[tuple[float, float, dict]] = []
    for raw in sorted(items, key=lambda r: float(r.get("at", 0.0))):
        span = _span(raw, default_dur, total)
        if span is None:
            notes.append(f"{what} at {raw.get('at')}s dropped: no room left in the edit")
            continue
        at, dur = span
        if placed and at < placed[-1][0] + placed[-1][1]:
            prev_at, _, prev = placed[-1]
            if at - prev_at < 0.3:
                notes.append(f"{what} at {at:.2f}s dropped: it lands on the previous one")
                continue
            placed[-1] = (prev_at, round(at - prev_at, 3), prev)
            notes.append(f"{what} at {prev_at:.2f}s cut short so it ends where the next begins")
        placed.append((at, dur, raw))
    return placed


def _elements(spec: dict, total: float, base: Path | None, notes: list[str]) -> list[Overlay]:
    """The stuck-on elements of the cards format, as graphic overlays."""
    out: list[Overlay] = []
    title = spec.get("title")
    if title and str(title.get("text", "")).strip():
        span = _span({"at": 0.0, "dur": title.get("dur", 4.0)}, 4.0, total)
        if span:
            out.append(Overlay(type="remotion", comp="title", at=span[0], dur=span[1],
                               props={"text": str(title["text"]).replace("\\n", "\n")}))
    for at, dur, raw in _one_at_a_time(spec.get("headers") or [], 6.0, total, "header", notes):
        out.append(Overlay(type="remotion", comp="header", at=at, dur=dur,
                           props={"text": str(raw.get("text", "")).replace("\\n", "\n"),
                                  "highlight": str(raw.get("highlight", ""))}))
    for at, dur, raw in _one_at_a_time(spec.get("cards") or [], 3.0, total, "card", notes):
        asset = _resolve(str(raw.get("asset", "")), base)
        if not asset:
            raise PostError(f"card at {at}s has no asset")
        props: dict[str, Any] = {"width": float(raw.get("width", 0.42))}
        if raw.get("aspect"):
            props["aspect"] = float(raw["aspect"])
        out.append(Overlay(type="remotion", comp="card", at=at, dur=dur, asset=asset,
                           anchor=raw.get("anchor", "tr"), props=props))
    for at, dur, raw in _one_at_a_time(spec.get("tags") or [], 2.0, total, "tag", notes):
        out.append(Overlay(type="remotion", comp="tag", at=at, dur=dur, anchor="tl",
                           props={"text": str(raw.get("text", ""))}))
    cta = spec.get("cta")
    if cta and cta.get("lines"):
        span = _span({"at": cta.get("at", 0.0), "dur": cta.get("dur", total)}, total, total)
        if span:
            out.append(Overlay(type="remotion", comp="cta", at=span[0], dur=span[1],
                               props={"lines": [{"text": str(t).replace("\\n", "\n")}
                                                for t in cta["lines"]]}))
            # Header and call to action share the top-left corner: the header
            # gives way when the call to action arrives.
            for ov in out:
                if ov.comp == "header" and ov.at < span[0] < ov.at + ov.dur:
                    ov.dur = round(span[0] - ov.at, 3)
                    notes.append(f"header at {ov.at:.2f}s ends at {span[0]:.2f}s, where the call "
                                 "to action takes the corner")
            out = [ov for ov in out if ov.dur >= 0.3]
    headers = [(ov.at, ov.at + ov.dur) for ov in out if ov.comp == "header"]
    for ov in out:
        if ov.comp == "tag" and any(a < ov.at + ov.dur and ov.at < b for a, b in headers):
            ov.props["top"] = TAG_BELOW_HEADER     # under the header, not on it
    return out


def edit_text(edl: EDL) -> str:
    """The edit's words on its own clock -- what a post designer reads."""
    lines: list[str] = []
    current: list[str] = []
    start = 0.0
    for word in edl.captions.words:
        if not current:
            start = word.start
        current.append(word.text.strip())
        if len(current) >= 10 or word.text.rstrip().endswith((".", "?", "!")):
            lines.append(f"[{start:5.1f}s] {' '.join(current)}")
            current = []
    if current:
        lines.append(f"[{start:5.1f}s] {' '.join(current)}")
    return "\n".join(lines)


def post_request(edl: EDL, assets: list[str], *, keyword: str | None = None,
                 offer: str | None = None) -> str:
    asset_lines = "\n".join(f"- {a}" for a in assets) or "- (none: use prompt clips or format full)"
    asks = []
    if keyword:
        asks.append(f"Use the end-card keyword {keyword.upper()}.")
    if offer:
        asks.append(f"Commenters get: {offer}")
    return (
        f"Lay out this {edl.duration:.1f}s edit as a post.\n\n"
        + (" ".join(asks) + "\n\n" if asks else "")
        + f"## Assets you may place\n\n{asset_lines}\n\n"
        "## What is said (output seconds)\n\n"
        f"{edit_text(edl) or '(no captions: lay it out from the asset list alone)'}\n"
    )
