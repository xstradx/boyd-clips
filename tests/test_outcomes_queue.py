"""`boyd outcomes` and `boyd queue` (holes 7 and 8, 2026-09-28).

Every check has a positive and a negative control: a thing that must be found
and a look-alike that must not be.
"""
import datetime as dt
import json
from pathlib import Path

import pytest

from boydclips import cover_gen, outcomes, post_queue, readiness
from boydclips.state import Store

TODAY = dt.date(2026, 9, 28)


def _write(path: Path, data) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(data if isinstance(data, str) else json.dumps(data), encoding="utf-8")
    return path


def _manifest(case_key="vidAAAAAAAA:100", *, pairs=None, cuts=4, thumb_mode=None, status="candidate",
              docket="2026-09-01", total=80.0, banger=None, longform=True, editorial=None, short_path=None):
    beats = [{"role": "hook", "speaker": "boyd"}, {"role": "turn", "speaker": "defendant"},
             {"role": "payoff", "speaker": "boyd"}]
    thumb = {"mode": thumb_mode or "direct_gen", "generation_status": None}
    case = {"start_s": float(case_key.rpartition(":")[2]), "end_s": 900.0}
    if banger is not None:
        case["banger"] = {"score": banger, "flavour": "caught_lie"}
    short = {"file_path": short_path, "title": "S", "edit_plan": {"beats": beats, "segments": [[0, 1]] * cuts}}
    if editorial:
        short["editorial_status"] = editorial
    return {"status": status, "total_score": total, "source": {"docket_date": docket}, "case": case,
            "short_editor": {"case_key": case_key},
            "packaging": {"packaging_pairs": pairs or [], "cover_text": "WHAT?",
                          "click_check": {"scores": {"A": {"score": 7}, "B": {"score": 5}}}},
            "outputs": {"short": short, "thumbnail": thumb,
                        "longform": {"file_path": "long.mp4", "title": "L"} if longform else None}}


def _folder(root: Path, name: str, manifest: dict | None = None, **files) -> Path:
    d = root / "out" / "review" / name
    d.mkdir(parents=True, exist_ok=True)
    (d / "short.mp4").write_bytes(b"x")
    if manifest is not None:
        _write(d / "manifest.json", manifest)
    for fname, data in files.items():
        _write(d / fname.replace("__", "-").replace("_json", ".json").replace("_md", ".md"), data)
    return d


# ------------------------------------------------------------------ fetch

def test_counters_parse_and_malformed_output_is_an_error():
    def runner(args):
        if "--get-comments" in args:
            return "37\n"
        return "1500|3|40|20260920|48\n"
    got = outcomes.counters("abcdefghijk", runner, page=lambda v: "no counter here")
    assert got == {"views": 1500, "comments": 37, "likes": 40, "upload_date": "20260920", "duration_s": 48}
    bad = outcomes.counters("abcdefghijk", lambda a: "ERROR: Sign in to confirm you're not a bot", page=lambda v: None)
    assert "error" in bad and "views" not in bad


def test_comment_total_reads_page_counter_before_counting():
    page = '..."contextualInfo":{"runs":[{"text":"1.2K"}]...'
    calls = []
    assert outcomes.comment_total("v", lambda a: calls.append(a) or "5", page=lambda v: page) == 1200
    assert calls == []                                    # the page answered; nothing downloaded
    assert outcomes.comment_total("v", lambda a: "5\n", page=lambda v: "") == 5


def test_ytdlp_runner_forces_utf8(monkeypatch):
    seen = {}

    class R:
        stdout = ""
    monkeypatch.setattr(outcomes.subprocess, "run", lambda cmd, **kw: seen.update(kw) or R())
    outcomes._ytdlp_runner("yt-dlp")(["--version"])
    assert seen["env"]["PYTHONUTF8"] == "1"


# ---------------------------------------------------------------- linking

VIDEOS = [{"video_id": "LONGaaaaaaa", "title": "Judge Boyd Asks Why", "kind": "longform"},
          {"video_id": "SHORTbbbbbb", "title": "Why? #Shorts", "kind": "short"},
          {"video_id": "OTHERccccc_", "title": "Some old video", "kind": "longform"}]


