"""A current operator rejection reaches modern revisions and older approvals."""
import argparse
import json

from boydclips.state import Store


def test_case_rejection_supersedes_exact_artifact_approval(tmp_path):
    store = Store(tmp_path / "pipeline.db")
    try:
        store.record_decision("video:10", "approved", artifact_hash="accepted-bytes")
        store.record_decision("video:10", "rejected", "Nathan rejected this cut")
        assert store.decision_for_artifact("video:10", "accepted-bytes") == "rejected"
        store.record_decision("video:10", "approved", artifact_hash="revised-bytes")
        assert store.decision_for_artifact("video:10", "revised-bytes") == "approved"
        assert store.decision_for_artifact("video:10", "accepted-bytes") == "rejected"
    finally:
        store.close()


def test_other_artifacts_rejection_does_not_reject_this_artifact(tmp_path):
    store = Store(tmp_path / "pipeline.db")
    try:
        store.record_decision("video:10", "approved", artifact_hash="A")
        store.record_decision("video:10", "rejected", artifact_hash="B")
        assert store.decision_for_artifact("video:10", "A") == "approved"
        assert store.decision_for_artifact("video:10", "B") == "rejected"
    finally:
        store.close()


def test_reject_command_marks_modern_revision_but_not_prefix_collision(tmp_path, monkeypatch):
    from boydclips import cli

    class Config:
        def path(self, key):
            return {"paths.out": tmp_path / "out", "paths.state_db": tmp_path / "pipeline.db"}[key]

    monkeypatch.setattr(cli, "load_config", Config)
    review = tmp_path / "out" / "review"
    targets = ["2026-10-14_video_10_short_only", "2026-10-14_video_10_short_only_repair_abc"]
    for folder, case_key in [(name, "video:10") for name in targets] + [("2026-10-14_video_100_short_only", "video:100")]:
        path = review / folder
        path.mkdir(parents=True)
        (path / "manifest.json").write_text(json.dumps({
            "case": {"case_key": case_key}, "outputs": {"short": {"editorial_status": "accepted"}},
        }), encoding="utf-8")
    result = cli.cmd_reject(argparse.Namespace(case_key="video:10", reason="needs a human edit", safety=False, short=True))
    assert result == 0
    for folder in targets:
        data = json.loads((review / folder / "manifest.json").read_text(encoding="utf-8"))
        assert data["outputs"]["short"]["editorial_status"] == "NEEDS_USER_REEDIT"
    other = json.loads((review / "2026-10-14_video_100_short_only" / "manifest.json").read_text(encoding="utf-8"))
    assert other["outputs"]["short"]["editorial_status"] == "accepted"
