"""Audit 2026-09-29: a key repeated in pipeline.yaml must fail loudly.

PyYAML keeps the last copy of a duplicated key silently; pipeline.yaml had
`analysis.cli_attempts` twice, so editing the first copy did nothing."""

import pytest

from boydclips import config


def test_live_pipeline_yaml_loads_without_duplicate_keys():
    cfg = config.load_config()
    assert cfg.require("analysis.cli_attempts") == 1


def test_banger_finder_floor_is_5():
    # Nathan approved 2026-09-29: the jumpsuit hearing scored 5 and law school
    # was missed at 6, both bangers he approved.
    assert config.load_config().require("analysis.banger_finder.min_score") == 5


def test_duplicate_key_is_refused(tmp_path):
    raw = config.CONFIG_PATH.read_text(encoding="utf-8")
    dup = raw.replace("  cli_timeout_s: 1800", "  cli_attempts: 5\n  cli_timeout_s: 1800", 1)
    assert dup != raw
    p = tmp_path / "pipeline.yaml"
    p.write_text(dup, encoding="utf-8")
    with pytest.raises(ValueError, match="duplicate config key 'cli_attempts'"):
        config.load_config(p)
