"""Canonical footage-first bodycam system: positive and negative controls.

Runnable under pytest, and standalone via `python tests/test_bodycam_system.py`
(this checkout's default interpreter has no pytest). Every control is a
deterministic offline assertion - no network, no downloads, no records requests.
"""
from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

import bodycam_system as bs  # noqa: E402


def test_identity_separation_and_name_free():
    ctx = bs.fixture_context()
    n100 = bs.incident_identity(ctx, ["austin-pd"], number="100")
    n101 = bs.incident_identity(ctx, ["austin-pd"], number="101")
    assert n100["incident_id"] != n101["incident_id"]
    assert n100["basis"] == "agency+number"
    d1 = bs.incident_identity(ctx, ["austin-pd"], date="2024-04-27", location="7905 San Felipe")
    d2 = bs.incident_identity(ctx, ["austin-pd"], date="2024-04-28", location="7905 San Felipe")
    d3 = bs.incident_identity(ctx, ["austin-pd"], date="2024-04-27", location="7906 San Felipe")
    assert d1["incident_id"] != d2["incident_id"]      # different date
    assert d1["incident_id"] != d3["incident_id"]      # different location
    assert d1["basis"] == "agency+date+location"
    # The canonical core carries agency/date/location only - no subject name to leak.
    assert set(d1["core"]) == {"basis", "agencies", "date", "location"}


def test_url_duplicate_collapse():
    aliases = ["https://www.youtube.com/watch?v=abc123XYZ",
               "https://youtu.be/abc123XYZ",
               "https://www.youtube.com/shorts/abc123XYZ",
               "https://m.youtube.com/embed/abc123XYZ"]
    assert len(bs.media_ids(aliases)) == 1
    assert len(bs.media_ids(["https://youtu.be/aaa111", "https://youtu.be/bbb222"])) == 2

    records: dict[str, dict] = {}
    ctx = bs.fixture_context()
    identity = bs.incident_identity(ctx, ["austin-pd"], date="2024-04-27", location="alias case")
    record = bs._ensure(records, ctx, identity, "Fixture shooting", ["austin-pd"])
    review = bs.fixture_review(
        identity={"agencies": ["Austin Police Department"], "date": "2024-04-27",
                  "location": "alias case"},
        recordings=[bs.fixture_recording("a", "https://www.youtube.com/watch?v=aaa111",
                                         officer="Officer A"),
                    bs.fixture_recording("a-dupe", "https://youtu.be/aaa111",
                                         officer="Officer A")])
    bs._apply_review(record, review)
    assert record["evidence"]["camera_angles"] == 1


def test_911_is_audio_not_a_camera_angle():
    records: dict[str, dict] = {}
    ctx = bs.fixture_context()
    identity = bs.incident_identity(ctx, ["austin-pd"], date="2024-04-27", location="audio case")
    record = bs._ensure(records, ctx, identity, "Fixture shooting", ["austin-pd"])
    review = bs.fixture_review(
        identity={"agencies": ["Austin Police Department"], "date": "2024-04-27",
                  "location": "audio case"},
        recordings=[bs.fixture_recording("a", "https://www.youtube.com/watch?v=aaa111"),
                    bs.fixture_recording("call", "https://example.org/911", "OTHER"),
                    bs.fixture_recording("int", "https://example.org/int", "INTERVIEW_VIDEO")])
    bs._apply_review(record, review)
    record["evidence"]["recording_types"]["911"] = 1
    assert record["evidence"]["camera_angles"] == 1
    assert record["evidence"]["recording_types"]["911"] == 1


def _seed(ctx, records, agency, date, location, title, *, angles=2, links=True):
    identity = bs.incident_identity(ctx, [agency], date=date, location=location)
    record = bs._ensure(records, ctx, identity, title, [agency])
    record["evidence"]["camera_angles"] = angles
    if links:
        record["evidence"]["access"] = {
            "state": "PUBLIC", "blocked": False,
            "links": ["https://example.org/%s" % identity["incident_id"]]}
    return record


def _snapshot(root: Path, filename: str, revision: float, text: str, *,
              item_type: str = "agentMessage", include_page: bool = True,
              has_more: bool = False) -> Path:
    directory = root / "state" / "texas_case_scout" / "monitor" / "snapshots"
    directory.mkdir(parents=True, exist_ok=True)
    payload = {
        "thread": {"id": "thread-1", "updatedAt": revision},
        "turns": [{"id": "turn-1", "items": [{"type": item_type, "id": item_type, "text": text}]}],
    }
    if include_page:
        payload["page"] = {"hasMore": has_more, "order": "newest_first"}
    path = directory / filename
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


