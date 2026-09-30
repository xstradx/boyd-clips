from pathlib import Path
from types import SimpleNamespace

from boydclips import publish
from boydclips.config import load_config


class Store:
    def __init__(self):
        self.urls = {}
        self.descriptions = {}
        self.records = []

    def publication_url(self, clip_id, platform):
        return self.urls.get((clip_id, platform))

    def record_publication(self, clip_id, platform, remote_id, url, privacy):
        self.urls[(clip_id, platform)] = url
        self.records.append((clip_id, platform, url))

    def set_clip_description(self, clip_id, description):
        self.descriptions[clip_id] = description

    @staticmethod
    def promotion_ready(min_consecutive, max_safety_rejects):
        return False, "fixture promotion block"


def cfg(mode="assisted"):
    config = load_config()
    config._data["autonomy"]["mode"] = mode
    config._data["publish"]["youtube"]["api_audited"] = True
    config._data["publish"]["youtube"]["enabled"] = True
    return config


def clips(tmp_path):
    return (
        {"clip_id": "case:10:longform", "file_path": str(tmp_path / "longform.mp4"),
         "title": "Long", "description": "Description"},
        {"clip_id": "case:10:short", "file_path": str(tmp_path / "short.mp4"),
         "title": "Short", "description": "", "source_case_key": "case:10"},
    )


class Publisher:
    name = "youtube"

    def __init__(self, fail_short=False):
        self.fail_short = fail_short
        self.calls = []

    def publish(self, path, title, description, privacy, **kwargs):
        self.calls.append(Path(path).name)
        if Path(path).name == "short.mp4" and self.fail_short:
            raise RuntimeError("fixture short failure")
        stem = Path(path).stem
        return SimpleNamespace(platform="youtube", remote_id=stem,
                               url=f"https://youtube.test/{stem}", privacy=privacy)


PAIRS = {label: {"label": label, "title": f"Case-file title {label}", "thumbnail_text": f"WORDS {label}"}
         for label in "ABC"}


def approve_preflight(monkeypatch, tmp_path, selected_label="B"):
    """What readiness.validate_publish_bundle hands over on the only long-form
    route: the case-file package's checked pairs and images (2026-09-29)."""
    from PIL import Image
    from boydclips import upload_packaging
    package = tmp_path / "case_package"
    package.mkdir(exist_ok=True)
    thumbs = {}
    for label, color in zip("ABC", ("red", "blue", "green")):
        path = package / f"{label}.jpg"
        Image.new("RGB", (1280,720), color).save(path)
        thumbs[label] = str(path)
    monkeypatch.setattr(upload_packaging, "desktop", lambda: tmp_path / "Desktop")
    monkeypatch.setattr(publish.readiness, "validate_publish_bundle", lambda *args, **kwargs: {
        "thumbnail": thumbs[selected_label], "bundle_hash": "abc", "case_key": "case:10",
        "manifest_path": str(tmp_path / "manifest.json"), "packaging": {"short_title": "Short"},
        "thumbnails": thumbs, "selected_label": selected_label,
        "title": PAIRS[selected_label]["title"], "pairs": PAIRS,
        "case_package": {"title": PAIRS["A"]["title"], "dir": str(package)},
    })


def test_retry_resumes_only_missing_short(tmp_path, monkeypatch):
    config = cfg()
    store = Store()
    longform, short = clips(tmp_path)
    approve_preflight(monkeypatch, tmp_path)

    first_publisher = Publisher(fail_short=True)
    monkeypatch.setattr(publish, "build_publishers", lambda _cfg: {"youtube": first_publisher})
    first = publish.publish_pair(config, store, longform=longform, short=short, context={"hook_line": "hook"})
    assert first_publisher.calls == ["longform.mp4", "short.mp4"]
    assert first["complete"] is False

    retry_publisher = Publisher()
    monkeypatch.setattr(publish, "build_publishers", lambda _cfg: {"youtube": retry_publisher})
    second = publish.publish_pair(config, store, longform=longform, short=short, context={"hook_line": "hook"})
    assert retry_publisher.calls == ["short.mp4"]
    assert second["longform"]["reused"] is True
    assert second["complete"] is True
    assert len([row for row in store.records if row[0].endswith(":longform")]) == 1


