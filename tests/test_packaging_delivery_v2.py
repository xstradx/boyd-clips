import pytest

pytestmark = pytest.mark.usefixtures("source_selection_passes")  # produce() tests after the selection gate
from PIL import Image

from boydclips import thumbnail, upload_packaging


def test_missing_cover_is_failure_not_silent_delivery(tmp_path):
    for n in 'ABC':Image.new('RGB',(1280,720),'blue').save(tmp_path/f'{n}.png')
    with pytest.raises(RuntimeError):
        upload_packaging.deliver_images(tmp_path,tmp_path/'case',tmp_path/'today')
    assert not (tmp_path/'case').exists()


def test_all_four_saved_in_case_and_today_with_hashes_and_backup(tmp_path):
    for n in ['A','B','C','short_cover']:
        Image.new('RGB',(1280,720) if n!='short_cover' else (1080,1920),'blue').save(tmp_path/f'{n}.png')
    case=tmp_path/'case';today=tmp_path/'today';today.mkdir()
    Image.new('RGB',(1280,720),'red').save(today/'B.png')
    old=(today/'B.png').read_bytes()
    receipt=upload_packaging.deliver_images(tmp_path,case,today,recommended_pair='A')
    assert receipt['complete'] and receipt['recommended_pair']=='A'
    for dest in (case,today):
        assert len(receipt['files'][str(dest)])==4
        for n in ['A','B','C','short_cover']:
            assert (dest/f'{n}.png').read_bytes()==(tmp_path/f'{n}.png').read_bytes()
    assert next((today/'superseded-packaging').rglob('B.png')).read_bytes()==old


def test_default_cover_is_pending_generation_not_the_rejected_compositor(tmp_path,monkeypatch):
    """2026-09-28: the default Short cover is GENERATED from the real frame after
    Nathan approves the spend. The produce run makes no cover file."""
    from boydclips import cover_gen
    from test_vertical_source import _harness,_case,_docket
    seen={};pipe=_harness(tmp_path,monkeypatch,[],seen,vertical='ok')
    del pipe._default_short_cover                       # the real step; its frame prep is stubbed
    monkeypatch.setattr(cover_gen,'prepare',lambda *a,**k:{})
    result=pipe.produce(_docket(),_case())
    vertical=result['short']['vertical_thumbnail']
    assert 'cover_text' not in seen                     # compositor never ran
    assert vertical['mode']==cover_gen.MODE and vertical['generation_status']==cover_gen.PENDING
    assert vertical['file_path'] is None and vertical['arrow'] is False
    assert vertical['hook_text']=='EIGHT MONTHS'
    assert 'short_cover.png' not in result['review_copy']['today_copied']


def test_closed_eye_source_is_rejected_before_sharpness(tmp_path,monkeypatch):
    import sys
    from types import SimpleNamespace
    source=tmp_path/'frame.png';Image.new('RGB',(640,360),'blue').save(source)
    shapes={'eyeBlinkLeft':.9,'eyeBlinkRight':.9}
    fake=SimpleNamespace(blendshapes=lambda im:[{'box':(50,50,80,90),'shapes':shapes}],
                         eyes_shut=lambda s:s['eyeBlinkLeft']>.5,penalty=lambda s:0)
    monkeypatch.setitem(sys.modules,'expression',fake)
    with pytest.raises(ValueError,match='open-eye'):
        thumbnail.choose_frame([source],'crop=640:360:0:0')
    shapes.update(eyeBlinkLeft=.05,eyeBlinkRight=.05)
    assert thumbnail.choose_frame([source],'crop=640:360:0:0')==source
