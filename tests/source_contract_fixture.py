"""Explicit historical provenance for invented unit plans, never user approval."""
import json
import tempfile
from pathlib import Path
from boydclips import source_selection as ss


def historical_fixture(plan, directory=None):
    directory = Path(directory or tempfile.mkdtemp(prefix='synthetic-history-'))
    directory.mkdir(parents=True, exist_ok=True)
    old = directory / 'historical-plan.json'
    old.write_text(json.dumps(plan), encoding='utf-8')
    evidence = directory / 'historical-evidence.json'
    evidence.write_text(json.dumps({'version': ss.LEGACY_EVIDENCE_VERSION,
        'case_key': plan['case'], 'recorded_at_utc': '2026-10-01T00:00:00Z',
        'provenance': 'Invented offline unit fixture; no real source or human approval claimed.',
        'historical_plan': ss.file_record(old)}), encoding='utf-8')
    return ss.file_record(evidence)
