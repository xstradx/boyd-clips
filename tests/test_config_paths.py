"""Machine paths come from boydclips.config with env overrides (2026-10-20)."""
from pathlib import Path

from boydclips import config


def test_env_path_override(monkeypatch, tmp_path):
    monkeypatch.setenv("BOYD_TEST_DIR", str(tmp_path))
    assert config.env_path("BOYD_TEST_DIR", "C:/nowhere") == tmp_path


def test_env_path_default(monkeypatch):
    monkeypatch.delenv("BOYD_TEST_DIR", raising=False)
    assert config.env_path("BOYD_TEST_DIR", "C:/somewhere") == Path("C:/somewhere")


def test_defaults_match_previous_hard_coded_paths():
    home = config.HOME
    assert config.BRAND_DIR_LEGACY == home / "OneDrive" / "Desktop" / "boyd-brand"
    assert config.OPUS_RUNNER.name == "bounded_opus.py"
    assert config.MAIN_CHECKOUT == home / "Projects" / "boyd-clips"


def test_no_user_home_literals_left_in_package():
    src = Path(config.__file__).parent
    hits = [p.name for p in src.glob("*.py") if "C:\\Users\\natha" in p.read_text(encoding="utf-8")
            or "C:/Users/natha" in p.read_text(encoding="utf-8")]
    assert hits == []
