"""The studio: series, topics, the script check, voice timings, photos, the
pipeline's stages and the Metricool draft. No network: ElevenLabs and Commons
are answered by a fake ``Http``, the model by a fake brain, the renderers by
functions that write tiny files.
"""

import base64
import json
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

from reelforge import cli
from reelforge.core import animate as anim
from reelforge.core import photos, studio as st, voice


# --------------------------------------------------------------------------
# fakes
# --------------------------------------------------------------------------

class FakeHttp:
    def __init__(self, routes):
        self.routes = routes          # list of (substring, status, body-bytes-or-callable)
        self.calls = []

    def request(self, method, url, *, headers, body=None):
        self.calls.append({"method": method, "url": url, "headers": headers, "body": body})
        for needle, status, answer in self.routes:
            if needle in url:
                return status, answer(url, body) if callable(answer) else answer
        return 404, b"{}"


def alignment(text, start=0.0, per_char=0.06):
    chars = list(text)
    starts = [round(start + i * per_char, 3) for i in range(len(chars))]
    ends = [round(s + per_char, 3) for s in starts]
    return {"characters": chars, "character_start_times_seconds": starts,
            "character_end_times_seconds": ends}


def silent_mp3(path: Path, seconds: float = 1.0) -> bytes:
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
                    "anullsrc=r=44100:cl=mono", "-t", str(seconds), "-b:a", "64k", str(path)],
                   check=True)
    return path.read_bytes()


SCRIPT = ("This tiny box runs a full AI model. Inside is one chip with thousands of cores. "
          "Six agents share it at once. They plan, they build, they check each other. "
          "Here is why that matters for you. A model this size used to need a server room. "
          "Now it fits on a desk, and it costs less than a used car. That changes who gets "
          "to build with AI, and how fast. Small teams can run private agents on their own "
          "data, with nothing leaving the building. Watch for this in your own tools this "
          "year. Follow for AI, explained, one story a day.")


def good_script(**over):
    data = {"title": "The desk-sized AI box", "script": SCRIPT, "caption": "A full AI model, on a desk.",
            "hashtags": ["ai", "#Edge AI"], "photos": [], "why": "it is new",
            "sources": [{"title": "Maker blog", "url": "https://example.com/post"}]}
    data.update(over)
    return data


@pytest.fixture
def root(tmp_path, monkeypatch):
    r = tmp_path / "rf"
    monkeypatch.setenv("REELFORGE_ROOT", str(r))
    monkeypatch.delenv("ELEVENLABS_VOICE_ID", raising=False)
    return r


# --------------------------------------------------------------------------
# series and topics
# --------------------------------------------------------------------------

def test_shipped_series_load_and_differ(root):
    assert {"ai-tech", "real-estate"} <= set(st.list_series(root))
    ai, re_ = st.load_series("ai-tech", root), st.load_series("real-estate", root)
    assert ai.theme != re_.theme and ai.hashtags != re_.hashtags
    assert "Brokerage" in re_.disclaimer                  # RECO: name the brokerage
    assert any("number" in r.lower() for r in re_.rules)  # no invented numbers
    low, high = ai.words
    assert 80 < low < high < 160


def test_user_copy_overrides_the_shipped_series(root):
    (root / "studio" / "series").mkdir(parents=True)
    (root / "studio" / "series" / "ai-tech.json").write_text(json.dumps(
        {"title": "Mine", "sources": ["list"]}))
    assert st.load_series("ai-tech", root).title == "Mine"
    with pytest.raises(st.StudioError, match="unknown topic source"):
        st.Series.from_dict({"name": "x", "sources": ["tiktok"]})


def test_topic_queue_add_pick_and_drop(root):
    s = st.load_series("ai-tech", root)
    st.add_topics(root, s.name, ["GPU prices", "GPU prices", "Agents at work"])
    assert st.read_topics(root, s.name) == ["GPU prices", "Agents at work"]
    topic = st.pick_topic(s, root)
    assert (topic.kind, topic.text) == ("list", "GPU prices")
    st.drop_topic(root, s.name, "GPU prices")
    assert st.read_topics(root, s.name) == ["Agents at work"]


def test_empty_queue_falls_through_to_reels_then_trending(root, tmp_path):
    reels = tmp_path / "reels"
    reels.mkdir()
    (reels / "old.mp4").write_bytes(b"x")
    s = st.Series(name="t", sources=["list", "repurpose", "trending"], repurpose_dir=str(reels))
    assert st.pick_topic(s, root).kind == "repurpose"
    st.record(root, {"series": "t", "reel": str(reels / "old.mp4"), "status": "scripted"})
    assert st.pick_topic(s, root).kind == "trending"
    with pytest.raises(st.StudioError, match="nothing to make"):
        st.pick_topic(st.Series(name="t", sources=["list"]), root)


