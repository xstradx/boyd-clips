"""Real filesystem controls for video-chunk input identity; no model or renderer calls."""
import json
import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import house_chunk_inputs as inputs


def test_unchanged_files_reuse_hash_but_changed_bytes_invalidate(tmp_path, monkeypatch):
    source = tmp_path / "source.mp4"
    source.write_bytes(b"original")
    memo = tmp_path / "hashes.json"
    first = inputs.content_identity([source], [], {"grade": "short"}, memo)
    original_hash = inputs.hashlib.file_digest
    calls = []

    def digest(stream, kind):
        calls.append(stream.name)
        return original_hash(stream, kind)

    monkeypatch.setattr(inputs.hashlib, "file_digest", digest)
    assert inputs.content_identity([source], [], {"grade": "short"}, memo) == first
    assert calls == []
    before = source.stat()
    source.write_bytes(b"replaced")  # Same length; restored mtime must not mask different footage.
    os.utime(source, ns=(before.st_atime_ns, before.st_mtime_ns))
    assert inputs.content_identity([source], [], {"grade": "short"}, memo) != first
    assert len(calls) == 1


def test_settings_code_and_optional_cache_inventory_invalidate(tmp_path):
    code = tmp_path / "renderer.py"
    tile = tmp_path / "000001.jpg"
    code.write_text("old renderer")
    memo = tmp_path / "hashes.json"
    first = inputs.content_identity([code], [tile], {"fps": 30}, memo)
    assert inputs.content_identity([code], [tile], {"fps": 60}, memo) != first
    tile.write_bytes(b"jpeg")
    cached = inputs.content_identity([code], [tile], {"fps": 30}, memo)
    assert cached != first
    tile.unlink()
    assert inputs.content_identity([code], [tile], {"fps": 30}, memo) == first
    code.write_text("new renderer")
    assert inputs.content_identity([code], [tile], {"fps": 30}, memo) != first


def test_missing_required_or_changing_input_cannot_get_identity(tmp_path, monkeypatch):
    source = tmp_path / "source.mp4"
    with pytest.raises(FileNotFoundError):
        inputs.content_identity([source], [], {}, tmp_path / "hashes.json")
    source.write_bytes(b"media")
    real_hash = inputs.hashlib.file_digest

    def changing(stream, kind):
        value = real_hash(stream, kind)
        source.write_bytes(b"changed during hash")
        return value

    monkeypatch.setattr(inputs.hashlib, "file_digest", changing)
    with pytest.raises(OSError, match="changed while hashing"):
        inputs.content_identity([source], [], {}, tmp_path / "hashes.json")
    assert not (tmp_path / "hashes.json").exists()


@pytest.mark.parametrize("record", ["broken json", "[]", '{"version": 1, "files": []}'])
def test_invalid_memo_rehashes_instead_of_trusting_it(tmp_path, record):
    source = tmp_path / "source.mp4"
    source.write_bytes(b"media")
    memo = tmp_path / "hashes.json"
    identity = inputs.content_identity([source], [], {}, memo)
    memo.write_text(record)
    assert inputs.content_identity([source], [], {}, memo) == identity
    assert json.loads(memo.read_text())["files"]
