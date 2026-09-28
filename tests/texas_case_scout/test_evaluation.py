from copy import deepcopy
from dataclasses import asdict, replace
import json
from types import SimpleNamespace

import pytest

from texas_case_scout.cli import main
from texas_case_scout.evaluation import (CORE_FIELDS, REQUEST_FIELDS, RUBRIC, classify_footage, draft_request,
    evidence_digest, is_current, request_readiness, saturation, score_opportunity, validate_evaluation)
from texas_case_scout.models import SourceReference
from texas_case_scout.reporting import build_results, render_markdown, write_reports
from texas_case_scout.store import CandidateStore
from texas_case_scout.youtube import collect, video_id
from test_availability import candidate, report as availability_report

STAMP = "2026-09-12T10:00:00Z"
URL = "https://example.invalid/evidence"
VIDEO = "https://www.youtube.com/watch?v=abcdefghijk"


def fixture():
    c = candidate()
    c = replace(c, availability=availability_report(c), online_footage_status="reviewed")
    statement = dict(text="A sourced synthetic statement.", source_urls=[URL])
    fields = {key: dict(value=None, confidence="UNKNOWN", source_urls=[]) for key in REQUEST_FIELDS}
    for key, value in dict(subject_name="Jane Doe", recording_date="2020-01-01", approximate_time="around 2 PM",
                           specific_location="100 Example Street", agency="Test Police", records_contact=URL).items():
        fields[key] = dict(value=value, confidence="KNOWN", source_urls=[URL])
    checks = [dict(query=f"test search {i}", checked_at=STAMP, success=True, limitations="Bounded fixture.") for i in range(3)]
    r = dict(schema_version=1, case_id=c.case_id, subject_name=c.defendant_name, checked_at=STAMP,
        evidence_sha256=evidence_digest(c), sources=[asdict(SourceReference(URL, "Fixture", retrieved_at=STAMP))],
        web_checks=deepcopy(checks), youtube_checks=checks, videos=[], public_footage=[],
        request=dict(event=deepcopy(statement), fields=fields),
        rubric={key:dict(grade=3, reason="Synthetic editorial judgment.", source_urls=[URL]) for key in RUBRIC},
        summary=deepcopy(statement), why_youtube=deepcopy(statement),
        titles=[dict(text=text,source_urls=[URL]) for text in ("The Arrest After Five Years", "How Police Found the Fugitive", "The Search That Ended Outside a Store")],
        missing_information=["Synthetic fixture, not a real case."])
    return c, r


def add_video(r, *, identifier="abcdefghijk", views=None, channel="Local News", kind="NEWS", same="UNKNOWN", basis="METADATA"):
    url = f"https://www.youtube.com/watch?v={identifier}"
    r["sources"].append(asdict(SourceReference(url, "Video", kind="youtube", retrieved_at=STAMP)))
    row = dict(title="Coverage", channel=channel, url=url, upload_date=None, views=views, observed_at=STAMP,
        channel_kind=kind, case_match="EXACT_CASE", same_police_footage=same, evidence_basis=basis,
        reason="Matched the synthetic case; no playback.", source_urls=[url])
    r["videos"].append(row)
    return row


def test_roundtrip_computed_score_and_report(tmp_path):
    c, r = fixture()
    add_video(r)
    validate_evaluation(r)
    with CandidateStore(tmp_path / "db.sqlite3") as store:
        store.save(c)
        saved = store.save_evaluation_batch([r])[0]
        assert saved.opportunity_score == 59
        assert saved.youtube_video_count == 1
        assert store.get(c.case_id) == saved
        data = write_reports([saved], tmp_path / "reports")
    assert data["top"][0]["result"]["saturation"]["score"] == 25
    assert (tmp_path / "reports/TOP-10.md").is_file()
    output = json.loads((tmp_path / "reports/TOP-10.json").read_text(encoding="utf-8"))
    assert output["top"][0]["case"]["evaluation"]["videos"][0]["views"] is None
    assert "DRAFT ONLY" in (tmp_path / "reports/TOP-10.md").read_text(encoding="utf-8")


def test_no_result_is_not_failed_search_or_global_absence():
    c, r = fixture()
    assert saturation(r)["score"] == 0
    assert classify_footage(r) == ["NO_PUBLIC_FOOTAGE_FOUND"]
    r["youtube_checks"][0]["success"] = False
    r["web_checks"][0]["success"] = False
    assert saturation(r)["score"] is None
    assert score_opportunity(c, r)["components"]["low_saturation"] == 0
    assert classify_footage(r) == ["UNKNOWN"]


