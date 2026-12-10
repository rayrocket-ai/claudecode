"""Animated explainers: script -> scenes, the density budget, props, placement."""

import copy
import json
from pathlib import Path

import pytest

from reelforge.core import animate as anim
from reelforge.core.edl import EDL, CaptionWord, Captions, Segment

SCRIPT = ("This is the smallest computer that runs a full AI model. Inside is one superchip "
          "with 6,144 cores, and they share 128 gigabytes of memory.")


def words():
    return anim.words_from_script(SCRIPT)


def hook_scene():
    return {"beat": "hook", "first": 0, "camera": "push",
            "components": [
                {"id": "head", "kind": "headline", "text": "The smallest [AI] computer"},
                {"id": "line", "kind": "terminal", "text": "the smallest computer", "highlight": "smallest"},
                {"id": "lap", "kind": "laptop"},
                {"id": "mem", "kind": "stack", "layers": ["CPU", "GPU", "RAM"]},
                {"id": "brain", "kind": "icon", "text": "*"},
                {"id": "tag", "kind": "pill", "text": "offline"},
                {"id": "load", "kind": "chart"}],
            "actions": [
                {"word": 0, "target": "head", "move": "type", "then": {"target": "line", "move": "type"}},
                {"word": 3, "target": "lap", "move": "drop", "then": {"target": "mem", "move": "assemble"}},
                {"word": 4, "target": "brain", "move": "pop", "then": {"target": "tag", "move": "rise"}},
                {"word": 6, "target": "mem", "move": "light-up", "then": {"target": "lap", "move": "light-up"}},
                {"word": 8, "target": "load", "move": "draw",
                 "then": {"target": "brain", "move": "glow", "result": "1 box"}},
                {"word": 9, "target": "head", "move": "highlight"},
                {"word": 10, "target": "lap", "move": "pulse"}]}


def proof_scene():
    return {"beat": "proof", "first": 11, "camera": "orbit",
            "components": [
                {"id": "chip", "kind": "chip", "cores": 48},
                {"id": "title", "kind": "headline", "text": "One [superchip]"},
                {"id": "cores", "kind": "counter", "value": 6144},
                {"id": "gb", "kind": "counter", "value": 128},
                {"id": "hbm", "kind": "stack", "layers": ["HBM", "HBM", "HBM", "HBM"]},
                {"id": "b1", "kind": "beam", "from": "chip", "to": "cores"},
                {"id": "b2", "kind": "beam", "from": "hbm", "to": "chip"}],
            "actions": [
                {"word": 11, "target": "chip", "move": "zoom-in", "then": {"target": "title", "move": "type"}},
                {"word": 14, "target": "chip", "move": "explode", "then": {"target": "b1", "move": "draw"}},
                {"word": 16, "target": "chip", "move": "light-up",
                 "then": {"target": "cores", "move": "count", "result": "6,144 cores"}},
                {"word": 18, "target": "hbm", "move": "rise", "then": {"target": "b2", "move": "draw"}},
                {"word": 20, "target": "b2", "move": "connect", "then": {"target": "gb", "move": "count"}},
                {"word": 22, "target": "hbm", "move": "explode", "then": {"target": "chip", "move": "assemble"}},
                {"word": 23, "target": "chip", "move": "orbit"},
                {"word": 24, "target": "gb", "move": "pulse", "then": {"target": "title", "move": "highlight"}}]}


def spec():
    return {"title": "t", "theme": "space", "scenes": [hook_scene(), proof_scene()]}


# --- words -------------------------------------------------------------------

def test_script_timing_is_even_and_breathes_at_full_stops():
    ws = words()
    assert all(b.start > a.start for a, b in zip(ws, ws[1:]))
    assert all(w.end > w.start for w in ws)
    rate = len(ws) / ws[-1].end
    assert 2.8 <= rate <= 4.2                    # "3-4 words a second"
    stop = next(i for i, w in enumerate(ws) if w.text.endswith("."))
    gap = ws[stop + 1].start - ws[stop].end
    assert gap > ws[1].start - ws[0].end         # a breath after the sentence


def test_words_from_an_edit_are_rebased_to_the_span():
    e = EDL(source="/s.mp4", segments=[Segment("s1", 0, 10)],
            captions=Captions(words=[CaptionWord("a", 1.0, 1.4), CaptionWord("b", 5.0, 5.4),
                                     CaptionWord("c", 8.0, 8.5)]))
    ws = anim.words_from_edl(e, 4.0, 9.0)
    assert [(w.text, w.start) for w in ws] == [("b", 1.0), ("c", 4.0)]