def test_script_request_carries_the_brief_and_the_history(root):
    s = st.load_series("real-estate", root)
    text = st.script_request(s, st.Topic(kind="trending"), past=["Rates held in October"])
    assert "Search the web" in text and "Rates held in October" in text
    assert "buy on the decade" in text.lower()
    assert f"{s.words[0]}-{s.words[1]} words" in text


def test_script_check_catches_length_sources_and_directions(root):
    s = st.load_series("ai-tech", root)
    trend = st.Topic(kind="trending")
    assert st.check_script(good_script(), s, trend) == []
    assert any("words" in p for p in st.check_script(good_script(script="Too short."), s, trend))
    assert any("pages it came from" in p for p in st.check_script(good_script(sources=[]), s, trend))
    noisy = good_script(script=SCRIPT + " [pause] and 42 more.", sources=[])
    problems = st.check_script(noisy, s, st.Topic(kind="list", text="x"))
    assert any("stage directions" in p for p in problems)
    assert any("numbers but cites no source" in p for p in problems)


# --------------------------------------------------------------------------
# voice
# --------------------------------------------------------------------------

def test_alignment_becomes_words_with_punctuation_kept():
    words = voice.words_from_alignment(alignment("Buy  on the decade."))
    assert [w.text for w in words] == ["Buy", "on", "the", "decade."]
    assert words[0].start == 0.0 and words[1].start == pytest.approx(0.30)
    assert words[-1].end == pytest.approx(19 * 0.06)
    with pytest.raises(voice.VoiceError, match="line up"):
        voice.words_from_alignment({"characters": ["a"], "character_start_times_seconds": [],
                                    "character_end_times_seconds": [0.1]})


def test_speak_posts_the_script_and_writes_the_audio(tmp_path, monkeypatch):
    monkeypatch.setenv("ELEVENLABS_API_KEY", "placeholder")
    audio = silent_mp3(tmp_path / "s.mp3", 1.5)
    answer = json.dumps({"audio_base64": base64.b64encode(audio).decode(),
                         "alignment": alignment("Hello there friend.")}).encode()
    http = FakeHttp([("/with-timestamps", 200, answer)])
    speech = voice.speak("Hello   there\nfriend.", "VOICE1", tmp_path / "out.mp3", http=http)
    call = http.calls[0]
    assert "/v1/text-to-speech/VOICE1/with-timestamps" in call["url"]
    assert call["headers"]["xi-api-key"] == "placeholder"
    assert json.loads(call["body"])["text"] == "Hello there friend."
    assert [w.text for w in speech.words] == ["Hello", "there", "friend."]
    assert speech.duration >= 1.4 and (tmp_path / "out.mp3").exists()


def test_voice_errors_say_what_to_do(tmp_path, monkeypatch):
    monkeypatch.delenv("ELEVENLABS_API_KEY", raising=False)
    with pytest.raises(voice.VoiceError, match="Never paste it"):
        voice.speak("hi", "V", tmp_path / "x.mp3", http=FakeHttp([]))
    monkeypatch.setenv("ELEVENLABS_API_KEY", "bad")
    with pytest.raises(voice.VoiceError, match="refused the key"):
        voice.speak("hi", "V", tmp_path / "x.mp3", http=FakeHttp([("text-to-speech", 401, b"{}")]))
    plan = json.dumps({"detail": {"code": "subscription_required",
                                  "message": "Instantly cloned voices are not available"}}).encode()
    with pytest.raises(voice.VoiceError, match="Starter plan"):
        voice.speak("hi", "V", tmp_path / "x.mp3", http=FakeHttp([("text-to-speech", 401, plan)]))


def test_clone_sends_the_sample_and_saves_the_id(tmp_path, monkeypatch):
    monkeypatch.setenv("ELEVENLABS_API_KEY", "placeholder")
    sample = tmp_path / "me.mp3"
    silent_mp3(sample, 0.5)
    http = FakeHttp([("/v1/voices/add", 200, b'{"voice_id": "abc123"}')])
    assert voice.clone("Ray", [sample], http=http) == "abc123"
    assert b'name="files"; filename="me.mp3"' in http.calls[0]["body"]
    saved = voice.save_voice(tmp_path / "voice.json", "abc123", "Ray")
    assert voice.load_voice(saved) == "abc123"
    monkeypatch.setenv("ELEVENLABS_VOICE_ID", "override")
    assert voice.load_voice(saved) == "override"


# --------------------------------------------------------------------------
# photos
# --------------------------------------------------------------------------