def _cluster_text(incident_key: str, title: str, text: str) -> str:
    return ("```tx-bodycam-monitor-v1\n" + json.dumps({
        "type": "TX_BODYCAM_MONITOR_V1",
        "incidents": [{"incident_key": incident_key, "title": title, "text": text, "score": None}],
    }) + "\n```")


def test_monitor_leads_separate_no_leads_from_malformed(tmp_path):
    ctx = bs.Context(bs.load_config(), tmp_path, "2026-10-07T00:00:00+00:00")
    _snapshot(tmp_path, "ordinary.json", 10, "Ordinary conversation with no payload.")
    _snapshot(tmp_path, "malformed.json", 20,
              "```tx-bodycam-monitor-v1\n{\"type\":\"TX_BODYCAM_MONITOR_V1\",\"incidents\":[\n```")
    _snapshot(tmp_path, "user.json", 30, _cluster_text("hpd:1", "User lead", "shooting"),
              item_type="userMessage")
    result = bs._collect_monitor_leads(ctx)
    assert result["no_leads"] == 1
    assert result["malformed"] == 1
    assert result["leads"] == {}


def test_monitor_latest_revision_replaces_older_claim(tmp_path):
    ctx = bs.Context(bs.load_config(), tmp_path, "2026-10-07T00:00:00+00:00")
    _snapshot(tmp_path, "z-older.json", 100,
              _cluster_text("hpd:102878926", "Old title", "Old obsolete text"))
    _snapshot(tmp_path, "a-newer.json", 200,
              _cluster_text("hpd:102878926", "New title", "New current text"))
    result = bs._collect_monitor_leads(ctx)
    lead = result["leads"]["hpd:102878926"]
    assert lead["title"] == "New title"
    assert lead["text"] == "New current text"
    assert "Old obsolete text" not in lead["text"]
    assert lead["last_seen"] == "a-newer"


def test_monitor_rejects_incomplete_snapshot(tmp_path):
    ctx = bs.Context(bs.load_config(), tmp_path, "2026-10-07T00:00:00+00:00")
    _snapshot(tmp_path, "truncated.json", 10, _cluster_text("hpd:7", "T", "shooting"),
              has_more=True)
    result = bs._collect_monitor_leads(ctx)
    assert result["rejected_snapshots"] == 1
    assert result["leads"] == {}


def test_monitor_report_urls_are_untrusted_and_chatgpt_excluded(tmp_path):
    ctx = bs.Context(bs.load_config(), tmp_path, "2026-10-07T00:00:00+00:00")
    text = ("[Official](https://agency.example/incident?utm_source=chatgpt.com) "
            "[ChatGPT](https://chatgpt.com/share/123)\n" + _cluster_text("hpd:8", "T", "shooting"))
    _snapshot(tmp_path, "urls.json", 10, text)
    lead = bs._collect_monitor_leads(ctx)["leads"]["hpd:8"]
    assert lead["report_urls"] == ["https://agency.example/incident"]


def test_texas_action_preference_and_routine_rejection():
    ctx = bs.fixture_context()
    records: dict[str, dict] = {}
    tx_gun = _seed(ctx, records, "hpd", "2026-01-01", "1 Main",
                   "Officer-involved shooting in Houston")
    other_gun = _seed(ctx, records, "denver", "2026-01-01", "2 Main",
                      "Officer-involved shooting in Denver")
    tx_dwi = _seed(ctx, records, "hpd", "2026-01-02", "3 Main", "DWI arrest on traffic stop")
    bs.finalize(ctx, records)
    assert tx_gun["shortlist"]["rank"] == 1                          # Texas cached target first
    assert other_gun["shortlist"]["rank"] == 3                        # non-Texas target below
    assert tx_gun["shortlist"]["rank"] < other_gun["shortlist"]["rank"]
    assert tx_dwi["shortlist"]["eligible"] is False                   # routine excluded
    assert tx_dwi["status"] == bs.REJECTED


