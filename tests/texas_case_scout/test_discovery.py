from dataclasses import replace
from datetime import date
import json

import pytest

from texas_case_scout.cli import main
from texas_case_scout.discovery import ArticleResult, extract_candidate, generate_queries, ingest_results, parse_date
from texas_case_scout.models import CandidateCase, SourceReference
from texas_case_scout.normalize import canonical_url, identity_text, match_strength, merge_candidates, normalize_candidate
from texas_case_scout.store import CandidateStore

AS_OF = date(2026, 9, 10)
STAMP = "2026-09-10T18:00:00+00:00"


def article(**changes):
    data = dict(url="https://example.invalid/story", title="Texas man sentenced for murder",
                text="DALLAS, Texas. John Alan Doe was sentenced on August 20, 2026 to life in prison for murder in Dallas County. The shooting occurred on May 4, 2018. Case number F-18-12345. Dallas Police Department investigated.",
                published_at="2026-08-21", retrieved_at=STAMP, source_type="news")
    data.update(changes)
    return data


def candidate(**changes):
    value, reason = extract_candidate(ArticleResult(**article()), as_of=AS_OF)
    assert reason is None
    return replace(value, **changes)


def test_queries_are_multi_source_with_development_date_window():
    queries = generate_queries(AS_OF)
    assert len(queries) == 4
    assert {q.source_type for q in queries} == {"news", "government"}
    assert all("after:2026-06-12" in q.query and "before:2026-09-11" in q.query for q in queries)
    assert len({domain for q in queries for domain in q.domains}) > 10


def test_extract_old_incident_recent_sentence():
    case = candidate()
    assert case.defendant_name == "John Alan Doe"
    assert case.county == "Dallas"
    assert case.city == "Dallas"
    assert case.case_number == "F1812345"
    assert case.original_incident_date == "2018-05-04"
    assert case.sentence_date == "2026-08-20"
    assert case.sentence == "life in prison"
    assert case.agency == "Dallas Police Department"
    assert case.first_seen == case.last_checked == STAMP
    assert case.sources[0].url == article()["url"]


@pytest.mark.parametrize("text,published", [
    ("Texas: John Doe was sentenced on May 1, 2026 for murder.", "2026-09-01"),
    ("Texas: John Doe was sentenced on October 1, 2026 for murder.", "2026-09-01"),
    ("Texas: John Doe was arrested for murder.", "2026-09-01"),
])
def test_reject_old_future_and_arrest_only_developments(text, published):
    case, reason = extract_candidate(ArticleResult(**article(title="Case update", text=text, published_at=published)), as_of=AS_OF)
    assert case is None and reason


def test_unknown_fields_and_publication_proxy_remain_explicit():
    case, reason = extract_candidate(ArticleResult(**article(title="Texas murder sentence", text="A Texas defendant was sentenced for murder.", published_at="2026-09-01")), as_of=AS_OF)
    assert case and reason is None
    assert case.defendant_name is case.county is case.original_incident_date is None
    assert case.sentence_date is None
    assert case.development_date_basis == "publication_proxy" and case.needs_review
    assert case.arrest_date is None and case.opportunity_score is None
    bad, reason = extract_candidate(ArticleResult(**article(text="Texas murder conviction.", published_at=None)), as_of=AS_OF)
    assert bad is None and "dates both missing" in reason


def test_convicted_case_with_future_sentencing_is_not_a_completed_sentence():
    case, reason = extract_candidate(ArticleResult(**article(
        title="Texas defendant convicted of murder",
        text="Texas: John Doe was convicted on August 3, 2026 of murder. Sentencing is set for November 4, 2026.",
        published_at="2026-08-04", content_kind="reviewed_summary")), as_of=AS_OF)
    assert reason is None and case.development_kind == "convicted"
    assert case.conviction_date == "2026-08-03" and case.sentence_date is None
    assert "not raw article" in case.discovery_notes[-1]


@pytest.mark.parametrize("title", ["Texas murder conviction overturned", "Texas man will be sentenced for murder"])
def test_reversed_or_pending_headline_not_finished(title):
    case, reason = extract_candidate(ArticleResult(**article(title=title)), as_of=AS_OF)
    assert case is None and reason


def test_html_ingestion_excludes_navigation_and_scripts():
    data = article()
    data.pop("text")
    data.pop("published_at")
    data["html"] = '<meta property="article:published_time" content="2026-08-21T12:00:00Z"><nav><p>NOISE</p></nav><script>secret</script><p>Texas John Doe was sentenced for murder.</p>'
    result = ArticleResult.from_dict(data)
    assert "NOISE" not in result.text and "secret" not in result.text
    assert result.published_at == "2026-08-21"


