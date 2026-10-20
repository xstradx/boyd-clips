"""Canonical story exclusions supplement incomplete DB publication history."""
from __future__ import annotations
import hashlib,json,re
from pathlib import Path
from .source_selection import SelectionHold

DEFAULT=Path(__file__).resolve().parents[2]/'config/story_exclusions.json'

def causes(value):
    return set(re.findall(r'20\d{2}cr\d+',re.sub(r'[^a-z0-9]','',str(value or '').lower())))

def inventory(path=None):
    target=Path(path) if path else DEFAULT
    try:
        raw=target.read_bytes(); data=json.loads(raw)
    except (OSError,ValueError) as exc:
        raise SelectionHold('canonical story exclusions unavailable; reconcile before new production') from exc
    if data.get('schema')!='ttt.story-exclusions.v1' or not isinstance(data.get('blocked'),list):
        raise SelectionHold('canonical story exclusions malformed')
    return data,{'path':str(target),'sha256':hashlib.sha256(raw).hexdigest(),
                 'as_of':data.get('as_of'),'scope':data.get('scope'),
                 'unresolved':data.get('unresolved',[])}

def block(data,video_id,start,end,cause_number=None):
    for prior in data['blocked']:
        same_cause=bool(causes(cause_number)&causes(prior.get('cause_number')))
        same_key=prior.get('case_key')==f'{video_id}:{round(start)}'
        bounds=prior.get('source_windows')
        same_source=prior.get('source_video_id')==video_id
        overlap=same_source and (not bounds or any(min(float(end),float(b))>max(float(start),float(a)) for a,b in bounds))
        if same_key or same_cause or overlap:
            return f"{prior.get('kind','on record')}: {prior.get('case_key') or prior.get('source_video_id')}"
    return None