# --- building ------------------------------------------------------------------

def test_scenes_tile_the_words_and_take_their_times():
    m = anim.build(spec(), words())
    a, b = m.scenes
    assert (a.first, a.last, b.first, b.last) == (0, 10, 11, len(m.words) - 1)
    assert a.start == 0.0 and a.end == m.words[11].start == b.start
    assert b.end == m.duration
    assert a.three_d and b.three_d


def test_a_key_animations_answer_lands_as_the_act_does():
    m = anim.build(spec(), words())
    acts = [x for x in m.scenes[0].actions if not x.get("micro")]
    act, answer = acts[0], acts[1]
    assert answer["chain"] == act["chain"] and answer.get("answer")
    assert answer["start"] == pytest.approx(act["start"] + act["dur"] * 0.8, abs=1e-3)


def test_every_word_gets_a_tick_and_a_spark():
    m = anim.build(spec(), words())
    micro = [x for s in m.scenes for x in s.actions if x.get("micro")]
    assert len(micro) == 2 * len(m.words)
    assert {x["move"] for x in micro} == {"tick", "spark"}
    # the tick follows what the voice is about: on "superchip" that is the chip
    sc = m.scenes[1]
    t = m.words[14].start
    tick = next(x for x in sc.actions if x.get("micro") and x["move"] == "tick" and x["start"] == t)
    assert tick["target"] == "chip"


def test_first_scene_is_pulled_to_word_zero():
    s = spec()
    s["scenes"][0]["first"] = 2
    m = anim.build(s, words())
    assert m.scenes[0].first == 0 and any("word 0" in n for n in m.notes)


@pytest.mark.parametrize("mutate, message", [
    (lambda s: s["scenes"][0]["actions"].append({"word": 1, "target": "ghost", "move": "pop"}), "ghost"),
    (lambda s: s["scenes"][0]["actions"].append({"word": 1, "target": "lap", "move": "count"}), "does not apply"),
    (lambda s: s["scenes"][1]["actions"].append({"word": 12, "target": "chip", "move": "dim"}), "does not apply"),
    (lambda s: s["scenes"][0]["components"].append({"id": "head", "kind": "pill"}), "unique"),
    (lambda s: s["scenes"][0]["components"].append({"id": "x", "kind": "hologram"}), "unknown kind"),
    (lambda s: s["scenes"][0]["actions"].append(
        {"word": 1, "target": "lap", "move": "pulse", "then": {"target": "lap", "move": "shake"}}), "different"),
    (lambda s: s["scenes"][1]["components"].append({"id": "b3", "kind": "beam", "from": "chip", "to": "nowhere"}),
     "nowhere"),
    (lambda s: s["scenes"][0]["components"].append({"id": "p", "kind": "photo"}), "src"),
    (lambda s: s.update(theme="neon"), "theme"),
])
def test_broken_specs_say_what_is_wrong(mutate, message):
    s = spec()
    mutate(s)
    with pytest.raises(anim.MotionError, match=message):
        anim.build(s, words())


def test_an_action_outside_its_scene_is_pulled_in_with_a_note():
    s = spec()
    s["scenes"][0]["actions"].append({"word": 15, "target": "lap", "move": "shake"})
    m = anim.build(s, words())
    shake = next(x for x in m.scenes[0].actions if x["move"] == "shake")
    assert shake["start"] == m.words[10].start
    assert any("outside the scene" in n for n in m.notes)


def test_photos_are_resolved_and_must_exist(tmp_path):
    (tmp_path / "board.jpg").write_bytes(b"x")
    s = spec()
    s["scenes"][0]["components"].append({"id": "real", "kind": "photo", "src": "board.jpg"})
    m = anim.build(s, words(), base=tmp_path)
    assert anim.image_paths(m) == [str((tmp_path / "board.jpg").resolve())]
    s["scenes"][0]["components"][-1]["layers"] = ["missing.jpg"]
    with pytest.raises(anim.MotionError, match="not found"):
        anim.build(s, words(), base=tmp_path)


# --- the budget ------------------------------------------------------------------