def test_no_readiness_from_sums_then_explicit_readiness(tmp_path):
    ctx = bs.fixture_context()
    records: dict[str, dict] = {}
    record = _seed(ctx, records, "austin-pd", "2024-05-01", "sum case",
                   "Gunfire; eleven body cameras, 39 minutes", angles=11)
    record["evidence"]["recording_types"] = {"bodycam": 11}
    record["evidence"]["source_inventory"]["agency_channel_uploads"] = 11
    record["claims"].append({"kind": "THIRD_PARTY_TITLE", "value": "178K views",
                             "views": 178079, "trusted": False})
    bs.finalize(ctx, records)
    assert record["status"] != bs.READY
    assert record["status"] == bs.UNVERIFIED

    ready: dict[str, dict] = {}
    rec = _seed(ctx, ready, "austin-pd", "2024-05-02", "ready case",
                "Armed confrontation, reviewed", angles=3)
    probe = tmp_path / "ready-probe.json"
    sync = tmp_path / "ready-sync.json"
    probe.write_text(json.dumps({"recording_ids": ["cam-0", "cam-1"]}), encoding="utf-8")
    sync.write_text(json.dumps({"recording_ids": ["cam-0", "cam-1"]}), encoding="utf-8")
    rec["readiness_evidence"].append({"source": "t.json", "review": bs.fixture_story_review(
        agencies=["Austin Police Department"], date="2024-05-02", location="ready case",
        playback_evidence=str(probe), sync_evidence=str(sync))})
    bs.finalize(ctx, ready)
    assert rec["status"] == bs.READY


def test_incomplete_evidence_retained():
    ctx = bs.fixture_context()
    records: dict[str, dict] = {}
    rec = _seed(ctx, records, "austin-pd", "2024-05-03", "incomplete case",
                "Shooting; playback not checked", angles=2)
    rec["evidence"]["inspected_media"].append({
        "recording_id": "camera-one", "recording_type": "bodycam", "coverage": "EXCERPT",
        "event_match": "MATCHED", "duration_seconds": 180, "access": "PUBLIC_PAGE"})
    rec["evidence"]["known_gaps"].append({"kind": "NO_PLAYBACK_EVIDENCE",
                                          "detail": "playback never checked",
                                          "action": "LOCAL_PLAYBACK_CHECK", "queries": []})
    rec["readiness_evidence"].append({"source": "t.json", "review": bs.fixture_story_review(
        agencies=["Austin Police Department"], date="2024-05-03", location="incomplete case",
        playback_status="NOT_CHECKED")})
    bs.finalize(ctx, records)
    assert rec["status"] == bs.ACTIONABLE
    assert any(g["kind"] == "NO_PLAYBACK_EVIDENCE" for g in rec["evidence"]["known_gaps"])


def test_access_blocked_single_camera():
    ctx = bs.fixture_context()
    records: dict[str, dict] = {}
    rec = _seed(ctx, records, "hpd", "2024-09-19", "cavalcade",
                "Officer-involved shooting, age gated", angles=1)
    rec["evidence"]["access"] = {"state": "ACCESS_BLOCKED", "blocked": True,
                                 "blocked_cameras": 1, "links": ["https://example.org/gated"]}
    bs.finalize(ctx, records)
    assert rec["status"] == bs.BLOCKED


def test_unchanged_suppression(tmp_path):
    ctx = bs.fixture_context()
    seeded: dict[str, dict] = {}
    _seed(ctx, seeded, "hpd", "2026-01-01", "1 Main", "Officer-involved shooting in Houston")

    first = bs.fixture_context("2026-01-01T00:00:00+00:00", out_root=tmp_path)
    ledger_one = bs.finalize(first, {k: v for k, v in seeded.items()})
    alerts_one = bs.compute_alerts(first, ledger_one, force_baseline=False)

    second = bs.fixture_context("2027-06-06T12:00:00+00:00", out_root=tmp_path)
    ledger_two = bs.finalize(second, {k: v for k, v in seeded.items()})
    alerts_two = bs.compute_alerts(second, ledger_two, force_baseline=False)

    assert alerts_one["is_baseline"] is True
    assert alerts_two["is_baseline"] is False
    assert alerts_two["new_incident_count"] == 0
    assert alerts_two["changed_alert_count"] == 0
    assert ledger_one[0]["fingerprint"] == ledger_two[0]["fingerprint"]