def test_duplicate_and_related_video_cannot_inflate_score():
    _, r = fixture()
    row = add_video(r, kind="CREATOR", views=1000000)
    assert saturation(r)["score"] == 75
    r["videos"].append(deepcopy(row))
    assert saturation(r)["video_count"] == 1
    with pytest.raises(ValueError, match="duplicate"):
        validate_evaluation(r)
    r["videos"] = [row]
    row["case_match"] = "RELATED_CASE"
    assert saturation(r)["score"] == 0
    assert saturation(r)["exact_case_count"] == 0


def test_saturation_bands_and_exact_footage_threshold():
    _, r = fixture()
    first = add_video(r, views=4999, kind="CREATOR")
    assert saturation(r)["score"] == 25
    first["views"] = 5000
    assert saturation(r)["score"] == 50
    first["views"] = 100000
    assert saturation(r)["score"] == 75
    for identifier, channel in (("bcdefghijkl", "B"), ("cdefghijklm", "C")):
        add_video(r, identifier=identifier, views=100000, kind="CREATOR", channel=channel, same="LIKELY")
    assert saturation(r)["score"] == 75
    for row in r["videos"]:
        row.update(same_police_footage="YES", evidence_basis="VISUAL_REVIEW")
    assert saturation(r)["score"] == 100


@pytest.mark.parametrize("field", CORE_FIELDS)
def test_missing_or_uncertain_request_fields_never_ready(field):
    _, r = fixture()
    assert request_readiness(r)["request_ready"] == "YES"
    r["request"]["fields"][field]["confidence"] = "UNCERTAIN"
    assert request_readiness(r)["request_ready"] == "PARTIAL"
    r["request"]["fields"][field] = dict(value=None, confidence="UNKNOWN", source_urls=[])
    assert request_readiness(r)["request_ready"] in {"PARTIAL", "NO"}
    assert "[HUMAN MUST SUPPLY]" in draft_request(r)


def test_case_number_not_statutory_minimum_and_draft_has_no_fee_authorization():
    _, r = fixture()
    assert request_readiness(r)["request_ready"] == "YES"
    assert request_readiness(r)["missing_optional_identifiers"] == ["case_number", "incident_number"]
    text = draft_request(r)
    assert "Art. 2B.0112(a)" in text
    assert "Do not incur any fee" in text
    assert "NOT SENT" in text


@pytest.mark.parametrize("bad", [
    lambda r:r["rubric"]["packaging"].update(grade=True),
    lambda r:r["rubric"]["packaging"].update(grade=6),
    lambda r:r["rubric"]["packaging"].update(source_urls=[]),
    lambda r:r["titles"][0].update(text="Jane Goes to Prison"),
    lambda r:r["titles"][0].update(source_urls=["https://unlisted.invalid"]),
    lambda r:r["request"]["fields"]["recording_date"].update(value="2020-02-30"),
    lambda r:r["request"]["fields"]["agency"].update(value=None),
    lambda r:r["videos"][0].update(views=True),
    lambda r:r["videos"][0].update(views=-1),
    lambda r:r["videos"][0].update(views="2K"),
    lambda r:r["videos"][0].update(upload_date="2 days ago"),
    lambda r:r["videos"][0].update(same_police_footage="YES"),
    lambda r:r["videos"][0].update(case_match="SAME_NAME"),
])
def test_reject_unsupported_claims(bad):
    _, r = fixture()
    add_video(r)
    bad(r)
    with pytest.raises(ValueError):
        validate_evaluation(r)


@pytest.mark.parametrize("classification,source_type,basis", [
    ("OFFICIAL_SOURCE_FOUND", "government", "PUBLISHER_DESCRIPTION"),
    ("COURT_EXHIBIT_FOUND", "court", "OFFICIAL_EXHIBIT"),
    ("NEWS_SITE_SHOWS_FOOTAGE", "news", "PUBLISHER_DESCRIPTION"),
    ("YOUTUBE_ONLY", "news", "PUBLISHER_DESCRIPTION"),
])
def test_classification_requires_actual_recording_evidence(classification, source_type, basis):
    _, r = fixture()
    url = VIDEO if classification == "YOUTUBE_ONLY" else URL
    if url == VIDEO:
        add_video(r)
    else:
        r["sources"][0]["source_type"] = source_type
    r["public_footage"] = [dict(classification=classification, media_type="BODYCAM", scope="INCIDENT",
        event="Original incident, not subsequent arrest", description="Publisher identifies police recording.", url=url,
        source_urls=[url], government_source=dict(text="Possible responding agency; possession unverified.", source_urls=[URL]), basis=basis)]
    validate_evaluation(r)
    assert classify_footage(r) == [classification]
    r["public_footage"][0]["basis"] = "GENERIC_NEWS"
    with pytest.raises(ValueError):
        validate_evaluation(r)


