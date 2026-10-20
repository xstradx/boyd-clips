"""tools/package_case.py - three angles, the method Nathan approved 2026-09-29 ("fire, i need
every future thumbnail to come out like this ... kill the older version")."""
import importlib.util
import json
from pathlib import Path
import pytest

ROOT = Path(__file__).resolve().parents[1]


def _mod():
    spec = importlib.util.spec_from_file_location("package_case", ROOT / "tools" / "package_case.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


F = {"t": 100.0, "box": [0, 0, 640, 360]}
CONCEPTS = {"defendant": "the young man in the red polo",
            "A": {"angle": "the moment", "title": "20-Year-Old Handcuffed in the Middle of His Hearing",
                  "words": "PLACE THE HANDCUFFS ON HIM", "highlight": "HANDCUFFS ON HIM", "quote": True,
                  "defendant_frame": F, "boyd_frame": F, "defendant_look": "stunned", "boyd_look": "finger raised"},
            "B": {"angle": "before / after", "title": "He Walked Into Court Free and Left in Handcuffs",
                  "left_label": "WALKED IN FREE", "right_label": "LEFT IN CUFFS", "before_frame": F,
                  "after_frame": F, "after_detail": "silver cuffs, deputy walking him out"},
            "C": {"angle": "the fact", "title": "20 Years Old and Testing Positive for Cocaine and Meth on Probation",
                  "words": "COCAINE AND METH", "frame": F, "look": "blank stare"},
            "why_click": {"A": "x", "B": "x", "C": "x"}}
FRAMES = {k: f"{k}.png" for k in ("A_defendant", "A_boyd", "B_before", "B_after", "C")}


def test_package_dir_drops_short_only(tmp_path):
    m = _mod()
    assert m._package_dir(tmp_path / "2023-07-18_x_1_short_only").name == "2023-07-18_x_1_package"


def test_three_angles_are_three_pitches():
    m = _mod()
    s = m.slots(CONCEPTS)
    assert len({v["title"] for v in s.values()}) == 3 and len({v["thumb_text"] for v in s.values()}) == 3
    b = m._briefs(CONCEPTS, FRAMES)
    assert str(m.WINNER) in b["A"][0] and b["A"][2] == "“PLACE THE HANDCUFFS ON HIM”"   # quoted line
    assert "before/after split" in b["B"][1] and "LEFT IN CUFFS" in b["B"][1]
    assert "stark close-up" in b["C"][1] and "COCAINE AND METH" in b["C"][1]
    for _inputs, brief, _text in b.values():
        assert "never redraw" in brief and "never place her in the courtroom" in brief


def test_b_without_a_consequence_frame_is_the_defendant_alone():
    m = _mod()
    b = m._briefs(CONCEPTS, {**FRAMES, "B_after": None})["B"]
    assert "ONE person only" in b[1] and str(m.WINNER) in b[0]


def test_old_copy_examples_are_not_in_the_active_writer():
    m = _mod()
    for stale in ("THEN THIS IS YOUR ATTORNEY", "SPRAY-PAINTED HER RIMS", "THAT'S NOT A MISTAKE"):
        assert stale not in m.WORDS_RULES
    src = (ROOT / "tools/package_case.py").read_text(encoding="utf-8")
    # New proposals have no fixed roles. Existing explicit question plans keep accuracy checks.
    for bet in ("A BOYD'S QUESTION", "B THE CLASH", "C THE FACT"):
        assert bet not in src
    assert "No slot has a mandatory question, clash, fact, speaker or composition" in src
    assert "A plain incident can be the strongest" not in src


def test_run_after_render_writes_package_note(tmp_path, monkeypatch):
    m = _mod()
    review = tmp_path / "2023-07-18_x_1"
    review.mkdir()
    monkeypatch.setattr(m, "casefile", lambda r: None)
    monkeypatch.setattr(m, "prepare", lambda r: {"concepts": CONCEPTS, "frames": {}, "slots": m.slots(CONCEPTS)})
    plan = m.run_after_render(review, "x:1", "x", tmp_path / "s.mp4", 0.0)
    note = (review / "PACKAGE.txt").read_text(encoding="utf-8")
    assert "WALKED IN FREE / LEFT IN CUFFS" in note and "COCAINE AND METH" in note and "--only A" in note
    assert json.loads((review / "package_input.json").read_text())["case_key"] == "x:1"
    assert plan["slots"]["C"]["title"].startswith("20 Years Old")


# Nathan 2026-10-01 on B "BEST SNEAKER STORE / IN THE WORLD": "if there was person that's never seen a court
# clip before they should be able to understand what the video is AND want to watch it" - for every thumbnail.
def _critic(scores, calls):
    def ask(prompt, opts):
        calls.append(opts)
        assert "never seen a court" in prompt and "about" in prompt
        return {k: {"about": f"guess {k}", "score": scores[k], "reason": "r"} for k in opts}
    return ask


def _pkg(tmp_path, concepts=CONCEPTS):
    review = tmp_path / "2023-07-18_x_1_short_only"
    review.mkdir()
    out = tmp_path / "2023-07-18_x_1_package"
    out.mkdir()
    (out / "concepts.json").write_text(json.dumps(concepts), encoding="utf-8")
    return review, out


def test_stranger_check_keeps_the_lower_score_and_is_not_rerun_on_the_same_words(tmp_path):
    m = _mod()
    _review, out = _pkg(tmp_path)
    calls = []
    critics = [("claude", _critic({"A": 8, "B": 9, "C": 7}, calls)), ("grok", _critic({"A": 9, "B": 4, "C": 8}, calls))]
    c = json.loads((out / "concepts.json").read_text())
    res = m.stranger_check(out, c, critics)
    assert res["failed"] == [] and res["advisory_low"] == ["B"] and res["scores"]["B"]["score"] == 4 and res["scores"]["B"]["reason"].startswith("[grok")
    # every slot is also judged with no title (2026-10-01 birthday captions passed only because the title explained them)
    assert any("title" not in call["B"] for call in calls) and any("title" in call["B"] for call in calls)
    assert calls[0]["B"]["picture"].startswith("two panels") and calls[0]["B"]["thumbnail_words"] == "WALKED IN FREE LEFT IN CUFFS"
    saved = json.loads((out / "concepts.json").read_text())
    assert saved["stranger_check"]["failed"] == [] and saved["stranger_check"]["advisory_low"] == ["B"]
    assert m.stranger_check(out, saved, critics)["scores"] == saved["stranger_check"]["scores"] and len(calls) == 4   # 2 critics x 2 views
    saved["B"]["right_label"] = "LEFT IN HANDCUFFS"                      # only the changed slot is judged again
    m.stranger_check(out, saved, critics)
    assert len(calls) == 8 and set(calls[-1]) == {"B"}


def test_low_ratings_do_not_rewrite_the_selected_words(tmp_path, monkeypatch):
    m = _mod()
    review, out = _pkg(tmp_path)
    rewrites = []

    def rewrite(r, failed, res):
        rewrites.append(failed)
        c = json.loads((out / "concepts.json").read_text())
        c["B"]["left_label"], c["B"]["right_label"] = "TOLD THE JUDGE", "HE'D FAIL"
        (out / "concepts.json").write_text(json.dumps(c), encoding="utf-8")

    monkeypatch.setattr(m, "_rewrite", rewrite)
    seen = []

    def critic(prompt, opts):
        if "B" in opts:
            seen.append(opts["B"]["thumbnail_words"])
        b = 8 if "JUDGE" in (opts.get("B") or {}).get("thumbnail_words", "") else 3
        return {k: {"about": "x", "score": 8 if k != "B" else b, "reason": "r"} for k in opts}

    res = m.vet(review, critics=[("claude", critic)])
    assert rewrites == [] and res["failed"] == [] and res["advisory_low"] == ["B"]
    assert seen[-1] == "WALKED IN FREE LEFT IN CUFFS"


def test_generate_holds_a_slot_that_still_fails(tmp_path, monkeypatch):
    m = _mod()
    review, _out = _pkg(tmp_path)
    monkeypatch.setattr(m, "vet", lambda r, want="ABC", critics=None: {"failed": ["B"], "scores": {}})
    import pytest
    from boydclips.cover_gen import FakeRunner
    with pytest.raises(SystemExit, match="HELD B"):
        m.generate(review, ["B"], runner=FakeRunner())


def test_writer_and_critic_use_current_direction_without_old_phrase_lists():
    from boydclips import locked_packaging as lp
    m = _mod()
    assert "Nathan's current request" in lp.CLICK_PROMPT
    assert "specific reason to watch" in lp.CLICK_PROMPT or "what makes you curious" in lp.CLICK_PROMPT
    for prompt in (lp.CLICK_PROMPT, lp.TITLE_PROMPT, m.WORDS_RULES):
        assert "BEST SNEAKER STORE" not in prompt and "BOUGHT IT FROM KIDS" not in prompt


def test_low_ratings_never_start_a_rewrite_loop(tmp_path, monkeypatch):
    m = _mod()
    review, out = _pkg(tmp_path)
    rewrites = []

    def rewrite(r, failed, res):
        rewrites.append(failed)
        c = json.loads((out / "concepts.json").read_text())
        c["B"]["title"] += " Again"
        (out / "concepts.json").write_text(json.dumps(c), encoding="utf-8")

    monkeypatch.setattr(m, "_rewrite", rewrite)
    res = m.vet(review, critics=[("claude", _critic({"A": 8, "B": 3, "C": 8}, []))])
    assert rewrites == [] and res["failed"] == [] and res["advisory_low"] == ["B"]



# Nathan 2026-10-01: "fix the titles from now just better ctr ... judge Boyd shouldn't necessarily be front of title
# but you could put her in tags and description". Made advice on 2026-10-12 (creative-restrictions repair): noted in the
# result's "advisory", never a hold and never a rewrite.
def test_a_title_opening_with_judge_boyd_is_advice_without_a_hold_or_rewrite(tmp_path, monkeypatch):
    m = _mod()
    c = json.loads(json.dumps(CONCEPTS))
    c["A"]["title"] = "Judge Boyd Had a 20-Year-Old Handcuffed in the Middle of His Hearing"
    review, out = _pkg(tmp_path, c)
    asked = []

    def rewrite(r, failed, res):
        asked.append(failed)
        cc = json.loads((out / "concepts.json").read_text())
        cc["A"]["title"] = "20-Year-Old Handcuffed in the Middle of His Hearing"
        (out / "concepts.json").write_text(json.dumps(cc), encoding="utf-8")

    monkeypatch.setattr(m, "_rewrite", rewrite)
    res = m.vet(review, critics=[("claude", _critic({"A": 9, "B": 9, "C": 9}, []))])
    assert asked == [] and res["failed"] == [] and res["judge_first"] == ["A"] and res["advisory"]["judge_first"] == ["A"]
    assert "opens with Judge Boyd" in m.advisory_notes(res)["A"][0]
    assert set(m.advisory_notes(res)) == {"A"}                                      # B and C open with the person: no note
    cc = json.loads((out / "concepts.json").read_text())                          # control: the same title without it
    cc["A"]["title"] = "20-Year-Old Handcuffed in the Middle of His Hearing"
    (out / "concepts.json").write_text(json.dumps(cc), encoding="utf-8")
    control = m.vet(review, critics=[("claude", _critic({"A": 9, "B": 9, "C": 9}, []))])
    assert control["judge_first"] == [] and m.advisory_notes(control) == {} and control["failed"] == []


def test_title_direction_explains_the_audience_without_old_winners():
    from boydclips import locked_packaging as lp
    assert "Lead with the person" in lp.TITLE_LEAD
    assert "not a saved phrase" in lp.TITLE_LEAD


def test_a_slot_the_owner_rejected_fails_until_its_words_change(tmp_path, monkeypatch):
    """Robbery C passed the critic at 7; Nathan: "C is kinda weak it doesn't make sense"."""
    m = _mod()
    c = json.loads(json.dumps(CONCEPTS))
    c["owner_rejected"] = {"C": {"words": "COCAINE AND METH", "why": "kinda weak it doesn't make sense"}}
    review, out = _pkg(tmp_path, c)
    told = []

    def rewrite(r, failed, res):
        told.append((failed, res["owner_rejected"]))
        cc = json.loads((out / "concepts.json").read_text())
        cc["C"]["words"] = "USED METH ON PROBATION"
        (out / "concepts.json").write_text(json.dumps(cc), encoding="utf-8")

    monkeypatch.setattr(m, "_rewrite", rewrite)
    res = m.vet(review, critics=[("claude", _critic({"A": 9, "B": 9, "C": 9}, []))], rounds=1)
    assert told == [(["C"], {"C": "kinda weak it doesn't make sense"})] and res["failed"] == []


def test_a_repack_folder_still_keeps_the_defendants_name_off_every_title(tmp_path):
    """tools/repackage.py writes the name into package_input.json (no manifest.json in a repack folder)."""
    import pytest
    m = _mod()
    review = tmp_path / "repack_x_1"
    review.mkdir()
    (review / "package_input.json").write_text(json.dumps({"case": {"defendant_name": "Andrew Garcia"}}))
    c = json.loads(json.dumps(CONCEPTS))
    c["B"]["title"] = "Andrew Garcia Walked Into Court Free and Left in Handcuffs"
    with pytest.raises(ValueError, match="defendant's name"):
        m._guard(c, review)


# Nathan 2026-10-01: "look at judge boyds face it looks all uncanny" - "make sure that never happens to any
# thumbnail pls". Every generated image passes boydclips.face_gate or is made again; after FACE_TRIES it is held.
def _generate_with(m, monkeypatch, tmp_path, verdicts):
    from boydclips import cover_gen, llm
    monkeypatch.setattr(llm, "model_vision_enabled", lambda: True)  # injected legacy face verdicts only
    review, out = _pkg(tmp_path)
    frames = {k: str(tmp_path / f"{k}.png") for k in ("A_defendant", "A_boyd", "B_before", "B_after", "C")}
    monkeypatch.setattr(m, "vet", lambda r, want="ABC", critics=None: {"failed": [], "scores": {}})
    monkeypatch.setattr(m, "prepare", lambda r: {"concepts": CONCEPTS, "frames": frames, "slots": m.slots(CONCEPTS)})
    monkeypatch.setattr(m, "_facecheck", lambda out, plan: None)

    class Runner:
        uses_model_vision = False
        def generate(self, job, work):
            work.mkdir(parents=True, exist_ok=True)
            (work / "x.png").write_bytes(b"png")
            return {"file": str(work / "x.png"), "images_generated_total": 1}

    monkeypatch.setattr(cover_gen, "make_runner", lambda settings: Runner())
    monkeypatch.setattr(cover_gen, "configured_settings", lambda: {})
    monkeypatch.setattr(cover_gen, "normalize", lambda src, dst, size: Path(dst).write_bytes(b"jpg"))
    seen = iter(verdicts)
    monkeypatch.setattr(m.face_gate, "check", lambda gen, sources: next(seen))
    m.generate(review, ["A"])
    return out


def test_an_uncanny_face_is_made_again_and_the_real_one_kept(tmp_path, monkeypatch):
    m = _mod()
    bad = {"ok": False, "faces": [], "why": "Judge Boyd: airbrushed"}
    out = _generate_with(m, monkeypatch, tmp_path, [bad, {"ok": True, "faces": [], "why": ""}])
    assert (out / "A.jpg").is_file() and (out / "A.try1.jpg").is_file()
    log = json.loads((out / "FACE_GATE.json").read_text())
    assert [g["ok"] for g in log["A"]] == [False, True]


def test_faces_that_stay_uncanny_hold_the_slot(tmp_path, monkeypatch):
    m = _mod()
    bad = {"ok": False, "faces": [], "why": "Judge Boyd: airbrushed"}
    out = _generate_with(m, monkeypatch, tmp_path, [bad] * m.FACE_TRIES)
    assert not (out / "A.jpg").exists() and len(json.loads((out / "FACE_GATE.json").read_text())["A"]) == m.FACE_TRIES


def test_the_brief_asks_for_crisp_unchanged_faces():
    m = _mod()
    # v1 asked to keep faces soft and made them blurry; the brief now asks for crisp, unchanged faces
    assert "keep the frame's soft" not in m.HEAD and "never blurry or soft" in m.HEAD and "eye colour" in m.HEAD


def test_a_blurry_face_fails_the_gate_by_measurement(tmp_path, monkeypatch):
    """Nathan 2026-10-01 on the softened remake: "look how blurry it is". The critic missed it; the measure does not."""
    from boydclips import face_gate
    import importlib
    fg = importlib.reload(face_gate)                         # the real check, not the suite-wide stub
    from boydclips import llm
    monkeypatch.setattr(llm, "model_vision_enabled", lambda: True)  # supplied local stub backend

    class OK:
        def complete(self, *a, **k):
            return {"faces": [{"who": "Judge Boyd", "same_person": True, "natural": True, "note": ""}]}

    monkeypatch.setattr(fg, "face_sharpness", lambda p: [25])
    v = fg.check(tmp_path / "x.jpg", [], backend=OK())
    assert not v["ok"] and "blurry" in v["why"]
    monkeypatch.setattr(fg, "face_sharpness", lambda p: [535])
    assert fg.check(tmp_path / "x.jpg", [], backend=OK())["ok"]


def test_generation_preflight_precedes_advice_frames_and_paid_runner(tmp_path, monkeypatch):
    from boydclips import llm
    m = _mod()
    review, out = _pkg(tmp_path)
    accepted = out / "A.jpg"
    accepted.write_bytes(b"accepted original art")
    before = (out / "concepts.json").read_bytes()
    monkeypatch.setattr(llm, "model_vision_enabled", lambda: False)
    monkeypatch.setattr(llm, "thumbnail_generation_enabled", lambda: False)
    def forbidden(*args, **kwargs):
        pytest.fail("unavailable route reached critics, frame prep or runner")
    monkeypatch.setattr(m, "vet", forbidden)
    monkeypatch.setattr(m, "prepare", forbidden)
    result = m.generate(review, ["A"])
    assert result["generation_status"] == "generation_pending" and result["images_generated_total"] == 0
    assert accepted.read_bytes() == b"accepted original art" and (out / "concepts.json").read_bytes() == before
    assert "native image-tool handoff" in json.loads((out / "PENDING.json").read_text())["reason"]
    assert not (out / "FACE_GATE.json").exists()


def test_optional_advice_does_not_call_models_or_relax_rejections(tmp_path, monkeypatch):
    from boydclips import llm
    m = _mod()
    review, out = _pkg(tmp_path)
    monkeypatch.setattr(llm, "build_backend", lambda *a, **k: pytest.fail("optional advice called a model"))
    result = m.vet(review)
    assert result["scores"] == {} and result["advisory_status"] == "not_requested"
    assert result["failed"] == [] and "structural_only" in result["source_validation"]
    c = json.loads((out / "concepts.json").read_text())
    c["owner_rejected"] = {"A": {"words": c["A"]["words"], "why": "Nathan rejected this exact copy"}}
    c["C"]["title"] = "x" * 71
    (out / "concepts.json").write_text(json.dumps(c), encoding="utf-8")
    result = m.vet(review)
    assert result["failed"] == ["A", "C"] and result["scores"] == {}


def test_unknown_face_review_preserves_longform_candidate_and_existing_art(tmp_path, monkeypatch):
    from boydclips import cover_gen
    m = _mod()
    review, out = _pkg(tmp_path)
    accepted = out / "A.jpg"
    accepted.write_bytes(b"accepted original art")
    old_titles = out / "TITLES.json"
    old_titles.write_text('{"A":"accepted existing title"}')
    frames = {k: str(tmp_path / f"{k}.png") for k in ("A_defendant", "A_boyd", "B_before", "B_after", "C")}
    monkeypatch.setattr(m, "vet", lambda *a, **k: {"failed": [], "scores": {}})
    monkeypatch.setattr(m, "prepare", lambda *a: {"concepts": CONCEPTS, "frames": frames, "slots": m.slots(CONCEPTS)})
    monkeypatch.setattr(cover_gen, "normalize", lambda src, dst, size: Path(dst).write_bytes(b"candidate image fixture"))
    monkeypatch.setattr(m.face_gate, "check", lambda *a: pytest.fail("disabled generation called vision face review"))
    class Safe:
        uses_model_vision = False
        calls = 0
        def generate(self, job, work):
            self.calls += 1
            work.mkdir(parents=True, exist_ok=True)
            file = work / "output.png"
            file.write_bytes(b"local fake candidate")
            return {"file": str(file), "images_generated_total": 1}
    runner = Safe()
    result = m.generate(review, ["A"], runner=runner)
    assert runner.calls == 1 and result["generation_status"] == "generated_review_pending"
    assert Path(result["candidates"]["A"]["file_path"]).is_file()
    assert result["candidates"]["A"]["face_review"]["ok"] is None
    assert accepted.read_bytes() == b"accepted original art"
    assert old_titles.read_text() == '{"A":"accepted existing title"}'
    assert json.loads((out / "FACE_GATE.json").read_text())["A"][0]["ok"] is None
