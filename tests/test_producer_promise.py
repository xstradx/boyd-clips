import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "src"))
import feed_check as fc
import package_case as pc


def concepts(slot="B"):
    c = {"defendant": "the man in blue", "why_click": dict.fromkeys("ABC", "case-specific reason")}
    for k in "ABC":
        c[k] = {"title": f"Man Encounters an Extraordinary Courtroom Event {k}", "angle": f"idea {k}",
                "composition": f"fresh arrangement {k}", "words": "THE LIGHTS WENT OUT",
                "viewer_promise": f"Experience the unusual real event from angle {k}",
                "support": [{"t": 12.0, "detail": "The courtroom loses power mid-hearing", "kind": "visual", "source": "frame12.jpg"}],
                "left_label": "LIGHTS OUT", "right_label": "COURT CONTINUES", "highlight": "OUT",
                "defendant_frame": {}, "boyd_frame": {}, "before_frame": {}, "after_frame": None, "frame": {},
                "picture": {"A": "defendant close", "B": "both faces", "C": "boyd close"}[k],
                "faces": [{"who": "defendant", "t": 12.0, "expression": "wide-eyed", "burst": __file__, "why": "eyes up"}]}
    c["A"].update({"bet": pc.BOYD_QUESTION, "speaker": "boyd", "quote": True, "words": "WHY DID THE LIGHTS GO OUT?", "highlight": "GO OUT?",
                   "support": [{"t": 12.0, "detail": "Boyd asks why the lights went out", "kind": "spoken", "source": "transcript 12 s"}]})
    c["B"]["clash_seen"] = "He shouts over the judge at 12 s"
    c["producer_selection"] = {"slot": slot, "reason": "The unusual event itself is the clearest compelling promise",
        "strongest_alternative": "A tense exchange", "why_not_alternative": "It requires too much context",
        "distinctness": {k: f"idea {k}'s reason to watch" for k in "ABC"}}
    return c


def package(tmp_path, c=None):
    c = c or concepts()
    (tmp_path / "concepts.json").write_text(json.dumps(c))
    (tmp_path / "TITLES.json").write_text(json.dumps(pc.slots(c)))
    (tmp_path / "CASE_FILE.md").write_text("At 12 seconds the lights went out. Source frame12.jpg. Other choice: tense exchange.")
    for k in "ABC":
        (tmp_path / f"{k}.jpg").write_bytes(f"image{k}".encode())
    return c


@pytest.mark.parametrize("chosen", ["B", "C"])
def test_explicit_supported_choice_controls_headline(tmp_path, chosen):
    c = concepts(chosen)
    assert pc.producer_choice(c) == chosen
    pc._write_selected_title(tmp_path, c)
    assert (tmp_path / "TITLE.txt").read_text().strip() == c[chosen]["title"]


def test_legacy_does_not_invent_a_selection_or_replace_existing_title(tmp_path):
    c = concepts(); del c["producer_selection"]
    (tmp_path / "TITLE.txt").write_text("Nathan's selected title\n")
    assert pc.producer_choice(c) is None
    pc._write_selected_title(tmp_path, c)
    assert (tmp_path / "TITLE.txt").read_text() == "Nathan's selected title\n"


@pytest.mark.parametrize("bad", [[], [{"t": -1, "detail": "event"}], [{"t": float("nan"), "detail": "event"}], [{"t": 12}]])
def test_selection_cannot_claim_support_when_missing_or_invalid(bad):
    c = concepts(); c["B"]["support"] = bad
    with pytest.raises(ValueError, match="support"):
        pc.producer_choice(c)


def test_plain_event_is_a_valid_promise():
    c = concepts()
    assert pc.producer_choice(c) == "B"
    assert fc.support_issue(c["B"]) is None
    pc.validate_new_concepts(c)


@pytest.mark.parametrize("field,value", [("source", ""), ("source", None), ("source", 12),
                                         ("kind", ""), ("kind", None), ("kind", "inferred")])
def test_new_work_requires_source_reference_and_observed_evidence_kind(field, value):
    c = concepts(); c["B"]["support"][0][field] = value
    assert fc.support_issue(c["B"])
    with pytest.raises(ValueError, match="support"):
        pc.validate_new_concepts(c)


@pytest.mark.parametrize("concept", ["not an object", ["a line"], 12, None])
def test_nonobject_concept_reports_missing_support_without_crashing(concept):
    assert "object" in fc.support_issue(concept)


@pytest.mark.parametrize("kind", ["spoken", "visual", "audio"])
def test_supported_observation_kinds_are_valid(kind):
    c = concepts(); c["B"]["support"][0]["kind"] = kind
    assert fc.support_issue(c["B"]) is None


