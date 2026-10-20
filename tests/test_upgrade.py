"""Offline regression tests for missing artifacts and fresh thumbnail builds."""
import sqlite3
import sys
from pathlib import Path
from unittest.mock import Mock

import pytest

pytestmark = pytest.mark.usefixtures("source_selection_passes")  # produce() tests after the selection gate
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
sys.path.insert(0, str(ROOT / 'tools'))
from boydclips import longform, pipeline, publish, readiness, render
from boydclips.artifacts import require_thumbnail
from boydclips.config import load_config
from boydclips.discover import Docket
from boydclips.transcribe import Transcript


@pytest.mark.parametrize('content', [None, b'', b'not an image'])
def test_invalid_thumbnail_rejected(tmp_path, content):
    target = tmp_path / 'thumbnail.jpg'
    if content is not None:
        target.write_bytes(content)
    with pytest.raises(RuntimeError):
        require_thumbnail(target)


def test_valid_thumbnail_accepted(tmp_path):
    target = tmp_path / 'thumbnail.jpg'
    Image.new('RGB', (1280, 720), 'blue').save(target)
    assert require_thumbnail(target) == target


def _production(tmp_path, monkeypatch):
    (tmp_path / 'source.mp4').write_bytes(b'source fixture; rendering is mocked')
    pipe = pipeline.Pipeline.__new__(pipeline.Pipeline)
    pipe.cfg = load_config()
    pipe.cfg._data['output']['short']['autocrop'] = False
    pipe.work = tmp_path / 'work'
    pipe.out = tmp_path / 'out'
    pipe.store = Mock()
    pipe.store.conn = sqlite3.connect(':memory:')   # the story ledger reads this
    pipe.store.case_key.return_value = 'test:10'
    pipe.store.case_windows.return_value = [(10, 610)]
    pipe.store.next_case_start.return_value = None
    pipe.store.save_clip.return_value = 1
    pipe._analyzer = Mock()
    # Locked packaging reads real words (2026-09-28: the empty transcript left
    # packaging_fields as a bare Mock and all three tests died before their seam).
    pipe._analyzer.packaging_fields.return_value = {
        'violation': 'you never report', 'outcome': 'eight months',
        'hook_line': 'Why did you never report?'}
    pipe._analyzer.packaging_titles.return_value = {
        'A': 'Man Who Never Reported to Probation Gets Grilled by Judge Boyd',
        'B': 'He Never Reported, and Now He Goes to State Jail for EIGHT MONTHS',
        'C': 'Probationer Who Skipped Every Check-In Makes Judge Boyd SNAP'}
    from boydclips.transcribe import Word
    text = 'Why did you never report? I sentence you to eight months in state jail.'
    transcript = Transcript('test', [Word(20 + i * .3, w) for i, w in enumerate(text.split())])
    monkeypatch.setattr(pipeline, 'get_transcript', lambda *a, **kw: transcript)
    monkeypatch.setattr(render, 'download_section', lambda *a, **kw: (tmp_path/'source.mp4', 0))
    monkeypatch.setattr(longform, 'resolve_sting', lambda cfg: Path('sting_v2.mp4'))
    monkeypatch.setattr(longform, 'build_longform', lambda **kw: {
        'file_path': str(kw['out_path']), 'duration_s': 600.0,
        'source_timeline': {'source_path': str(kw['source']), 'offset_s': kw['offset']}})
    monkeypatch.setattr(render, 'plan_short_segments', lambda *a, **kw: None)
    pipe._write_manifest = Mock()
    docket = Docket('test', 'test docket', 3600, '2026-09-06', 'morning')
    case = {'start_s': 10, 'end_s': 610, 'hook_start_s': 20, 'proceeding_type':'plea', 'shortable':False}
    return pipe, docket, case


def _case_package(block):
    """A stand-in for pipeline._case_package (tools/package_case.py runs headless Claude)."""
    def run(review_dir, case_key, video_id, source, offset, result, case=None):
        result['case_package'] = dict(block, dir=str(tmp_dir(review_dir)), review_dir=str(review_dir))             if 'title' in block else dict(block)
    return Mock(side_effect=run)


def tmp_dir(review_dir):
    return Path(review_dir).parent / (Path(review_dir).name + '_package')


