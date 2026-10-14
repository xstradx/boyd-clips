import math
import sys
from pathlib import Path
import pytest
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from house_subscribe import placement, add_to_composition, frame, SIZE

BASE={"enabled":True,"at_s":400,"x":55,"y":44,"reason":"Selected pause after the current topic; clear upper-left wall"}

def test_enabled_placement():
    assert placement(BASE,828.573)=={"at_s":400,"x":55,"y":44,"duration_s":4}

@pytest.mark.parametrize("config",[None,{}, {"enabled":False,"at_s":float('nan')}])
def test_disabled_is_inert(config):
    assert placement(config,800) is None

@pytest.mark.parametrize("change",[{"at_s":-1},{"at_s":799},{"at_s":math.nan},{"x":-1},{"x":1600},{"y":900},{"reason":""},{"protected_spans":[[399,402]]}])
def test_rejects_unsafe_placement(change):
    with pytest.raises(ValueError): placement({**BASE,**change},800)

def test_editor_selected_nonmiddle_beat_allowed():
    assert placement({**BASE,"at_s":80},800)['at_s']==80

def test_disabled_has_no_input_or_graph_cost():
    cmd=[];graph=[]
    assert add_to_composition(cmd,graph,'base',2,'absent.mov',None)=='base'
    assert cmd==graph==[]

def test_exact_single_overlay_and_no_audio(tmp_path):
    asset=tmp_path/'asset.mov';asset.write_bytes(b'example')
    cmd=[]; graph=[]
    assert add_to_composition(cmd,graph,'o3',5,asset,placement(BASE,800))=='vsubscribe'
    assert cmd.count('-i')==1 and len(graph)==1
    assert 'repeatlast=0' in graph[0] and 'lt(t,404.000000)' in graph[0]
    assert ':a]' not in graph[0]

def test_missing_asset_is_failure():
    with pytest.raises(FileNotFoundError): add_to_composition([],[],'base',1,'not_there.mov',placement(BASE,800))

def test_transparent_bounds_and_motion():
    font=Path('C:/Users/natha/Projects/boyd-clips/assets/fonts/Archivo-Var.ttf')
    assert frame(0,font).getbbox() is None and frame(4,font).getbbox() is None
    a,b=frame(1,font),frame(2.2,font)
    assert a.size==SIZE and a.mode=='RGBA' and a.getpixel((0,0))[3]==0
    assert a.tobytes()!=b.tobytes()
