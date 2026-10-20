"""Bounded local named-revision export; no publishing, model or TTS calls."""
from pathlib import Path
import argparse,json,sys,subprocess,hashlib,time,math
CODE=Path(__file__).resolve().parents[1];BASE=CODE.parent;OUTPUT_ROOT=BASE/'followon'
sys.path[:0]=[str(CODE/'src'),str(CODE/'tools')]
import clean_cut
from draft_guard import effective_plan
from boydclips.source_selection import require_house_plan
from boydclips.creative_direction import current as creative_direction

def sha(path):return hashlib.file_digest(Path(path).open('rb'),'sha256').hexdigest()

def named_source_gate(plan,parent):
    if sha(parent['path'])!=parent['sha256'] or sha(parent['plan_path'])!=parent['plan_sha256']:
        raise ValueError('Named parent artifact/plan changed')
    previous=json.loads(Path(parent['plan_path']).read_text(encoding='utf-8'))
    def media(p):
        return {k:(str(Path(v['path']).resolve()),float(v['t0'])) for k,v in p['sources'].items()}
    if media(plan)!=media(previous) or Path(plan['words']).resolve()!=Path(previous['words']).resolve():
        raise ValueError('Named revision substituted parent media, words or timebase')
    receipt_path=Path(parent['path']).with_suffix('.receipt.json')
    receipt=json.loads(receipt_path.read_text(encoding='utf-8'))
    if receipt.get('output_sha256')!=parent['sha256']:
        raise ValueError('Named parent receipt does not identify parent output')
    inputs={str(Path(r['path']).resolve()):r['sha256'] for r in receipt['inputs']}
    for path in [Path(plan['words']),*[Path(s['path']) for s in plan['sources'].values()]]:
        if inputs.get(str(path.resolve()))!=sha(path):
            raise ValueError('Named parent consumed input bytes changed')
    return {'status':'named_existing_revision','parent_receipt':str(receipt_path),'publishing_permission':False}

def main():
    ap=argparse.ArgumentParser();ap.add_argument('plan',type=Path);args=ap.parse_args()
    p=json.loads(args.plan.read_text(encoding='utf-8'));rpath=args.plan.with_suffix('.review.json')
    review=json.loads(rpath.read_text(encoding='utf-8'));out=Path(p['out']).resolve()
    if not out.is_relative_to(OUTPUT_ROOT.resolve()) or out.exists():raise ValueError('Only new follow-on outputs may render')
    parent=review.get('revision_of') or {}
    fresh=review.get('mode')=='fresh_source'
    def source_gate():
        if not fresh:
            return named_source_gate(p,parent)
        bound=review.get('house_source_plan') or {}
        if len(p['sources'])!=1:raise ValueError('Fresh local draft requires one bound source')
        source=next(iter(p['sources'].values()))
        if (Path(source['path']).resolve()!=Path(bound['source']).resolve() or source['t0']!=bound['offset']
                or Path(p['words']).resolve()!=Path(bound['source_words']).resolve()):
            raise ValueError('Fresh renderer inputs differ from the consumed-source contract')
        pieces=[[c['a'],c['b']] for c in p['timeline'] if c['kind']=='court' and c.get('id')!='cold']
        return require_house_plan(bound,creative_direction(),actual_body_windows=pieces)
    selection_check=source_gate()
    for key in ('caption_boundaries_s','caption_uncertainties'):
        if p.get(key,[])!=review.get(key,[]):raise ValueError('Caption review inputs changed')
    if not review.get('caption_evidence'):raise ValueError('Caption source/uncertainty evidence required')
    for t in p.get('caption_boundaries_s',[]):
        if not math.isfinite(t) or not any(c['a']<=t<c['b'] for c in p['timeline'] if c['kind']=='court'):
            raise ValueError('Caption boundary leaves selected source')
    for span in p.get('caption_uncertainties',[]):
        if not any(c['a']<=span['a']<span['b']<=c['b'] for c in p['timeline'] if c['kind']=='court'):
            raise ValueError('Caption uncertainty leaves selected source')
    wordpath=out.with_suffix('.display-words.json');effective=out.with_suffix('.effective-plan.json')
    if wordpath.exists() or effective.exists():raise ValueError('Prepared inputs exist; inspect rather than overwrite')
    prepared,words,guard=effective_plan(p,review,json.loads(Path(p['words']).read_text(encoding='utf-8')),wordpath)
    out.parent.mkdir(exist_ok=True)
    wordpath.write_text(json.dumps(words,indent=2)+'\n',encoding='utf-8')
    effective.write_text(json.dumps(prepared,indent=2)+'\n',encoding='utf-8')
    paths=[args.plan,rpath,effective,wordpath,Path(p['words']),Path(__file__),
        CODE/'tools/draft_guard.py',CODE/'tools/clean_cut.py',CODE/'src/boydclips/source_frame.py',
        CODE/'src/boydclips/censor.py',CODE/'src/boydclips/payoff_editor.py',
        clean_cut.CAP_FONT,clean_cut.HEAD_FONT,clean_cut.LABEL_FONT,clean_cut.LOGO,clean_cut.BED,
        *[Path(s['path']) for s in p['sources'].values()]]
    if parent:paths += [Path(parent['path']),Path(parent['plan_path']),Path(selection_check['parent_receipt'])]
    if fresh:
        hp=review['house_source_plan'];contract=hp['source_contract']
        paths += [Path(hp['source_contract_artifact']['path']),Path(hp['source_selection_artifact']['path']),
            *[Path(contract[key]['path']) for key in ('manifest','section','speakers_words','source_words')],
            CODE/'src/boydclips/source_selection.py',CODE/'prompts/editorial_direction.md']
    inputs=[{'path':str(path.resolve()),'sha256':sha(path)} for path in paths]
    original=subprocess.Popen
    def bounded(cmd,*a,**kw):
        if isinstance(cmd,list) and cmd and Path(cmd[0]).name.lower() in ('ffmpeg','ffmpeg.exe'):
            cmd=[cmd[0],'-threads','4','-filter_threads','2','-filter_complex_threads','2',*cmd[1:]]
        return original(cmd,*a,**kw)
    subprocess.Popen=bounded
    started=time.monotonic();clean_cut.build(effective)
    for row in inputs:
        if sha(row['path'])!=row['sha256']:raise ValueError('Render input changed')
    selection_check=source_gate()
    receipt={'output':str(out),'output_sha256':sha(out),'inputs':inputs,'guard':guard,
        'elapsed_s':round(time.monotonic()-started,2),'named_parent':parent,'fresh_source':fresh,
        'source_selection_check':selection_check,
        'changes':['full available court camera proportionately fitted','caption display boundaries','honest uncertain-phrase marker'],
        'audio_edits':('source-backed preview followed by chronological body; no guessed words or new VO' if fresh else 'same continuous court audio/source range as parent; no guessed words or new VO'),
        'model_vision':False,'paid_calls':0,'status':'candidate_pending_listening_visual_editorial_review'}
    out.with_suffix('.receipt.json').write_text(json.dumps(receipt,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(receipt))
if __name__=='__main__':main()