def test_a_dense_spec_passes_the_reference_budget():
    r = anim.check(anim.build(spec(), words()))
    assert r.ok, r.problems
    assert r.share_3d == 1.0
    assert all(s.per_word_min >= anim.ACTIONS_PER_WORD_MIN for s in r.scenes)
    table = r.table()
    assert "key anims" in table and "| 1 | hook |" in table


def test_a_thin_spec_fails_with_the_reasons():
    s = spec()
    s["scenes"][1]["actions"] = s["scenes"][1]["actions"][:1]
    s["scenes"][1]["components"] = s["scenes"][1]["components"][:2]
    r = anim.check(anim.build(s, words()))
    text = " ".join(r.problems)
    assert not r.ok
    assert "key animations" in text and "kinds of move" in text and "components" in text
    assert "actions per word" in text


def test_the_same_move_twice_on_one_component_is_flagged():
    s = spec()
    s["scenes"][0]["actions"].append({"word": 9, "target": "lap", "move": "drop"})
    r = anim.check(anim.build(s, words()))
    assert any("drop on lap" in p for p in r.problems)


def test_beats_may_recur():
    s = spec()
    s["scenes"][0]["actions"].append({"word": 2, "target": "lap", "move": "pulse"})
    assert anim.check(anim.build(s, words())).ok


def test_flat_video_fails_the_3d_share():
    flat = {"scenes": [{"beat": "hook", "first": 0, "components": [
        {"id": "h", "kind": "headline", "text": "flat"}, {"id": "p", "kind": "pill", "text": "x"}],
        "actions": [{"word": 0, "target": "h", "move": "type", "then": {"target": "p", "move": "pop"}}]}]}
    r = anim.check(anim.build(flat, words()))
    assert r.share_3d == 0.0 and any("real 3D" in p for p in r.problems)


def test_a_long_scene_must_be_split():
    long_words = anim.words_from_script(" ".join(["word"] * 60))
    s = {"scenes": [hook_scene() | {"actions": [], "first": 0}]}
    r = anim.check(anim.build(s, long_words))
    assert any("split the beat" in p for p in r.problems)


def test_breakdown_lists_scenes_moves_and_the_table():
    m = anim.build(spec(), words())
    text = anim.breakdown(m)
    assert text.startswith("# Script -> Scenes: t")
    assert "01 HOOK" in text and "02 PROOF" in text
    assert "-> " in text and "[6,144 cores]" in text
    assert "## Density" in text


# --- props and placement ----------------------------------------------------------

def test_props_are_frames_relative_to_each_scene():
    m = anim.build(spec(), words())
    p = anim.props(m, assets={})
    assert p["durationInFrames"] == round(m.duration * anim.FPS)
    s2 = p["scenes"][1]
    assert s2["from"] == round(m.scenes[1].start * anim.FPS)
    assert min(a["from"] for a in s2["actions"]) >= 0
    assert all(a["duration"] >= 2 for s in p["scenes"] for a in s["actions"])
    assert s2["words"][0]["text"] == "Inside" and s2["words"][0]["from"] == 0


def test_props_swap_image_paths_for_staged_names(tmp_path):
    (tmp_path / "a.png").write_bytes(b"x")
    (tmp_path / "b.png").write_bytes(b"x")
    s = spec()
    s["scenes"][0]["components"].append({"id": "real", "kind": "photo", "src": "a.png", "layers": ["b.png"]})
    m = anim.build(s, words(), base=tmp_path)
    names = {path: f"img-{i}.png" for i, path in enumerate(anim.image_paths(m))}
    comp = next(c for c in anim.props(m, assets=names)["scenes"][0]["components"] if c["id"] == "real")
    assert comp["src"] == "img-0.png" and comp["layers"] == ["img-1.png"]


def test_place_as_card_or_full(tmp_path):
    e = EDL(source="/s.mp4", segments=[Segment("s1", 0, 20)])
    video = tmp_path / "x-animate.mp4"
    card = anim.place(e, video, 4.0, 10.0, "card")
    ov = card.overlays[-1]
    assert (ov.comp, ov.at, ov.dur, ov.anchor) == ("card", 4.0, 10.0, "tr")
    assert ov.asset == str(video.resolve()) and e.overlays == []
    full = anim.place(e, video, 15.0, 10.0, "full")
    assert full.broll[-1].dur == 5.0             # clamped to the edit
    with pytest.raises(anim.MotionError):
        anim.place(e, video, 19.9, 5.0, "card")