def test_link_by_receipt_title_and_registry_with_negative_controls(tmp_path):
    _folder(tmp_path, "A", _manifest(pairs=[{"label": "B", "title": "Judge Boyd Asks Why"}]),
            UPLOAD__RESULT_json={"video_id": "SHORTbbbbbb"})
    # A note that merely mentions the Short must lose to A's receipt.
    _folder(tmp_path, "B", _manifest(), notes_md="compare with SHORTbbbbbb")
    _folder(tmp_path, "C", _manifest(pairs=[{"label": "A", "title": "Some old video, remastered"}]))
    links = outcomes.link_folders(tmp_path / "out" / "review", VIDEOS, {})
    assert links["SHORTbbbbbb"] == {"folder": "A", "how": "id in UPLOAD-RESULT.json"}
    assert links["LONGaaaaaaa"]["folder"] == "A" and links["LONGaaaaaaa"]["how"].startswith("title")
    assert "OTHERccccc_" not in links                     # near-miss title is not a link
    forced = outcomes.link_folders(tmp_path / "out" / "review", VIDEOS, {"SHORTbbbbbb": {"folder": "C"}})
    assert forced["SHORTbbbbbb"]["folder"] == "C"


def test_hashtags_do_not_break_title_match():
    assert outcomes._norm("Why? #Shorts") == outcomes._norm("Why")
    assert outcomes._norm("Why not") != outcomes._norm("Why")


# --------------------------------------------------------------- features

def test_features_from_manifest_and_unknowns_stay_none(tmp_path):
    pairs = [{"label": "A", "title": "Title A", "thumbnail_text": "SO WHY?"},
             {"label": "C", "title": "Title C", "thumbnail_text": "NO NAMES"}]
    d = _folder(tmp_path, "F", _manifest(pairs=pairs, cuts=6, banger=8))
    f = outcomes.features(tmp_path, d, live_title="Title C")
    assert f["case_key"] == "vidAAAAAAAA:100"
    assert (f["banger_score"], f["banger_flavour"]) == (8, "caught_lie")
    assert f["short_cuts"] == 6
    assert (f["opening_beat"], f["ending_beat"]) == ("hook/boyd", "payoff/boyd")
    assert (f["title_label"], f["thumbnail_text"]) == ("C", "NO NAMES")
    assert f["cover_text"] == "WHAT?" and f["click_scores"] == {"A": 7, "B": 5}
    empty = outcomes.features(tmp_path, _folder(tmp_path, "2026-09-01_vidBBBBBBBB_50", {"status": "x"}))
    assert empty["case_key"] == "vidBBBBBBBB:50"          # recovered from the folder name
    assert all(empty[k] is None for k in ("banger_score", "short_cuts", "title_label", "click_scores"))


def test_banger_from_docket_cache_inside_window_only(tmp_path):
    _write(tmp_path / "work" / "vidAAAAAAAA" / "bangers.json",
           {"bangers": [{"start_s": 150, "score": 9, "flavour": "argues_back"},
                        {"start_s": 5000, "score": 10, "flavour": "other_hearing"}]})
    assert outcomes.banger_for(tmp_path, "vidAAAAAAAA:100", 100.0, 900.0) == {"score": 9, "flavour": "argues_back"}
    assert outcomes.banger_for(tmp_path, "vidAAAAAAAA:3000", 3000.0, 3500.0) is None


# ------------------------------------------------------ studio + A/B results

def _studio(root, vid, **extra):
    return _write(root / "state" / "studio" / f"{vid}.json", {
        "video_id": vid, "captured_at": "2026-09-28T12:00:00", "average_view_percentage": 61.5,
        "retention": [{"t_s": 0, "pct": 100}, {"t_s": 30, "pct": 58}, {"t_s": 45, "pct": 40}], **extra})