def test_stale_evidence_and_atomic_batch(tmp_path):
    c, r = fixture()
    other, other_review = fixture()
    with CandidateStore(tmp_path / "db") as store:
        store.save(c)
        store.save(other)
        other_review["evidence_sha256"] = "0" * 64
        with pytest.raises(ValueError, match="current evidence"):
            store.save_evaluation_batch([r, other_review])
        assert store.get(c.case_id).evaluation is None
        saved = store.save_evaluation_batch([r])[0]
        stale = replace(saved, case_number="newly verified")
        assert not is_current(stale)
        assert stale.opportunity_score is None
        assert stale.youtube_saturation_status == "stale"
        assert not build_results([stale])["top"]
        assert build_results([stale])["incomplete"][0]["reason"] == "STALE_EVALUATION"


def test_maximum_score_and_pending_status_hold():
    c, r = fixture()
    c = SimpleNamespace(research={"status":"ACTIVE_PROSECUTION", "conclusion":{"stage":"SENTENCED"},
        "arrest_fields": {k:["evidence"] for k in ("original_incident_date", "arrest_date_time", "location", "arresting_agency")}})
    for value in r["rubric"].values():
        value["grade"] = 5
    result = score_opportunity(c, r)
    assert result["score"] == 100
    assert result["recommendation"] == "HOLD_STATUS"
    assert not result["eligible"]


def test_cli_import_and_report(tmp_path, capsys):
    c, r = fixture()
    db = tmp_path / "db"
    with CandidateStore(db) as store:
        store.save(c)
    source = tmp_path / "review.json"
    source.write_text(json.dumps([r]), encoding="utf-8")
    assert main(["--db",str(db),"evaluate","--input",str(source)]) == 0
    assert json.loads(capsys.readouterr().out)["count"] == 1
    assert main(["--db",str(db),"report","--out",str(tmp_path / "out")]) == 0
    assert json.loads(capsys.readouterr().out)["top_count"] == 1


def test_metadata_only_command_unknown_dates_and_failures(monkeypatch):
    calls = []
    def run(args, **kwargs):
        calls.append(args)
        return SimpleNamespace(returncode=0, stdout=json.dumps({"entries":[dict(id="abcdefghijk",title="Example",upload_date="20200101",view_count=None)]}), stderr="")
    monkeypatch.setattr("texas_case_scout.youtube.subprocess.run", run)
    result = collect("case query")
    assert result["entries"][0]["upload_date"] is None
    assert result["entries"][0]["view_count"] is None
    assert "--skip-download" in calls[0] and "--ignore-config" in calls[0]
    assert not any("cookie" in arg for arg in calls[0])
    monkeypatch.setattr("texas_case_scout.youtube.subprocess.run", lambda *a,**k:SimpleNamespace(returncode=1,stderr="rate limited"))
    assert not collect("case query")["success"]


@pytest.mark.parametrize("url", ["https://youtube.com.evil.invalid/watch?v=abcdefghijk", "file:///abcdefghijk", "https://www.youtube.com/@channel"])
def test_reject_wrong_youtube_urls(url):
    with pytest.raises(ValueError):
        video_id(url)


def test_markdown_retains_candidates_below_requested_top(tmp_path):
    first, first_review = fixture()
    second, second_review = fixture()
    first_review['rubric']['story_recognition']['grade'] = 5
    second_review['rubric']['story_recognition']['grade'] = 1
    first = replace(first, evaluation=first_review)
    second = replace(second, evaluation=second_review)
    data = write_reports([first, second], tmp_path, top=1)
    assert len(data['top']) == 1
    assert len(data['other_reviewed']) == 1
    text = (tmp_path / 'TOP-10.md').read_text(encoding='utf-8')
    assert '1 ranked entries; 1 additional eligible candidates' in text
    assert 'Additional scored candidates' in text
    assert str(data['other_reviewed'][0]['result']['score']) + '/100' in text
    assert 'Additional scored candidates' not in render_markdown(build_results([first]))