def test_fingerprint_ignores_cosmetic_changes_but_alerts_material_evidence(tmp_path):
    ctx = bs.fixture_context("2026-01-01T00:00:00+00:00", out_root=tmp_path)
    records: dict[str, dict] = {}
    rec = _seed(ctx, records, "hpd", "2026-01-01", "fingerprint case",
                "Officer-involved shooting, initial title", angles=1)
    rec["evidence"]["inspected_media"].append({
        "recording_id": "cam-1", "recording_type": "bodycam", "camera_id": "BWL-1",
        "coverage": "EXCERPT", "event_match": "MATCHED", "duration_seconds": 120,
        "access": "PUBLIC_PAGE"})
    ledger_one = bs.finalize(ctx, copy.deepcopy(records))
    bs.compute_alerts(ctx, ledger_one, force_baseline=False)

    cosmetic = copy.deepcopy(records)
    row = next(iter(cosmetic.values()))
    row["title"] = "Officer-involved shooting, renamed title"
    row["identity"]["source_keys"] = ["renamed", "reordered", "alias"]
    row["shortlist"]["rank"] = 0
    ledger_two = bs.finalize(ctx, cosmetic)
    alerts_two = bs.compute_alerts(ctx, ledger_two, force_baseline=False)
    assert alerts_two["changed_alert_count"] == 0

    material = copy.deepcopy(records)
    row = next(iter(material.values()))
    row["evidence"]["inspected_media"][0]["coverage"] = "FULL"
    ledger_three = bs.finalize(ctx, material)
    alerts_three = bs.compute_alerts(ctx, ledger_three, force_baseline=False)
    assert alerts_three["changed_alert_count"] == 1


def test_readiness_requires_existing_nonempty_receipts_with_recording_ids(tmp_path):
    ctx = bs.fixture_context("2026-01-01T00:00:00+00:00", out_root=tmp_path)
    records: dict[str, dict] = {}
    rec = _seed(ctx, records, "hpd", "2026-01-01", "receipt case",
                "Officer-involved shooting", angles=2)
    missing = bs.fixture_story_review(
        agencies=["Houston Police Department"], date="2026-01-01", location="receipt case",
        playback_evidence=str(tmp_path / "missing-probe.json"),
        sync_evidence=str(tmp_path / "missing-sync.json"))
    rec["readiness_evidence"].append({"source": "missing.json", "review": missing})
    bs.finalize(ctx, records)
    assert rec["status"] != bs.READY

    probe = tmp_path / "probe.json"
    sync = tmp_path / "sync.json"
    probe.write_text("", encoding="utf-8")
    sync.write_text(json.dumps({"recording_ids": ["cam-0", "cam-1"]}), encoding="utf-8")
    empty = copy.deepcopy(missing)
    empty["playback"]["evidence_path"] = str(probe)
    empty["sync"]["evidence_path"] = str(sync)
    records = {}
    rec = _seed(ctx, records, "hpd", "2026-01-01", "receipt case",
                "Officer-involved shooting", angles=2)
    rec["readiness_evidence"].append({"source": "empty.json", "review": empty})
    bs.finalize(ctx, records)
    assert rec["status"] != bs.READY

    probe.write_text(json.dumps({"recording_ids": ["cam-0", "cam-1"]}), encoding="utf-8")
    valid = copy.deepcopy(missing)
    valid["playback"]["evidence_path"] = str(probe)
    valid["sync"]["evidence_path"] = str(sync)
    records = {}
    rec = _seed(ctx, records, "hpd", "2026-01-01", "receipt case",
                "Officer-involved shooting", angles=2)
    rec["readiness_evidence"].append({"source": "valid.json", "review": valid})
    bs.finalize(ctx, records)
    assert rec["status"] == bs.READY


def test_readiness_requires_positive_explicit_numeric_durations(tmp_path):
    ctx = bs.fixture_context("2026-01-01T00:00:00+00:00", out_root=tmp_path)
    probe = tmp_path / "probe.json"
    sync = tmp_path / "sync.json"
    probe.write_text(json.dumps({"recording_ids": ["cam-0", "cam-1"]}), encoding="utf-8")
    sync.write_text(json.dumps({"recording_ids": ["cam-0", "cam-1"]}), encoding="utf-8")
    for declared, unique in ((0, 900), (600, "900"), (None, 900)):
        review = bs.fixture_story_review(
            agencies=["Houston Police Department"], date="2026-01-01", location="duration case",
            declared=declared, unique=unique, playback_evidence=str(probe),
            sync_evidence=str(sync))
        records: dict[str, dict] = {}
        rec = _seed(ctx, records, "hpd", "2026-01-01", "duration case",
                    "Officer-involved shooting", angles=2)
        rec["readiness_evidence"].append({"source": "duration.json", "review": review})
        bs.finalize(ctx, records)
        assert rec["status"] != bs.READY