def test_normalization_preserves_identity_suffix_and_url_identifiers():
    case = normalize_candidate(candidate(defendant_name="  Doe, José Alan  ", county="Dallas County, TX", case_number="F-18 12345"))
    assert case.defendant_name == "José Alan Doe" and case.county == "Dallas"
    assert identity_text(case.defendant_name) == "jose alan doe"
    assert canonical_url("https://EXAMPLE.invalid/a/?id=2&utm_source=x#frag") == "https://example.invalid/a?id=2"
    assert canonical_url("https://example.invalid/a?id=1") != canonical_url("https://example.invalid/a?id=2")
    assert not match_strength(candidate(defendant_name="John Doe Jr."), candidate(defendant_name="John Doe Sr."))


def test_duplicate_merges_sources_missing_fields_and_first_seen():
    first = candidate(sentence=None, agency=None)
    second = candidate(sources=[SourceReference(url="https://second.invalid/report", title="Second source")], first_seen="2026-09-11T00:00:00Z", last_checked="2026-09-11T00:00:00Z", updated_at="2026-09-11T00:00:00Z")
    merged = merge_candidates(first, second)
    assert merged.case_id == first.case_id and merged.first_seen == first.first_seen
    assert merged.last_checked == second.last_checked
    assert merged.sentence == "life in prison" and merged.agency == "Dallas Police Department"
    assert len(merged.sources) == 2


@pytest.mark.parametrize("changes", [
    {"county": "Harris"}, {"case_number": "F-18-77777"}, {"defendant_name": "Jane Doe"},
    {"original_incident_date": "2018-06-01"},
])
def test_same_name_different_case_and_co_defendants_not_merged(changes):
    assert match_strength(candidate(), candidate(**changes)) == 0
    with pytest.raises(ValueError):
        merge_candidates(candidate(), candidate(**changes))


def test_name_alone_and_proxies_cannot_merge():
    first = candidate(case_number=None, original_incident_date=None, sources=[])
    second = replace(first, sources=[], sentence_date=None, development_date_basis="publication_proxy")
    assert match_strength(first, second) == 0
    assert match_strength(replace(first, county=None), replace(first, county=None)) == 0
    assert match_strength(candidate(defendant_name=None), candidate(defendant_name=None)) == 0


def test_url_dedup_and_repeated_ingestion_after_reopen(tmp_path):
    rows = [article(), article(url="https://example.invalid/story?utm_campaign=test"), article(url="https://second.invalid/report")]
    with CandidateStore(tmp_path / "cases.db") as store:
        report = ingest_results(rows, store, as_of=AS_OF)
        assert (report["discovered"], report["created"], report["merged"], report["remaining_after_deduplication"]) == (3, 1, 2, 1)
        original = store.list_candidates()[0]
        assert len(original.sources) == 2
    with CandidateStore(tmp_path / "cases.db") as store:
        report = ingest_results(rows, store, as_of=AS_OF)
        assert store.count() == 1 and report["created"] == 0
        assert store.list_candidates()[0].case_id == original.case_id


def test_bad_results_and_candidate_limit(tmp_path):
    with CandidateStore(tmp_path / "cases.db") as store:
        report = ingest_results([{}, article(), article()], store, as_of=AS_OF, limit=1)
        assert report["discovered"] == 1 and len(report["problems"]) == 1
        assert report["unprocessed_results"] == 1


def test_cli_queries_and_replay(tmp_path, capsys):
    database = tmp_path / "cases.db"
    assert main(["--db", str(database), "scout", "--queries", "--as-of", str(AS_OF)]) == 0
    assert len(json.loads(capsys.readouterr().out)["queries"]) == 4
    assert not database.exists()
    path = tmp_path / "results.json"
    path.write_text(json.dumps([article(), article()]))
    args = ["--db", str(database), "scout", "--input", str(path), "--as-of", str(AS_OF)]
    assert main(args) == 0
    assert json.loads(capsys.readouterr().out)["remaining_after_deduplication"] == 1
    assert main(args + ["--limit", "11"]) == 2


@pytest.mark.parametrize("value,expected", [("Sep. 1, 2026", "2026-09-01"), ("2026-06-12", "2026-06-12"), ("February 30, 2026", None)])
def test_dates(value, expected):
    assert parse_date(value) == expected