def test_concept_example_contains_promise_and_support_for_every_slot():
    assert pc.CONCEPTS_SCHEMA.count('"viewer_promise"') == 3
    assert pc.CONCEPTS_SCHEMA.count('"support"') == 3
    assert pc.CONCEPTS_SCHEMA.count('"source"') == 3
    assert pc.CONCEPTS_SCHEMA.count('"kind"') == 3


@pytest.mark.parametrize("with_concepts", [False, True])
def test_casefile_writer_emits_visual_evidence_contract_before_optional_concepts(tmp_path, monkeypatch, with_concepts,
                                                                                claude_cli_planning):
    review = tmp_path / "case_short_only"; review.mkdir()
    out = pc._package_dir(review)
    monkeypatch.setattr(pc, "_load", lambda r: {"video": "abcdefghijk", "case_key": "abcdefghijk:100",
        "transcript": str(tmp_path / "transcript.json"), "section": str(tmp_path / "source.mp4"), "offset": 90})
    monkeypatch.setattr(pc, "_rival", lambda v: "none known")
    seen = []
    def run(cmd, **kwargs):
        seen.append(kwargs.get("input") or cmd[2])          # the prompt travels on stdin (planning_agent)
        (out / "CASE_FILE.md").write_text("Source: `abcdefghijk`\nCase window: 100-300 source seconds.\n"
            "## Verified visual moments\nNo verified visual moments found in the inspected footage.\n")
        if with_concepts:
            (out / "concepts.json").write_text(json.dumps(concepts()))
        return pc.subprocess.CompletedProcess(cmd, 0, "written", "")
    monkeypatch.setattr(pc.subprocess, "run", run)
    pc.casefile(review, concepts=with_concepts)
    prompt = seen[0]
    assert "Source: `abcdefghijk`" in prompt
    assert "Case window: SOURCE_START-SOURCE_END source seconds." in prompt
    assert "## Verified visual moments" in prompt
    assert "1. **SOURCE_START-SOURCE_END:" in prompt
    assert '- Transcript: "exact spoken quote of at least three words" at SOURCE_TIME.' in prompt
    assert "- Evidence frame: [Frame](<absolute/path/to/inspected-frame.jpg>)." in prompt
    assert "- Evidence clip: [Clip](<absolute/path/to/inspected-clip.mp4>)." in prompt
    assert "no more than 40 seconds" in prompt and "wholly inside this hearing" in prompt
    assert "No verified visual moments found in the inspected footage." in prompt
    assert "Never create a claimed event or an evidence path" in prompt
    assert ("Then write " in prompt) == with_concepts


def test_new_work_cannot_silently_use_legacy_missing_reasoning():
    c = concepts(); del c["producer_selection"]
    assert pc.producer_choice(c) is None
    with pytest.raises(ValueError, match="explicit producer selection"):
        pc.validate_new_concepts(c)
    c = concepts(); del c["C"]["composition"]
    with pytest.raises(ValueError, match="own composition"):
        pc.validate_new_concepts(c)


def test_cold_options_do_not_reveal_the_evidence_or_producer_choice():
    opts = pc._options(concepts())
    assert set(opts) == set("ABC")
    for row in opts.values():
        assert set(row) == {"title", "thumbnail_words", "picture"}
        assert "viewer_promise" not in row and "support" not in row


def mock_cold(monkeypatch, seen):
    def image(ours, title, slot_index, dst, vertical=False):
        seen.append(ours.name)
        dst.write_bytes(b"phone-view")
        return 2
    monkeypatch.setattr(fc, "feed_image", image)
    monkeypatch.setattr(fc, "judge", lambda *a: {"won": False, "pick": 1, "ours_rank": 6,
        "ours_about": "The lights go out", "ours_feel": "surprising", "why_pick": "another idea", "fix": "consider clearer text"})


def verdict():
    return {"delivers_promise": True, "observed": "The real scene is clear", "strongest_opportunity": "The event itself",
            "evidence_concerns": [], "recommendation": "keep", "reason": "The simple event is unusual enough"}


def test_informed_review_receives_actual_pixels_case_and_alternatives_only_requested_slot(tmp_path, monkeypatch):
    package(tmp_path); seen = []; mock_cold(monkeypatch, seen)
    calls = []
    def reviewer(prompt, payload, schema, **kw):
        calls.append((prompt, json.loads(payload), kw))
        return {"B": verdict()}
    res = fc.check_package(tmp_path, "B", producer_reviewer=reviewer)
    assert seen == ["B.jpg"] and len(calls) == 1
    _, data, kw = calls[0]
    assert set(data["requested_images"]) == {"B"}
    assert set(data["alternatives"]) == set("ABC") and "lights went out" in data["case_file"]
    assert data["producer_selection"]["slot"] == "B"
    assert [p.name for p in kw["images"]] == ["B.jpg", "FEED_B.jpg"]
    assert res["B"]["producer_review"]["recommendation"] == "keep" and not res["B"]["won"]


