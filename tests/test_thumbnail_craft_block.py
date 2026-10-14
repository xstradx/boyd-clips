"""The concept prompt carries the cross-niche craft block from docs/THUMBNAIL_CRAFT.md (2026-10-10)."""
import inspect
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import package_case as m  # noqa: E402


def test_block_loaded_from_doc():
    assert m.CRAFT_BLOCK.startswith("Cross-niche craft")
    assert "prompt-block" not in m.CRAFT_BLOCK
    assert "DON'T" in m.CRAFT_BLOCK and "Untried patterns" in m.CRAFT_BLOCK


def test_historical_craft_block_is_optional_and_not_in_new_proposal_prompt():
    assert "{CRAFT_BLOCK}" not in inspect.getsource(m.casefile)
    assert "Historical win rates and old winners are optional comparisons only" in inspect.getsource(m.casefile)


def test_missing_markers_fail_loudly(tmp_path, monkeypatch):
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "THUMBNAIL_CRAFT.md").write_text("no markers here", encoding="utf-8")
    monkeypatch.setattr(m, "ROOT", tmp_path)
    with pytest.raises(RuntimeError):
        m._craft_block()