def test_actionable_requires_inspected_matching_positive_duration_media():
    ctx = bs.fixture_context()
    records: dict[str, dict] = {}
    rec = _seed(ctx, records, "hpd", "2026-01-01", "actionable case",
                "Officer-involved shooting", angles=1)
    bs.finalize(ctx, records)
    assert rec["status"] == bs.UNVERIFIED

    rec["evidence"]["inspected_media"].append({
        "recording_id": "unmatched", "recording_type": "bodycam", "coverage": "EXCERPT",
        "event_match": "UNMATCHED", "duration_seconds": 120, "access": "PUBLIC_PAGE"})
    bs.finalize(ctx, records)
    assert rec["status"] == bs.UNVERIFIED

    rec["evidence"]["inspected_media"].append({
        "recording_id": "zero-duration", "recording_type": "bodycam", "coverage": "EXCERPT",
        "event_match": "MATCHED", "duration_seconds": 0, "access": "PUBLIC_PAGE"})
    bs.finalize(ctx, records)
    assert rec["status"] == bs.UNVERIFIED

    rec["evidence"]["inspected_media"].append({
        "recording_id": "valid", "recording_type": "bodycam", "coverage": "EXCERPT",
        "event_match": "MATCHED", "duration_seconds": 120, "access": "PUBLIC_PAGE"})
    rec["evidence"]["inspected_media"] = [
        item for item in rec["evidence"]["inspected_media"] if item["recording_id"] == "valid"]
    bs.finalize(ctx, records)
    assert rec["status"] == bs.ACTIONABLE


def test_ranking_prefers_inspected_partial_footage_over_raw_angles_and_tie_breaks_on_cameras():
    ctx = bs.fixture_context()
    records: dict[str, dict] = {}
    tx_partial = _seed(ctx, records, "hpd", "2026-01-01", "partial case",
                       "Officer-involved shooting", angles=1)
    tx_partial["evidence"]["inspected_media"].append({
        "recording_id": "partial", "recording_type": "bodycam", "coverage": "EXCERPT",
        "event_match": "MATCHED", "duration_seconds": 120, "access": "PUBLIC_PAGE"})
    other_raw = _seed(ctx, records, "denver", "2026-01-01", "raw case",
                      "Officer-involved shooting", angles=10)
    _seed(ctx, records, "hpd", "2026-01-02", "routine case", "DWI traffic stop", angles=5)
    unknown = _seed(ctx, records, "austin-pd", "2026-01-03", "unknown case",
                    "Headline pending classification", angles=5)
    bs.finalize(ctx, records)
    assert tx_partial["shortlist"]["rank"] == 0
    assert other_raw["shortlist"]["rank"] == 3
    assert unknown["shortlist"]["eligible"] is False

    ordered = sorted((r for r in records.values() if r["shortlist"]["eligible"]),
                     key=bs._shortlist_key)
    assert ordered[0]["identity"]["location"] == "partial case"

    records = {}
    one = _seed(ctx, records, "hpd", "2026-01-01", "one cam", "Officer-involved shooting", angles=1)
    two = _seed(ctx, records, "hpd", "2026-01-01", "two cam", "Officer-involved shooting", angles=2)
    for rec in (one, two):
        rec["evidence"]["inspected_media"].append({
            "recording_id": rec["identity"]["location"], "recording_type": "bodycam",
            "coverage": "EXCERPT", "event_match": "MATCHED", "duration_seconds": 120,
            "access": "PUBLIC_PAGE"})
    bs.finalize(ctx, records)
    ordered = sorted((r for r in records.values() if r["shortlist"]["eligible"]),
                     key=bs._shortlist_key)
    assert ordered[0]["identity"]["location"] == "two cam"


def test_homicide_division_and_in_custody_death_do_not_self_classify_as_homicide():
    assert bs.classify("Homicide Division investigating an in-custody death")["class"] != \
        "HOMICIDE_INVESTIGATION"
    assert bs.classify("Homicide investigation opened after a body was found")["class"] == \
        "HOMICIDE_INVESTIGATION"