def test_longform_without_short_still_gets_its_case_file_package(tmp_path, monkeypatch):
    pipe, docket, case = _production(tmp_path, monkeypatch)
    pipe._case_package = _case_package({'title': 'Case-file title', 'thumb_text': 'WORDS',
                                        'mode': readiness.CASE_PACKAGE_MODE})
    pipe._default_short_cover = Mock()
    result = pipe.produce(docket, case)
    pipe._case_package.assert_called_once()
    pipe._write_manifest.assert_called_once()
    pipe._default_short_cover.assert_not_called()
    assert result['short'] is None
    assert result['thumbnail']['mode'] == readiness.CASE_PACKAGE_MODE
    assert result['longform']['title'] == 'Case-file title'


def test_case_package_failure_is_recorded_not_raised(tmp_path, monkeypatch):
    """GUOzwzGiPYU:4661 lost its renders to a thumbnail error. A failed case-file
    package lands in outputs.thumbnail, the rendered long-form stands untitled,
    and readiness refuses the bundle; the old A/B/C are never a fallback."""
    pipe, docket, case = _production(tmp_path, monkeypatch)
    pipe._case_package = _case_package({'error': 'RuntimeError: boom'})
    result = pipe.produce(docket, case)
    assert result['longform']['duration_s'] == 600.0
    assert result['longform']['title'] == pipeline.UNTITLED_LONGFORM
    assert result['thumbnail'] == {'error': 'no case-file package: RuntimeError: boom; run boyd package DIR'}
    assert 'packaging_pairs' not in result['package'] and 'longform_title' not in result['package']
    pipe._write_manifest.assert_called_once()


def test_missing_sting_fails_before_the_download(tmp_path, monkeypatch):
    """SPEC §4: no long-form without the sting. A missing asset stops the case
    before the download and the packaging calls, not after."""
    pipe, docket, case = _production(tmp_path, monkeypatch)
    monkeypatch.setattr(longform, 'resolve_sting', _real_resolve_sting)
    monkeypatch.setattr(render, 'resolve_intro', lambda *a: None)
    download = Mock(return_value=(tmp_path/'source.mp4', 0))
    monkeypatch.setattr(render, 'download_section', download)
    with pytest.raises(longform.LongformGateError, match='sting'):
        pipe.produce(docket, case)
    download.assert_not_called()
    pipe._write_manifest.assert_not_called()


def test_intro_disabled_is_refused_not_obeyed(tmp_path, monkeypatch):
    pipe, docket, case = _production(tmp_path, monkeypatch)
    monkeypatch.setattr(longform, 'resolve_sting', _real_resolve_sting)
    pipe.cfg._data['output']['longform']['intro_enabled'] = False
    with pytest.raises(longform.LongformGateError, match='requires the branded sting'):
        pipe.produce(docket, case)
    pipe._write_manifest.assert_not_called()


_real_resolve_sting = longform.resolve_sting


def test_watermark_missing_fails_but_explicit_disable_works(tmp_path):
    with pytest.raises(FileNotFoundError):
        render._watermark_chain({'watermark':str(tmp_path/'missing.png')}, 1280,720,'in','out',0.06)
    assert render._watermark_chain({'watermark':False},1280,720,'in','out',0.06) == ([], '[in]null[out]')


@pytest.mark.parametrize('valid', [False, True])
def test_incomplete_pair_preflight_stops_before_network(tmp_path, monkeypatch, valid):
    cfg = load_config()
    cfg._data['autonomy']['mode'] = 'assisted'
    cfg._data['publish']['youtube']['api_audited'] = True
    video = tmp_path/'longform.mp4'
    video.write_bytes(b'fixture: file existence only, not video decode')
    if valid:
        Image.new('RGB', (1280,720)).save(tmp_path/'thumbnail_quote.jpg')
    factory = Mock(return_value={})
    monkeypatch.setattr(publish, 'build_publishers', factory)
    store = Mock()
    store.publication_url.return_value = None
    kwargs = dict(longform={'clip_id':1,'file_path':str(video),'title':'title','description':'desc'},short=None,context={})
    with pytest.raises(RuntimeError):
        publish.publish_pair(cfg,store,**kwargs)
    factory.assert_not_called()
