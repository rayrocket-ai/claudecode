"""The voiceover: the user's own voice, cloned once, reading every script.

ElevenLabs does two jobs here:

- **clone** -- an instant voice clone from a few minutes of the user's own
  reels. Done once; the voice id is saved to ``studio/voice.json`` and every
  later run reuses it.
- **speak** -- text to speech *with timestamps*. The character timings that
  come back are what make the rest of the pipeline work: they become word
  timings, and word timings drive both the chip captions and the animation,
  exactly as a transcript would for a filmed reel.

The key is ``ELEVENLABS_API_KEY`` -- in ``~/.reelforge/env`` on the box, or a
network secret on the cloud environment (where the proxy injects the real key
and this module only ever sees a placeholder). It is never printed.

All HTTP goes through one small function, ``Http.request``, so the tests can
replace it and nothing here needs the network to be checked.
"""

from __future__ import annotations

import base64
import json
import mimetypes
import os
import ssl
import subprocess
import urllib.error
import urllib.request
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

API = "https://api.elevenlabs.io"
#: The model that carries a cloned voice best across long reads.
MODEL = "eleven_multilingual_v2"
OUTPUT_FORMAT = "mp3_44100_128"
#: Close to the clone, steady enough to sound read-not-performed, with a
#: little style so it does not go flat over a minute.
SETTINGS = {"stability": 0.45, "similarity_boost": 0.8, "style": 0.15,
            "use_speaker_boost": True}
#: ElevenLabs takes up to about five thousand characters a request; scripts
#: are a minute at most, so this only catches a runaway.
MAX_CHARS = 4800
#: The clone wants one to three minutes of clean speech.
SAMPLE_SECONDS = 180.0


class VoiceError(RuntimeError):
    """The voice could not be made. Says why and how to fix it."""


@dataclass
class Word:
    text: str
    start: float
    end: float


@dataclass
class Speech:
    audio: Path
    words: list[Word]
    duration: float
    voice_id: str
    chars: int = 0

    def as_dict(self) -> dict:
        return {"audio": str(self.audio), "duration": self.duration,
                "voice_id": self.voice_id, "chars": self.chars,
                "words": [w.__dict__ for w in self.words]}


# ---------------------------------------------------------------------------
# HTTP
# ---------------------------------------------------------------------------

def _key() -> str:
    key = os.environ.get("ELEVENLABS_API_KEY", "").strip()
    if not key:
        raise VoiceError(
            "ELEVENLABS_API_KEY is not set. On the box, add it to ~/.reelforge/env "
            "(mode 600). In a cloud session, save it as a network secret for "
            "api.elevenlabs.io. Never paste it into a chat. Or run with --voice none.")
    return key


def _context() -> ssl.SSLContext:
    bundle = os.environ.get("SSL_CERT_FILE") or os.environ.get("REQUESTS_CA_BUNDLE")
    return ssl.create_default_context(cafile=bundle) if bundle else ssl.create_default_context()


@dataclass
class Http:
    """The one place a request leaves the machine. Tests replace ``request``."""

    timeout: float = 180.0
    calls: list[dict] = field(default_factory=list)

    def request(self, method: str, url: str, *, headers: dict[str, str],
                body: bytes | None = None) -> tuple[int, bytes]:
        req = urllib.request.Request(url, data=body, method=method, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=self.timeout, context=_context()) as resp:
                return resp.status, resp.read()
        except urllib.error.HTTPError as exc:
            return exc.code, exc.read()
        except urllib.error.URLError as exc:
            raise VoiceError(f"could not reach {url.split('/')[2]}: {exc.reason}") from exc


def _multipart(fields: dict[str, str], files: list[tuple[str, Path]]) -> tuple[bytes, str]:
    boundary = uuid.uuid4().hex
    out = bytearray()
    for name, value in fields.items():
        out += (f"--{boundary}\r\nContent-Disposition: form-data; name=\"{name}\"\r\n\r\n"
                f"{value}\r\n").encode()
    for name, path in files:
        ctype = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        out += (f"--{boundary}\r\nContent-Disposition: form-data; name=\"{name}\"; "
                f"filename=\"{path.name}\"\r\nContent-Type: {ctype}\r\n\r\n").encode()
        out += path.read_bytes() + b"\r\n"
    out += f"--{boundary}--\r\n".encode()
    return bytes(out), f"multipart/form-data; boundary={boundary}"


def _check(status: int, body: bytes, what: str) -> Any:
    try:
        detail = (json.loads(body).get("detail") or {}) if body else {}
    except (json.JSONDecodeError, AttributeError):
        detail = {}
    if isinstance(detail, dict) and detail.get("code") == "subscription_required":
        raise VoiceError(
            f"{what}: the ElevenLabs plan does not cover this voice ({detail.get('message', '')}). "
            "Cloned voices need the Starter plan or above (instant clones) or Creator "
            "(professional clones); stock voices work on any plan.")
    if isinstance(detail, dict) and detail.get("code") == "missing_permissions":
        raise VoiceError(f"{what}: the ElevenLabs key lacks a permission ({detail.get('message', '')})")
    if status == 401:
        raise VoiceError(f"{what}: ElevenLabs refused the key (401). Check ELEVENLABS_API_KEY.")
    if status >= 400:
        detail = body[:400].decode("utf-8", "replace")
        raise VoiceError(f"{what}: ElevenLabs answered {status}: {detail}")
    try:
        return json.loads(body)
    except json.JSONDecodeError as exc:
        raise VoiceError(f"{what}: ElevenLabs sent something that is not JSON") from exc


# ---------------------------------------------------------------------------
# cloning
# ---------------------------------------------------------------------------