def test_only_free_licences_are_usable():
    for ok in ["CC BY-SA 4.0", "CC BY 2.0", "CC0", "Public domain", "CC-BY-SA-3.0"]:
        assert photos.usable(ok), ok
    for bad in ["CC BY-NC 4.0", "CC BY-ND 2.0", "", "All rights reserved", "Fair use"]:
        assert not photos.usable(bad), bad


def test_fetch_skips_unfree_files_and_keeps_the_credit(tmp_path):
    def commons(url, body):
        return json.dumps({"query": {"pages": {
            "1": {"index": 1, "title": "File:NC.jpg", "imageinfo": [{
                "thumburl": "https://upload/nc.jpg", "mime": "image/jpeg",
                "descriptionurl": "https://commons/nc",
                "extmetadata": {"LicenseShortName": {"value": "CC BY-NC 2.0"}}}]},
            "2": {"index": 2, "title": "File:Barrie.jpg", "imageinfo": [{
                "thumburl": "https://upload/barrie.jpg", "mime": "image/jpeg",
                "descriptionurl": "https://commons/barrie",
                "extmetadata": {"LicenseShortName": {"value": "CC BY-SA 4.0"},
                                "Artist": {"value": "<a href='x'>Jane Doe</a>"}}}]}}}}).encode()
    http = FakeHttp([("w/api.php", 200, commons), ("upload/barrie", 200, b"\xff" * 4096)])
    paths, credits, notes = photos.fetch_all(["Barrie waterfront"], tmp_path, http=http)
    assert len(paths) == 1 and paths[0].read_bytes() == b"\xff" * 4096
    assert credits[0].author == "Jane Doe" and credits[0].licence == "CC BY-SA 4.0"
    assert not any("upload/nc" in c["url"] for c in http.calls)
    assert "Jane Doe (CC BY-SA 4.0)" in photos.credits_text(credits)


def test_an_unreachable_photo_source_never_fails_the_reel(tmp_path):
    class Down:
        def request(self, *a, **k):
            raise voice.VoiceError("could not reach commons.wikimedia.org")
    paths, credits, notes = photos.fetch_all(["anything"], tmp_path, http=Down())
    assert paths == [] and "drawn instead" in notes[0]


# --------------------------------------------------------------------------
# the draft
# --------------------------------------------------------------------------

def test_metricool_info_is_always_a_draft_with_ai_flags():
    info = st.metricool_info({"title": "T", "caption": "C"}, media_url="https://drive/x",
                             when="2026-12-11T18:00:00", timezone="America/Toronto",
                             networks=["instagram", "tiktok", "youtube", "facebook"])
    assert info["draft"] is True and info["autoPublish"] is False
    assert info["media"] == ["https://drive/x"]
    assert info["instagramData"] == {"type": "REEL", "showReelOnFeed": True, "isAiGenerated": True}
    assert info["tiktokData"]["isAigc"] is True
    assert info["youtubeData"]["type"] == "short" and info["youtubeData"]["isAiGeneratedContent"]
    assert info["facebookData"]["type"] == "REEL"
    assert [p["network"] for p in info["providers"]] == ["instagram", "tiktok", "youtube", "facebook"]


def test_caption_adds_disclaimer_credits_and_deduped_tags(root):
    s = st.load_series("real-estate", root)
    text = st.caption_text({"caption": "Rates held.", "hashtags": ["#RayHomes", "mortgage rates"]},
                           s, "Photos: X by Y (CC0), z")
    assert text.startswith("Rates held.") and "Brokerage" in text and "Photos: X" in text
    assert text.lower().count("#rayhomes") == 1 and "#mortgagerates" in text


# --------------------------------------------------------------------------
# the pipeline
# --------------------------------------------------------------------------

def spec_for(words):
    """A small valid spec over all the words: one scene per ~6s."""
    scenes, i, n = [], 0, len(words)
    while i < n:
        j = i
        while j < n and words[j].start - words[i].start < 6:
            j += 1
        scenes.append({"beat": "hook" if not scenes else "point", "first": i, "camera": "push",
                       "components": [{"id": f"h{i}", "kind": "headline", "text": "Hi", "x": 0.5, "y": 0.5}],
                       "actions": [{"word": i, "target": f"h{i}", "move": "pop"}]})
        i = j
    return {"title": "t", "theme": "space", "scenes": scenes}


class FakeBrain:
    def __init__(self, scripts, specs=None):
        self.scripts, self.specs, self.asked = list(scripts), list(specs or []), []

    def _d(self, payload):
        return SimpleNamespace(payload=payload, usage=lambda: {"model": "fake"})

    def write_script(self, request, *, research=False, style_profile=None):
        self.asked.append(("script", request, research))
        return self._d(self.scripts.pop(0))

    def design_motion(self, request, *, style_profile=None):
        self.asked.append(("motion", request))
        return self._d(self.specs.pop(0))