def test_existing_short_platform_is_not_uploaded_again(tmp_path, monkeypatch):
    config = cfg()
    store = Store()
    longform, short = clips(tmp_path)
    store.urls[(longform["clip_id"], "youtube")] = "https://youtube.test/long"
    store.urls[(short["clip_id"], "youtube")] = "https://youtube.test/short"
    approve_preflight(monkeypatch, tmp_path)
    adapter = Publisher()
    monkeypatch.setattr(publish, "build_publishers", lambda _cfg: {"youtube": adapter})

    report = publish.publish_pair(config, store, longform=longform, short=short, context={"hook_line": "hook"})

    assert adapter.calls == []
    assert report["complete"] is True
    assert report["short"]["youtube"]["reused"] is True


def test_native_three_pair_test_uses_one_longform_and_is_not_restarted(tmp_path, monkeypatch):
    config, store = cfg(), Store()
    longform, short = clips(tmp_path)
    approve_preflight(monkeypatch, tmp_path)

    class Native(Publisher):
        tests = []

        def publish(self, path, title, description, privacy, **kwargs):
            assert title == kwargs["pairs"]["B"]["title"]
            return super().publish(path, title, description, privacy, **kwargs)

        def test_and_compare(self, video_id, variants):
            self.tests.append((video_id, variants))
            return {"status": "running", "video_id": video_id, "labels": ["A", "B", "C"],
                    "matched_pairs": True, "verified": True}

    adapter = Native()
    monkeypatch.setattr(publish, "build_publishers", lambda _cfg: {"youtube": adapter})
    for _ in range(2):
        report = publish.publish_pair(config, store, longform=longform, short=short, context={"hook_line": "hook"})
        assert report["complete"] is True
        assert report["packaging"]["status"] == "running"
    assert adapter.calls == ["longform.mp4", "short.mp4"]
    assert len(adapter.tests) == 1
    video_id, variants = adapter.tests[0]
    assert video_id == "longform"
    assert [v["label"] for v in variants] == ["A", "B", "C"]
    assert [Path(v["thumbnail"]).name for v in variants] == ["A.jpg", "B.jpg", "C.jpg"]


def test_the_selected_case_file_pair_is_the_one_uploaded(tmp_path, monkeypatch):
    config, store = cfg(), Store()
    longform, short = clips(tmp_path)
    approve_preflight(monkeypatch, tmp_path, selected_label="A")

    class ReviewedA(Publisher):
        def publish(self, path, title, description, privacy, **kwargs):
            assert kwargs["selected_label"] == "A"
            assert title == kwargs["pairs"]["A"]["title"] == "Case-file title A"
            assert "packaging_pairs" not in kwargs["packaging"]
            if Path(path).name == "longform.mp4":
                assert Path(kwargs["thumbnail"]).name == "A.jpg"
            return super().publish(path, title, description, privacy, **kwargs)

    adapter = ReviewedA()
    monkeypatch.setattr(publish, "build_publishers", lambda _cfg: {"youtube": adapter})
    report = publish.publish_pair(config, store, longform=longform, short=short,
                                  context={"hook_line": "hook"})
    assert report["complete"] is True
    assert adapter.calls == ["longform.mp4", "short.mp4"]


def test_auto_mode_enforces_promotion_gate_before_preflight_or_network(tmp_path, monkeypatch):
    config = cfg("auto")
    store = Store()
    longform, short = clips(tmp_path)
    called = {"preflight": 0, "publisher": 0}
    monkeypatch.setattr(publish.readiness, "validate_publish_bundle",
                        lambda *args, **kwargs: called.__setitem__("preflight", 1))
    monkeypatch.setattr(publish, "build_publishers",
                        lambda _cfg: called.__setitem__("publisher", 1) or {})

    report = publish.publish_pair(config, store, longform=longform, short=short, context={"hook_line": "hook"})

    assert report["complete"] is False
    assert "fixture promotion block" in report["skipped"][0]
    assert called == {"preflight": 0, "publisher": 0}
