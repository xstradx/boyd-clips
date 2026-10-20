"""Task-local preview boundary. A pass never supplies editorial approval.

Reuse the repository's chronology, name cleaning and text-censorship owners.
Refuse safety mutes until this preview renderer consumes the shared redactor.
Source/text attestations are review records, not machine proof of their truth.
"""
from copy import deepcopy
import json
import math
import re
from pathlib import Path
import sys

REPO=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(REPO/'src'),str(REPO/'tools')]
from boydclips.censor import censor
from boydclips.payoff_editor import verify_chronology
from clean_cut import clean_words

def validate(plan,review):
    if not review.get('source_video_id') or not review.get('case_key'):
        raise ValueError('Explicit source video and case binding required')
    if (review.get('required_audio_mutes') or plan.get('mute_spans')
            or any(s.get('mute_spans') for s in plan['sources'].values())
            or any(c.get('mute_spans') for c in plan['timeline'])):
        raise ValueError('Preview renderer does not apply required audio mutes; refuse')
    if any(row.get('kind') not in {'court','sting','end'} for row in plan['timeline']):
        raise ValueError('Unvalidated narration/card route; refuse')
    court=[r for r in plan['timeline'] if r['kind']=='court']
    previews=[r for r in court if r.get('id')=='cold']
    if previews and (len(previews)!=1 or court[0] is not previews[0] or not review.get('allow_longform_preview')):
        raise ValueError('Only one declared leading long-form preview is allowed')
    body=[r for r in court if r.get('id')!='cold']
    verify_chronology({'segments':[[r['a'],r['b']] for r in body]})
    for row in court:
        alias=row['src']; src=plan['sources'][alias]; evidence=review['source_windows'][alias]
        if evidence['source_video_id']!=review['source_video_id'] or evidence['case_key']!=review['case_key']:
            raise ValueError('Mixed source/case identity')
        if Path(evidence['path']).resolve()!=Path(src['path']).resolve():
            raise ValueError('Source path changed after identity review')
        if float(evidence['t0'])!=float(src['t0']):
            raise ValueError('Source clock mismatch')
        a,b=float(row['a']),float(row['b'])
        if not all(math.isfinite(v) for v in (a,b)) or not evidence['t0']<=a<b<=evidence['end']:
            raise ValueError('Cut leaves verified source bounds')
    supports=review.get('text_support',{})
    for i,row in enumerate(plan.get('overlays',[])):
        if 'text' not in row: continue
        support=supports.get(str(i),{})
        if support.get('text')!=row['text'] or not support.get('evidence'):
            raise ValueError(f'Overlay {i} lacks exact text support record')
        t=float(row.get('t',row.get('a',float('nan'))))
        clips=row.get('clips')
        if not any(c['a']<=t<c['b'] and (not clips or c.get('id') in clips) for c in court):
            raise ValueError('Overlay timestamp is outside its selected source clip')
    if plan.get('caption_fixes')!=review.get('reviewed_caption_fixes',{}):
        raise ValueError('Caption replacements changed since source review')
    return {'chronology':'body_source_order_pass','audio_mutes':'none_declared',
            'source_identity':'explicit_review_binding','overlay_support':'explicit_review_records',
            'editorial_status':'candidate_pending_human_review'}

def display_words(rows,names,fixes):
    # Existing cleaner preserves ASCII apostrophes but strips curly ones.
    # Expand at this one owner boundary so both possessive spellings match.
    aliases={str(n).lower() for n in names}
    aliases|={n+s for n in list(aliases) for s in ("'s",'s')}
    tokens=[(float(r['t']),float(r['e']),str(r['w']),str(r.get('sent_end'))=='True') for r in rows]
    titles={'mr':'Mr','ms':'Ms','mrs':'Mrs','miss':'Miss'}
    for i in range(len(tokens)-1):
        a,b,w,end=tokens[i]
        title=w.lower().rstrip('.,')
        next_core=re.sub(r"[^A-Za-z']",'',tokens[i+1][2]).lower()
        if title in titles and next_core in aliases:
            # The shared cleaner owns title deletion, but recognises only its
            # canonical case. Normalize only an honorific directly before a
            # selected name; ordinary 'miss' elsewhere remains untouched.
            tokens[i]=(a,b,titles[title],end)
    return [{'t':a,'e':b,'w':censor(w),'sent_end':end}
            for a,b,w,end in clean_words(tokens,aliases,fixes)]

def effective_plan(plan,review,word_rows,word_path):
    result=validate(plan,review)
    # Keep phrase replacements owned by clean_cut and apply them once there.
    words=display_words(word_rows,plan.get('names',[]),{})
    prepared=deepcopy(plan)
    prepared.update(words=str(word_path),names=[],
                    caption_fixes={k:censor(v) for k,v in plan.get('caption_fixes',{}).items()})
    for row in prepared.get('overlays',[])+prepared['timeline']:
        if 'text' in row: row['text']=censor(row['text'])
    return prepared,words,result