def fake_tools(brain=None, log=None):
    def render_motion(motion, out):
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
                        "color=c=black:s=108x192:r=30", "-t", str(motion.duration),
                        "-c:v", "libx264", "-pix_fmt", "yuv420p", str(out)], check=True)
        return out

    def render_edl(path, edl, dst):
        dst.write_bytes(b"video")
        return {"qc_clean": True}

    return st.Tools(brain=brain, render_motion=render_motion, render_edl=render_edl,
                    log=log or (lambda m: None))


def test_run_with_the_model_end_to_end_silent(root):
    s = st.load_series("ai-tech", root)
    st.add_topics(root, s.name, ["Desk-sized AI"])
    timed = anim.words_from_script(SCRIPT)
    brain = FakeBrain([good_script(script="Too short."), good_script()],
                      [spec_for(timed), spec_for(timed)])   # a thin spec is asked for again
    job = st.new_job(s, st.pick_topic(s, root), root)
    job = st.run(job, s, root, fake_tools(brain), voice_mode="none", photos=False)

    assert job.status == "ready" and job.stage == "package"
    assert [a[0] for a in brain.asked] == ["script", "script", "motion", "motion"]
    assert "fell short" in brain.asked[1][1]                    # the retry says why
    assert "call-to-action boxes" in brain.asked[2][1]          # layout brief reached the designer
    assert any("rendered anyway" in n for n in job.notes)        # still thin: said so, not hidden
    assert st.read_topics(root, s.name) == []                   # topic consumed
    edl = json.loads(job.file("final.edl.json").read_text())
    assert edl["captions"]["style"] == "chip" and edl["captions"]["words"]
    assert any(o.get("comp") == "cta" for o in edl["overlays"])
    post = json.loads(job.file("post.json").read_text())
    assert post["caption"].startswith("A full AI model") and "#ai" in post["caption"]
    plan = st.publish_plan(job)
    assert plan["drive_upload"]["base64Content"].startswith("sha256:")
    assert plan["info"]["draft"] is True
    assert [r["status"] for r in st.history(root, s.name)] == ["scripted", "ready"]


def test_stopping_before_motion_leaves_the_brief_for_the_designer(root):
    s = st.load_series("ai-tech", root)
    job = st.new_job(s, st.Topic(kind="list", text="x"), root)
    job = st.run(job, s, root, fake_tools(), script=good_script(), voice_mode="none",
                 photos=False, stop_after="photos")
    assert job.stage == "photos" and "Animate these" in job.file("motion-request.md").read_text()


def test_a_job_waits_for_a_spec_when_there_is_no_model_and_resumes(root):
    s = st.load_series("ai-tech", root)
    job = st.new_job(s, st.Topic(kind="list", text="x"), root)
    tools = fake_tools()
    job = st.run(job, s, root, tools, script=good_script(), voice_mode="none", photos=False)
    assert job.stage == "photos" and job.status == "working"
    assert job.file("motion-request.md").exists()

    again = st.Job.load(job.dir)
    timed = anim.words_from_script(SCRIPT)
    again = st.run(again, s, root, tools, spec=spec_for(timed), voice_mode="none")
    assert again.status == "ready"


def test_trending_topics_research_and_clashing_ctas_are_sent_back(root):
    s = st.load_series("ai-tech", root)
    timed = anim.words_from_script(SCRIPT)
    clash = spec_for(timed)
    clash["scenes"][-1]["components"][0].update({"x": 0.3, "y": 0.2})
    brain = FakeBrain([good_script()], [clash, spec_for(timed)])
    job = st.new_job(s, st.Topic(kind="trending"), root)
    job = st.run(job, s, root, fake_tools(brain), voice_mode="none", photos=False)
    assert brain.asked[0][2] is True                             # research on
    assert "under the call-to-action boxes" in brain.asked[-1][1]
    assert job.status == "ready"


def test_cli_studio_topics_next_and_mark(root, capsys):
    assert cli.main(["studio", "topics", "real-estate", "--add", "Barrie in December"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["queue"] == ["Barrie in December"]
    assert cli.main(["studio", "next", "real-estate"]) == 0
    nxt = json.loads(capsys.readouterr().out)
    assert nxt["topic"]["text"] == "Barrie in December" and not nxt["research"]
    s = st.load_series("real-estate", root)
    job = st.new_job(s, st.Topic(kind="list", text="x"), root)
    assert cli.main(["studio", "mark", "--job", str(job.dir), "--status", "drafted",
                     "--note", "https://planner"]) == 0
    assert st.Job.load(job.dir).status == "drafted"
