import importlib.util
from pathlib import Path
import pytest
import json
ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('followon_clean',ROOT/'tools/clean_cut.py')
clean=importlib.util.module_from_spec(spec);spec.loader.exec_module(clean)

def test_next_speakers_one_word_does_not_merge_into_previous_caption():
    words=[(0,.4,'your',False),(.4,.7,'attorney',False),(1,1.2,"he's",False)]
    lines=clean.chunks(words,boundaries=[1])
    assert [r[2] for r in lines]==['Your attorney',"he's"]
    assert lines[0][1]<=1<=lines[1][0]

def test_sentence_and_turn_boundaries_survive_small_caption_chunks():
    words=[(i*.2,i*.2+.18,str(i),False) for i in range(10)]
    lines=clean.chunks(words,max_words=3,boundaries=[.8,1.4])
    assert all(not (a<boundary<b) for a,b,_ in lines for boundary in [.8,1.4])
    assert ' '.join(r[2] for r in lines)==' '.join(str(i) for i in range(10))

def test_uncertain_phrase_is_marked_without_guessing_or_changing_other_words():
    original=[(1,1.2,'been',False),(1.2,1.4,'drawn',False),(1.4,1.6,'from',False),(1.6,1.8,'my',False)]
    out=clean.uncertain_words(original,[{'a':1.2,'b':1.4}])
    assert out==[(1,1.2,'been',False),(1.2,1.4,'[unclear]',True),(1.4,1.6,'from',False),(1.6,1.8,'my',False)]
    assert original[1][2]=='drawn'
    with pytest.raises(ValueError):clean.uncertain_words(original,[{'a':5,'b':6}])

@pytest.mark.parametrize('change',['media','offset','words','same_path_bytes'])
def test_named_revision_cannot_substitute_parent_inputs_even_with_new_review(tmp_path,change):
    spec=importlib.util.spec_from_file_location('review_renderer',ROOT/'tools/render_review_candidate.py')
    renderer=importlib.util.module_from_spec(spec);spec.loader.exec_module(renderer)
    source=tmp_path/'source.mp4';source.write_bytes(b'synthetic source')
    words=tmp_path/'words.json';words.write_text('[]')
    output=tmp_path/'parent.mp4';output.write_bytes(b'synthetic parent')
    plan={'sources':{'A':{'path':str(source),'t0':100}},'words':str(words)}
    old_plan=tmp_path/'parent.plan.json';old_plan.write_text(json.dumps(plan))
    output.with_suffix('.receipt.json').write_text(json.dumps({'output_sha256':renderer.sha(output),
        'inputs':[{'path':str(p),'sha256':renderer.sha(p)} for p in [source,words]]}))
    parent={'path':str(output),'sha256':renderer.sha(output),'plan_path':str(old_plan),'plan_sha256':renderer.sha(old_plan)}
    assert renderer.named_source_gate(plan,parent)['status']=='named_existing_revision'
    if change=='media':plan['sources']['A']['path']=str(output)
    elif change=='offset':plan['sources']['A']['t0']=101
    elif change=='words':plan['words']=str(old_plan)
    else:source.write_bytes(b'changed source, same path')
    with pytest.raises(ValueError):renderer.named_source_gate(plan,parent)