@pytest.mark.parametrize("change", ["image", "promise", "evidence"])
def test_saved_review_goes_stale_when_unrequested_artifact_or_context_changes(tmp_path, monkeypatch, change):
    c = package(tmp_path); mock_cold(monkeypatch, [])
    fc.check_package(tmp_path, "B", producer_reviewer=lambda *a, **k: {"B": verdict()})
    if change == "image":
        (tmp_path / "B.jpg").write_bytes(b"changed image")
    elif change == "promise":
        c["B"]["viewer_promise"] = "a changed promise"
        (tmp_path / "concepts.json").write_text(json.dumps(c))
    else:
        (tmp_path / "CASE_FILE.md").write_text("New evidence contradicts the earlier account")
    res = fc.check_package(tmp_path, "A", producer_reviewer=lambda *a, **k: {"A": verdict()})
    assert res["B"]["status"] == "stale" and res["B"]["producer_review"]["status"] == "stale"


def test_missing_support_records_not_run_without_calling_producer(tmp_path, monkeypatch):
    c = concepts(); c["A"]["support"] = []; package(tmp_path, c); mock_cold(monkeypatch, [])
    res = fc.check_package(tmp_path, "A", producer_reviewer=lambda *a, **k: pytest.fail("unsupported review"))
    assert res["A"]["producer_review"]["status"] == "not_run"


@pytest.mark.parametrize("missing", ["source", "kind"])
def test_incomplete_legacy_support_is_readable_but_informed_review_does_not_run(tmp_path, monkeypatch, missing):
    c = concepts(); del c["A"]["support"][0][missing]
    package(tmp_path, c); mock_cold(monkeypatch, [])
    res = fc.check_package(tmp_path, "A", producer_reviewer=lambda *a, **k: pytest.fail("incomplete support review"))
    assert res["A"]["status"] == "current"
    assert res["A"]["producer_review"]["status"] == "not_run"


def test_requested_missing_image_is_an_error(tmp_path):
    package(tmp_path); (tmp_path / "A.jpg").unlink()
    with pytest.raises(FileNotFoundError, match="requested thumbnail missing"):
        fc.check_package(tmp_path, "A")


def test_low_feed_rank_never_regenerates_or_replaces_other_slots(tmp_path, monkeypatch):
    from boydclips import cover_gen
    c = concepts("C"); review = tmp_path / "review"; review.mkdir(); out = pc._package_dir(review); out.mkdir()
    (out / "B.jpg").write_bytes(b"original B"); (out / "C.jpg").write_bytes(b"original C")
    frames = dict.fromkeys(("A_defendant", "A_boyd", "B_before", "B_after", "C"), "source.png")
    monkeypatch.setattr(pc, "vet", lambda *a, **k: {"failed": []})
    monkeypatch.setattr(pc, "prepare", lambda r: {"concepts": c, "frames": frames, "slots": pc.slots(c)})
    monkeypatch.setattr(pc, "_facecheck", lambda *a: None)
    monkeypatch.setattr(pc.face_gate, "check", lambda *a: {"ok": True})
    made = []
    class Runner:
        def generate(self, job, work):
            made.append(job.out_name); work.mkdir(parents=True); p = work / "made.png"; p.write_bytes(b"new A")
            return {"file": str(p)}
    monkeypatch.setattr(cover_gen, "make_runner", lambda *a: Runner())
    monkeypatch.setattr(cover_gen, "configured_settings", lambda: {})
    monkeypatch.setattr(cover_gen, "normalize", lambda src, dst, size: dst.write_bytes(Path(src).read_bytes()))
    monkeypatch.setattr(fc, "check_package", lambda out, slots: {"A": {"won": False, "ours_rank": 6}})
    monkeypatch.setattr(pc, "_rewrite", lambda *a: pytest.fail("rank-triggered rewrite"))
    pc.generate(review, ["A"])
    assert made == ["A.png"] and (out / "A.jpg").read_bytes() == b"new A"
    assert (out / "B.jpg").read_bytes() == b"original B" and (out / "C.jpg").read_bytes() == b"original C"
    assert (out / "TITLE.txt").read_text().strip() == c["C"]["title"]