def extract_sample(videos: list[Path], dst: Path, *, seconds: float = SAMPLE_SECONDS) -> Path:
    """Pull the speech out of the user's own reels into one mp3 for the clone."""
    if not videos:
        raise VoiceError("give at least one video or audio file of you speaking")
    dst.parent.mkdir(parents=True, exist_ok=True)
    cmd = ["ffmpeg", "-y", "-v", "error"]
    for v in videos:
        cmd += ["-i", str(v)]
    n = len(videos)
    chain = "".join(f"[{i}:a:0]" for i in range(n)) + f"concat=n={n}:v=0:a=1[a]"
    cmd += ["-filter_complex", chain, "-map", "[a]", "-t", f"{seconds:.0f}",
            "-ac", "1", "-ar", "44100", "-b:a", "128k", str(dst)]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0 or not dst.exists():
        raise VoiceError("could not extract audio from the sample videos:\n" + result.stderr[-600:])
    return dst


def clone(name: str, samples: list[Path], *, http: Http | None = None,
          description: str = "") -> str:
    """Make an instant voice clone and return its voice id."""
    http = http or Http()
    missing = [str(p) for p in samples if not Path(p).is_file()]
    if missing:
        raise VoiceError("samples not found: " + ", ".join(missing))
    body, ctype = _multipart(
        {"name": name, "description": description or "ReelForge studio voiceover",
         "remove_background_noise": "true"},
        [("files", Path(p)) for p in samples])
    status, raw = http.request("POST", f"{API}/v1/voices/add", body=body,
                               headers={"xi-api-key": _key(), "Content-Type": ctype,
                                        "Accept": "application/json"})
    data = _check(status, raw, "cloning the voice")
    voice_id = data.get("voice_id")
    if not voice_id:
        raise VoiceError(f"cloning the voice: no voice id came back ({str(data)[:200]})")
    return voice_id


def voices(*, http: Http | None = None) -> list[dict]:
    """The voices on the account: id, name, category (premade, cloned, professional)."""
    http = http or Http(timeout=30)
    status, raw = http.request("GET", f"{API}/v1/voices",
                               headers={"xi-api-key": _key(), "Accept": "application/json"})
    data = _check(status, raw, "listing voices")
    return [{"voice_id": v.get("voice_id"), "name": v.get("name"), "category": v.get("category")}
            for v in data.get("voices", [])]


def save_voice(path: Path, voice_id: str, name: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"voice_id": voice_id, "name": name}, indent=2), encoding="utf-8")
    return path


def load_voice(path: Path) -> str | None:
    """The saved voice id, or the ``ELEVENLABS_VOICE_ID`` override, or None."""
    env = os.environ.get("ELEVENLABS_VOICE_ID", "").strip()
    if env:
        return env
    if path.is_file():
        return json.loads(path.read_text(encoding="utf-8")).get("voice_id") or None
    return None


# ---------------------------------------------------------------------------
# speaking
# ---------------------------------------------------------------------------

def words_from_alignment(alignment: dict) -> list[Word]:
    """ElevenLabs' character timings, grouped into words.

    A word is a run of non-space characters; it starts when its first
    character starts and ends when its last one ends. Punctuation stays on
    the word it follows, as it would in a transcript.
    """
    chars = alignment.get("characters") or []
    starts = alignment.get("character_start_times_seconds") or []
    ends = alignment.get("character_end_times_seconds") or []
    if not (len(chars) == len(starts) == len(ends)):
        raise VoiceError("the timing ElevenLabs returned does not line up with its text")
    words: list[Word] = []
    text, start, end = "", 0.0, 0.0
    for ch, s, e in zip(chars, starts, ends):
        if ch.isspace():
            if text:
                words.append(Word(text, round(start, 3), round(end, 3)))
                text = ""
            continue
        if not text:
            start = float(s)
        text += ch
        end = float(e)
    if text:
        words.append(Word(text, round(start, 3), round(end, 3)))
    return words


def probe_duration(path: Path) -> float:
    result = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                             "-of", "default=nw=1:nk=1", str(path)],
                            capture_output=True, text=True)
    try:
        return round(float(result.stdout.strip()), 3)
    except ValueError:
        return 0.0


def speak(text: str, voice_id: str, dst: Path, *, http: Http | None = None,
          model: str = MODEL, settings: dict | None = None) -> Speech:
    """Read ``text`` in the cloned voice; write the mp3 and return word timings."""
    http = http or Http()
    text = " ".join(text.split())
    if not text:
        raise VoiceError("nothing to say: the script is empty")
    if len(text) > MAX_CHARS:
        raise VoiceError(f"the script is {len(text)} characters; keep a reel under {MAX_CHARS}")
    payload = {"text": text, "model_id": model, "voice_settings": settings or SETTINGS}
    status, raw = http.request(
        "POST", f"{API}/v1/text-to-speech/{voice_id}/with-timestamps?output_format={OUTPUT_FORMAT}",
        body=json.dumps(payload).encode(),
        headers={"xi-api-key": _key(), "Content-Type": "application/json",
                 "Accept": "application/json"})
    data = _check(status, raw, "speaking the script")
    audio = data.get("audio_base64")
    if not audio:
        raise VoiceError("speaking the script: no audio came back")
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_bytes(base64.b64decode(audio))
    words = words_from_alignment(data.get("alignment") or data.get("normalized_alignment") or {})
    if not words:
        raise VoiceError("speaking the script: no word timings came back")
    duration = probe_duration(dst) or words[-1].end
    return Speech(audio=dst, words=words, duration=max(duration, words[-1].end),
                  voice_id=voice_id, chars=len(text))