def test_offline_build_and_replay(tmp_path):
    first = bs.build(root=ROOT, out_root=tmp_path, now="2026-10-07T00:00:00+00:00")
    second = bs.build(root=ROOT, out_root=tmp_path, now="2026-10-09T00:00:00+00:00")
    assert first["alerts"]["is_baseline"] is True
    assert second["alerts"]["new_incident_count"] == 0
    assert second["alerts"]["changed_alert_count"] == 0
    assert len(second["ledger"]) > 1000
    top = sorted((r for r in second["ledger"] if r["shortlist"]["eligible"]),
                 key=bs._shortlist_key)
    assert top and top[0]["state"] == "TX"
    assert all(not (r["state"] != "TX" and r["shortlist"]["rank"] == 0)
               for r in second["ledger"])


def test_rejected_slcpd_stays_rejected(tmp_path):
    result = bs.build(root=ROOT, out_root=tmp_path, now="2026-10-07T00:00:00+00:00")
    slcpd = [r for r in result["ledger"]
             if r["identity"]["date"] == "2022-08-14" and r["identity"]["agencies"]
             and "Salt Lake" in r["identity"]["agencies"][0]]
    assert slcpd, "the rejected SLCPD incident must be present as a historical example"
    assert slcpd[0]["status"] == bs.REJECTED
    assert slcpd[0]["rejection"]["kind"] == "EDITORIAL_HISTORICAL"


def test_selftest_passes():
    assert bs.selftest() == 0


def test_generic_dashboard_is_not_an_incident():
    assert not bs.is_target(bs.classify("How To Use The Officer Involved Shooting Dashboard"))
    assert bs.is_target(bs.classify("Officer involved shooting at 8820 Westheimer"))


def test_unidentified_upload_does_not_prove_camera():
    ctx = bs.fixture_context()
    identity = bs.incident_identity(ctx, ["austin-pd"], number="unknown-camera")
    record = bs._ensure({}, ctx, identity, "Shooting", ["austin-pd"])
    recording = bs.fixture_recording("anonymous", "https://youtu.be/unknownCam")
    recording["camera_id"] = None
    recording["officer_id"] = None
    bs._apply_review(record, bs.fixture_review(identity=identity, recordings=[recording]))
    assert record["evidence"]["camera_angles"] == 0


def test_monitor_identity_retains_agency():
    ctx = bs.fixture_context()
    identity = bs._monitor_slug_identity(ctx, "san-antonio-pd:2026-07-16:800-hammond-avenue")
    record = bs._ensure({}, ctx, identity, "Shooting", [])
    bs._derive_state(ctx, record)
    assert record["state"] == "TX"


def test_reviewed_number_merges_cached_multiple_video_alias_but_not_single():
    ctx = bs.fixture_context()
    records = {}
    numbered = bs._ensure(records, ctx, bs.incident_identity(ctx, ["hpd"], number="123"), "Shooting", ["hpd"])
    numbered["provenance"]["reviewed"].append({"ref": "review"})
    bs._add_cached_links(numbered, ["https://youtu.be/aaa", "https://youtu.be/bbb"])
    alias = bs._ensure(records, ctx, bs.incident_identity(ctx, ["hpd"], date="2026-04-26", location="Freeway"), "Shooting", ["hpd"])
    bs._add_cached_links(alias, ["https://youtu.be/aaa", "https://youtu.be/bbb"])
    single = bs._ensure(records, ctx, bs.incident_identity(ctx, ["hpd"], date="2026-04-25", location="Other"), "Shooting", ["hpd"])
    bs._add_cached_links(single, ["https://youtu.be/aaa"])
    bs.reconcile_cached_aliases(records)
    assert alias["incident_id"] not in records
    assert single["incident_id"] in records
    assert any(c["kind"] == "CACHED_IDENTITY_ALIAS" for c in numbered["claims"])


if __name__ == "__main__":
    import tempfile
    import traceback

    tests = [(name, obj) for name, obj in sorted(globals().items())
             if name.startswith("test_") and callable(obj)]
    failed = 0
    for name, function in tests:
        try:
            if "tmp_path" in function.__code__.co_varnames:
                with tempfile.TemporaryDirectory() as tmp:
                    function(Path(tmp))
            else:
                function()
            print("ok   %s" % name)
        except Exception:  # noqa: BLE001 - standalone harness
            failed += 1
            print("FAIL %s" % name)
            traceback.print_exc()
    print("\n%d/%d passed" % (len(tests) - failed, len(tests)))
    sys.exit(1 if failed else 0)
