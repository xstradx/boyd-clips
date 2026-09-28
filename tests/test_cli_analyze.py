"""boyd analyze: one line per hearing, no download or render."""
from types import SimpleNamespace

from boydclips import cli


def _case(start, end, banger, viability, eligible, reason=""):
    return {"start_s": start, "end_s": end, "banger": banger, "short_viability": viability,
            "eligible": eligible, "ineligible_reason": reason}


class _Prior:
    def block(self, video_id, start_s, end_s, cause=None):
        return "posted - video abc" if start_s == 100.0 else None


class _Pipe:
    def __init__(self):
        self.cfg = None
        self.analyzed = []
        self.store = SimpleNamespace(
            get_docket_row=lambda vid: {"video_id": vid, "title": "Boyd docket", "duration_s": 3600,
                                        "docket_date": "2026-09-01"})

    def _prior_work(self):
        return _Prior()

    def analyze_docket(self, docket):
        self.analyzed.append(docket.video_id)
        return [
            _case(100.0, 400.0, {"score": 8, "flavour": "argues_back"}, {"ok": True}, True),
            _case(500.0, 560.0, {"score": 7, "flavour": "caught_lie"},
                  {"ok": False, "reason": "16.4 s of exchange available"}, False,
                  "no Short: 16.4 s of exchange available"),
        ]

    def close(self):
        pass

    def produce(self, *a, **k):
        raise AssertionError("analyze must not render")


def test_analyze_prints_viable_and_non_viable(monkeypatch, capsys):
    pipe = _Pipe()
    monkeypatch.setattr(cli, "Pipeline", lambda: pipe)
    monkeypatch.setattr(cli, "setup_logging", lambda *a, **k: None)
    assert cli.main(["analyze", "VID"]) == 0
    out = capsys.readouterr().out.splitlines()
    assert pipe.analyzed == ["VID"]
    good = next(l for l in out if "banger=8/argues_back" in l)
    bad = next(l for l in out if "banger=7/caught_lie" in l)
    assert "viable=yes" in good and "blocked=yes (posted - video abc)" in good and "window=300s" in good
    assert "viable=no (16.4 s of exchange available)" in bad and "blocked=no" in bad