def test_run_merges_studio_and_writes_ab_results(tmp_path):
    _folder(tmp_path, "A", _manifest(), UPLOAD__RESULT_json={"video_id": "SHORTbbbbbb"})
    _write(tmp_path / "state" / "outcomes.jsonl", "\n".join(json.dumps(
        {**v, "views": 1000, "comments": 4, "likes": 10, "upload_date": "20260918", "duration_s": 50,
         "fetched_at": "2026-09-28T09:00:00"}) for v in VIDEOS) + "\n")
    _studio(tmp_path, "SHORTbbbbbb", test_compare={
        "status": "winner", "kind": "title", "winner": "B", "ended_at": "2026-09-27",
        "variants": [{"label": "A", "title": "Old A", "watch_time_share_pct": 30.1},
                     {"label": "B", "title": "Won B", "watch_time_share_pct": 45.0},
                     {"label": "C", "title": "Lost C", "watch_time_share_pct": 24.9}]})
    _studio(tmp_path, "LONGaaaaaaa", test_compare={"status": "running", "winner": "A", "variants": [{"label": "A"}]})
    _write(tmp_path / "state" / "studio" / "OTHERccccc_.json", {"video_id": "someone_else", "average_view_percentage": 99})
    before = (tmp_path / "state" / "outcomes.jsonl").read_text(encoding="utf-8")

    result = outcomes.run(tmp_path, fetch=False, today=TODAY)

    assert (tmp_path / "state" / "outcomes.jsonl").read_text(encoding="utf-8") == before   # --no-fetch appends nothing
    rows = {r["video_id"]: r for r in result["rows"]}
    assert rows["SHORTbbbbbb"]["studio_average_view_percentage"] == 61.5
    assert rows["SHORTbbbbbb"]["studio_retention_at_30s_pct"] == 58
    assert rows["SHORTbbbbbb"]["views_per_day"] == 100.0
    assert "studio_average_view_percentage" not in rows["OTHERccccc_"]                 # mislabelled file ignored
    res = json.loads(result["packaging_results"].read_text(encoding="utf-8"))
    assert [a["title"] for a in res["approved"]] == ["Won B"]
    assert sorted(r["title"] for r in res["rejected"]) == ["Lost C", "Old A"]
    assert all(a["video_id"] == "SHORTbbbbbb" for a in res["approved"] + res["rejected"])  # running test not written
    text = result["report"].read_text(encoding="utf-8")
    assert "won by B \"Won B\"" in text and "AVP 61.5%" in text


def test_fetch_appends_ledger_and_stops_each_tab_at_since(tmp_path):
    dates = {"SHORTbbbbbb": "20260920", "LONGaaaaaaa": "20260921", "OTHERccccc_": "20240101"}
    calls = []

    def runner(args):
        url = args[-1]
        if url.endswith("/shorts"):
            return "SHORTbbbbbb\tWhy? #Shorts\n"
        if url.endswith("/videos"):
            return "LONGaaaaaaa\tJudge Boyd Asks Why\nOTHERccccc_\tSome old video\nNEVERddddd_\tOlder still\n"
        vid = url.rsplit("=", 1)[1]
        calls.append(vid)
        return f"100|0|5|{dates.get(vid, '20230101')}|60\n"
    result = outcomes.run(tmp_path, fetch=True, since="2026-09-01", runner=runner, page=lambda v: "",
                          pause=0, today=TODAY, log=lambda s: None)
    assert "NEVERddddd_" not in calls                     # tab passed --since at OTHER; no read after it
    lines = (tmp_path / "state" / "outcomes.jsonl").read_text(encoding="utf-8").splitlines()
    assert {json.loads(l)["video_id"] for l in lines} == {"SHORTbbbbbb", "LONGaaaaaaa", "OTHERccccc_"}
    report = result["report"].read_text(encoding="utf-8")
    assert "Judge Boyd Asks Why" in report and "Some old video" not in report   # older than --since


def test_feature_findings_wait_for_enough_videos():
    rows = [{"kind": "short", "review_folder": f"f{i}", "views_per_day": float(i), "short_cuts": i % 5,
             "banger_flavour": "caught_lie" if i % 2 else "argues_back"} for i in range(10)]
    few = outcomes.feature_findings(rows[:3], "short")
    assert len(few) == 1 and "comparisons start at" in few[0]
    many = "\n".join(outcomes.feature_findings(rows, "short"))
    assert "`short_cuts`" in many and "`banger_flavour`" in many
    longs = "\n".join(outcomes.feature_findings([{**r, "kind": "longform"} for r in rows], "longform"))
    assert "`short_cuts`" not in longs                  # the Short's edit says nothing about the long-form


# ------------------------------------------------------------------ queue

