import json
from pathlib import Path

import pytest
from PIL import Image

from boydclips import packaging_art, short_thumbnail, upload_packaging, pipeline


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


def test_moore_default_uses_big_faces_and_large_two_line_stamp(tmp_path):
    for role,color in [('boyd','navy'),('defendant','orange')]:
        Image.new('RGB',(640,340),color).save(tmp_path/f'{role}.png')
    faces={'boyd':[240,90,100,110],'defendant':[80,80,70,80]}
    (tmp_path/'packaging-subjects.json').write_text(json.dumps({
        'boyd':str(tmp_path/'boyd.png'),'defendant':str(tmp_path/'defendant.png'),'faces':faces}))
    short=tmp_path/'short.mp4';short.write_bytes(b'unchanged short')
    record=short_thumbnail.build_default(tmp_path,'FOUR YEARS',short)
    assert Path(record['file_path']).name=='short_cover.png'
    assert Image.open(record['file_path']).size==(1080,1920)
    assert record['layout']==packaging_art.COVER_LAYOUT
    assert record['geometry']['judge_top']
    for box in record['geometry']['face_boxes'].values():assert box[3]-box[1]>=.38*960
    for row in record['geometry']['type']:assert row['font_px']>=100
    assert record['visual_review']['phone_size']=='pending'
    assert short.read_bytes()==b'unchanged short'
    with pytest.raises(ValueError,match='2-4'):
        short_thumbnail.build_default(tmp_path,'THIS IS A LONG PARAGRAPH',short)


def test_default_cover_is_pending_generation_not_the_rejected_compositor(tmp_path,monkeypatch):
    """2026-09-28: the default Short cover is GENERATED from the real frame after
    Nathan approves the spend. The produce run never calls the compositor
    (short_thumbnail.build_default, rejected 2026-09-24) and makes no cover file."""
    from boydclips import cover_gen
    from test_vertical_source import _harness,_case,_docket
    seen={};pipe=_harness(tmp_path,monkeypatch,[],seen,vertical='ok')
    result=pipe.produce(_docket(),_case())
    vertical=result['short']['vertical_thumbnail']
    assert 'cover_text' not in seen                     # compositor never ran
    assert vertical['mode']==cover_gen.MODE and vertical['generation_status']==cover_gen.PENDING
    assert vertical['file_path'] is None and vertical['arrow'] is False
    assert vertical['hook_text']=='EIGHT MONTHS'
    assert 'short_cover.png' not in result['review_copy']['today_copied']
    # With the flag on, the compositor comes back (comparison only).
    pipe.cfg._data['packaging']['thumbnail']['local_compositor']=True
    result=pipe.produce(_docket(),_case())
    assert seen['cover_text']=='EIGHT MONTHS'
    assert Path(result['short']['vertical_thumbnail']['file_path']).is_file()


def test_closed_eye_source_is_rejected_before_sharpness(tmp_path,monkeypatch):
    import sys
    from types import SimpleNamespace
    source=tmp_path/'frame.png';Image.new('RGB',(640,360),'blue').save(source)
    shapes={'eyeBlinkLeft':.9,'eyeBlinkRight':.9}
    fake=SimpleNamespace(blendshapes=lambda im:[{'box':(50,50,80,90),'shapes':shapes}],
                         eyes_shut=lambda s:s['eyeBlinkLeft']>.5,penalty=lambda s:0)
    monkeypatch.setitem(sys.modules,'expression',fake)
    with pytest.raises(ValueError,match='open-eye'):
        packaging_art.choose_frame([source],'crop=640:360:0:0')
    shapes.update(eyeBlinkLeft=.05,eyeBlinkRight=.05)
    assert packaging_art.choose_frame([source],'crop=640:360:0:0')==source