def test_render_command_is_silent_h264(tmp_path):
    cmd = anim.render_cmd(tmp_path, tmp_path / "p.json", tmp_path / "pub", tmp_path / "o.mp4",
                          browser=None)
    assert cmd[4:6] == ["src/index.ts", "Animate"]
    assert "--muted" in cmd and "--codec=h264" in cmd


def test_load_spec_accepts_a_fenced_block():
    text = "here you go\n```json\n" + json.dumps(spec()) + "\n```"
    assert anim.load_spec(text)["title"] == "t"
    with pytest.raises(anim.MotionError):
        anim.load_spec("{nope")


def test_schema_moves_and_kinds_match_the_engine():
    item = anim.MOTION_SCHEMA["properties"]["scenes"]["items"]
    kinds = item["properties"]["components"]["items"]["properties"]["kind"]["enum"]
    moves = item["properties"]["actions"]["items"]["properties"]["move"]["enum"]
    assert set(kinds) == set(anim.KINDS)
    assert set(moves) == set(anim.MOVES)
    assert set(anim.ONLY_ON) <= set(anim.MOVES)


def test_the_composition_knows_every_move():
    state = (Path(anim.__file__).parent.parent / "remotion" / "src" / "animate" / "state.ts").read_text()
    for move in anim.MOVES + anim.MICRO:
        assert f"'{move}'" in state, move
    parts = (Path(anim.__file__).parent.parent / "remotion" / "src" / "animate" / "parts.tsx").read_text()
    for kind in anim.KINDS:
        assert f"'{kind}'" in parts or kind == "beam", kind


# --- the CLI, with the brain faked ---------------------------------------------------

def test_cli_retries_once_with_the_budget_problems(tmp_path, monkeypatch, capsys):
    from reelforge import cli
    from reelforge.core import agent

    monkeypatch.setenv("REELFORGE_ROOT", str(tmp_path))
    asks = []
    thin = spec()
    thin["scenes"][1]["actions"] = thin["scenes"][1]["actions"][:1]

    def fake(self, request, *, style_profile=None):
        asks.append(request)
        return agent.Decision(payload=thin if len(asks) == 1 else spec(), model="m")

    monkeypatch.setattr(agent.Brain, "design_motion", fake)
    rc = cli.main(["animate", "--script", SCRIPT, "--outdir", str(tmp_path), "--name", "x"])
    report = json.loads(capsys.readouterr().out)
    assert rc == 0 and report["ok"] is True and len(asks) == 2
    assert "1 superchip" not in asks[0] and "  0 " in asks[0]          # numbered words
    assert "fell short" in asks[1] and "key animations" in asks[1]
    assert (tmp_path / "x-animate.json").exists()
    assert "## Density" in (tmp_path / "x-animate.md").read_text()


def test_cli_refuses_to_render_below_the_budget(tmp_path, monkeypatch, capsys):
    from reelforge import cli

    monkeypatch.setenv("REELFORGE_ROOT", str(tmp_path))
    thin = spec()
    thin["scenes"][1]["actions"] = []
    path = tmp_path / "thin.json"
    path.write_text(json.dumps(thin))
    rc = cli.main(["animate", "--script", SCRIPT, "--spec", str(path), "--render",
                   "--outdir", str(tmp_path)])
    out = capsys.readouterr()
    assert rc == 1 and "below the density budget" in out.err
    assert not list(tmp_path.glob("*.mp4"))


def test_cli_place_needs_an_edit(tmp_path, capsys):
    from reelforge import cli
    assert cli.main(["animate", "--script", SCRIPT, "--place", "card"]) == 2
    assert "--place needs --edl" in capsys.readouterr().err


def test_a_wrapping_headline_near_the_top_is_kept_on_screen():
    from reelforge.core import animate as a
    two = {"id": "h", "kind": "headline", "text": "THE CATCH: [TRUST]", "y": 0.1}
    one = {"id": "h", "kind": "headline", "text": "[GOAL]", "y": 0.5}
    assert a.headline_height(two) > 1.8 * a.headline_height({"text": "[GOAL]"})
    assert "moved" in a._keep_in_frame(two) and two["y"] - a.headline_height(two) / 2 >= a.FRAME_MARGIN
    assert a._keep_in_frame(one) is None and one["y"] == 0.5