@pytest.fixture
def ready_ok(monkeypatch):
    """Stand in for a generated + reviewed cover_gen set; the real gate is covered below."""
    monkeypatch.setattr(readiness, "_require_publishable_thumbnails", lambda data: None)


def _gen(**kw):
    m = _manifest(thumb_mode=cover_gen.MODE, **kw)
    m["outputs"]["thumbnail"]["generation_status"] = cover_gen.GENERATED
    return m


def test_queue_orders_by_banger_then_rivals_then_freshness(tmp_path, ready_ok):
    _folder(tmp_path, "low", _gen(case_key="vidLLLLLLLL:1", banger=6, docket="2026-09-20"))
    _folder(tmp_path, "old", _gen(case_key="vidOOOOOOOO:1", banger=9, docket="2026-05-01"))
    _folder(tmp_path, "new", _gen(case_key="vidNNNNNNNN:1", banger=9, docket="2026-09-01"))
    rival = _gen(case_key="vidRRRRRRRR:1", banger=9, docket="2026-09-25")
    rival["case"]["competitor_lead"] = {"original_source_verified": True}
    _folder(tmp_path, "rival", rival)
    _folder(tmp_path, "shortonly", _gen(case_key="vidSSSSSSSS:1", banger=5, longform=False))
    q, out = post_queue.run(tmp_path)
    assert [r["folder"] for r in q["ready"]] == ["new", "old", "rival", "low", "shortonly"]
    text = out.read_text(encoding="utf-8")
    assert "long-form, then Short (related = long)" in text and "Short only" in text


def test_queue_excludes_posted_and_rejected_but_not_thumbnail_verdicts(tmp_path, ready_ok):
    _folder(tmp_path, "posted", _gen(case_key="vidPPPPPPPP:1"), UPLOAD__RESULT_json={"video_id": "SHORTbbbbbb"})
    _folder(tmp_path, "posted_variant_b3", _gen(case_key="vidPPPPPPPP:1"))       # same case, other render
    _write(tmp_path / "state" / "outcomes.jsonl", json.dumps({**VIDEOS[1], "views": 1}) + "\n")
    _folder(tmp_path, "ledger", _gen(case_key="vidJJJJJJJJ:1"))
    store = Store(tmp_path / "state" / "pipeline.db")
    store.record_decision("vidJJJJJJJJ:1", "rejected", "cut is wrong")
    store.close()
    _folder(tmp_path, "status", _gen(case_key="vidTTTTTTTT:1", status="REJECTED - caption error"))
    _folder(tmp_path, "x_do-not-post", _gen(case_key="vidXXXXXXXX:1"))
    _folder(tmp_path, "edit", _gen(case_key="vidEEEEEEEE:1", editorial="NEEDS_USER_REEDIT"))
    _folder(tmp_path, "verdict", _gen(case_key="vidVVVVVVVV:1"))
    _folder(tmp_path, "thumbonly", _gen(case_key="vidHHHHHHHH:1"))
    _write(tmp_path / "docs" / "verdicts" / "v.md",
           "- `verdict`: do not post this one\n- N9 in `thumbnail thumbonly` he rejects B and C\n")
    q = post_queue.build(tmp_path)
    assert {r["folder"] for r in q["posted"]} == {"posted", "posted_variant_b3"}
    assert {r["folder"] for r in q["rejected"]} == {"ledger", "status", "x_do-not-post", "verdict"}
    assert [r["folder"] for r in q["ready"]] == ["thumbonly"]
    assert [r["folder"] for r in q["blocked"]] == ["edit"]     # editorially rejected Short: blocked, not ready


def test_queue_uses_the_real_thumbnail_gate(tmp_path):
    _folder(tmp_path, "old_recipe", _manifest(thumb_mode="direct_gen"))
    _folder(tmp_path, "pending", _manifest(thumb_mode=cover_gen.MODE))
    unreviewed = _gen(case_key="vidUUUUUUUU:1")          # "generated" but no receipts or review
    _folder(tmp_path, "unreviewed", unreviewed)
    q = post_queue.build(tmp_path)
    why = {r["folder"]: r["why"] for r in q["blocked"]}
    assert q["ready"] == []
    assert "not generated by cover_gen" in why["old_recipe"]
    assert "pending generation" in why["pending"]
    assert why["unreviewed"] and "pending" not in why["unreviewed"]
