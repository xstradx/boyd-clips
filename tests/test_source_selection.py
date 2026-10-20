from __future__ import annotations
import copy
import json
from pathlib import Path
import unittest
from unittest.mock import patch

from boydclips import source_selection as ss
from boydclips.transcribe import Transcript,Word
from boydclips import banger_finder

DIRECTION='Complete story; actual outcome; any clear speaker; human approval.'

def item():
    tr=Transcript('abcdefghijk',[Word(10,'I want probation'),Word(20,'You missed reporting'),Word(130,'The court retains jurisdiction')])
    return ss.candidate(tr.video_id,'abcdefghijk:10',[[0,145]],tr,DIRECTION),tr

def decision(key='abcdefghijk:10',select=True):
    return {'case_key':key,'decision':'select' if select else 'hold','goal':'Remain on probation',
        'conflict':'Reporting failures dispute','stakes':'Custody','reason':'Complete response and qualified ruling',
        'opening_explanation':'Request versus missed reporting is understandable','uncertainties':['Text review only'],
        'setup':[{'a':10,'b':11,'quote':'I want probation'}],
        'exchange':[{'a':20,'b':21,'quote':'You missed reporting'}],
        'disposition':[{'a':130,'b':131,'quote':'The court retains jurisdiction'}],'arguments':[]}

def response(select=True):
    return {'decisions':[decision(select=select)],'ranked_keys':['abcdefghijk:10'] if select else [],
            'comparison':'This actual complete exchange is stronger than routine paperwork; zero is allowed.'}

def reviewed(select=True,supported=True):
    source,tr=item()
    def call(label,*args):
        return response(select) if label=='source_selection' else {'checks':[{
            'case_key':source['case_key'],'supported':supported,'reason':'Qualification preserved',
            'uncertainties':['No audio or visual review']}]}
    return source,tr,ss.compare([source],DIRECTION,call)

class SourceSelectionTests(unittest.TestCase):
    def test_complete_supported_story_advances_without_approval(self):
        source,tr,review=reviewed()
        receipt=ss.require_current(review,source,DIRECTION,[[0,145]])
        self.assertFalse(receipt['publishing_permission']);self.assertFalse(receipt['human_approved'])
    def test_zero_pass_never_calls_verifier(self):
        source,_=item();calls=[]
        review=ss.compare([source],DIRECTION,lambda label,*args:(calls.append(label),response(False))[1])
        self.assertEqual(review['accepted_keys'],[]);self.assertEqual(calls,['source_selection'])
    def test_independent_disagreement_holds(self):
        source,tr,review=reviewed(supported=False)
        self.assertEqual(review['accepted_keys'],[])
        with self.assertRaises(ss.SelectionHold):ss.require_current(review,source,DIRECTION)
    def test_missing_or_invented_ruling_fails(self):
        source,_=item();bad=response();bad['decisions'][0]['disposition'][0]['quote']='Twenty five years in prison'
        with self.assertRaises(ss.SelectionHold):ss.validate_decisions([source],bad)
        bad=response();bad['decisions'][0]['disposition']=[]
        with self.assertRaises(ss.SelectionHold):ss.validate_decisions([source],bad)
    def test_unaccounted_case_or_duplicate_rank_fails(self):
        source,_=item();bad=response();bad['ranked_keys']*=2
        with self.assertRaises(ss.SelectionHold):ss.validate_decisions([source],bad)
        bad=response();bad['decisions']=[]
        with self.assertRaises(ss.SelectionHold):ss.validate_decisions([source],bad)
    def test_source_and_direction_changes_invalidate(self):
        source,tr,review=reviewed()
        with self.assertRaises(ss.SelectionHold):ss.require_current(review,source,DIRECTION+' changed')
        tr.words.insert(2,Word(60,'material new testimony'))
        changed=ss.candidate(tr.video_id,source['case_key'],source['windows'],tr,DIRECTION)
        with self.assertRaises(ss.SelectionHold):ss.require_current(review,changed,DIRECTION)
    def test_proposal_change_after_verification_fails(self):
        source,tr,review=reviewed();review['selection']['comparison']='Changed after verification'
        with self.assertRaises(ss.SelectionHold):ss.require_current(review,source,DIRECTION)
    def test_hold_cannot_be_promoted_by_editing_accepted_keys(self):
        source,tr,review=reviewed(select=False)
        review['accepted_keys']=[source['case_key']]
        review['verification']={'checks':[{'case_key':source['case_key'],'supported':True,'reason':'invented','uncertainties':[]}]}
        with self.assertRaises(ss.SelectionHold):ss.require_current(review,source,DIRECTION)
    def test_empty_story_receipt_and_decreasing_word_times_fail(self):
        with self.assertRaises(ss.SelectionHold):ss.require_story_spans({},[[0,100]])
        source,tr=item();tr.words.reverse()
        with self.assertRaises(ss.SelectionHold):ss.candidate(tr.video_id,source['case_key'],[[0,145]],tr,DIRECTION)
    def test_render_cannot_leave_review_or_drop_disposition(self):
        source,tr,review=reviewed();receipt=ss.require_current(review,source,DIRECTION)
        with self.assertRaises(ss.SelectionHold):ss.require_current(review,source,DIRECTION,[[0,150]])
        with self.assertRaises(ss.SelectionHold):ss.require_story_spans(receipt,[[0,103]])
        ss.require_story_spans(receipt,[[0,145]])
    def test_argument_cut_and_reorder_fail(self):
        receipt={'decision':decision()};receipt['decision']['arguments']=[{'a':40,'b':45,'quote':'defense argument'}]
        with self.assertRaises(ss.SelectionHold):ss.require_story_spans(receipt,[[0,39],[46,145]])
        with self.assertRaises(ss.SelectionHold):ss.require_story_spans(receipt,[[100,145],[0,99]])
    def test_source_identity_and_overlarge_window_fail(self):
        source,tr=item()
        with self.assertRaises(ss.SelectionHold):ss.candidate('other_video','other_video:10',[[0,145]],tr,DIRECTION)
        with self.assertRaises(ss.SelectionHold):ss.candidate(tr.video_id,source['case_key'],[[0,1900]],tr,DIRECTION)
    def test_cache_needs_identity_words_direction_complete_scan(self):
        _,tr=item()
        basis=banger_finder.cache_basis(tr)
        saved={'version':banger_finder.VERSION,'video_id':tr.video_id,'evidence_basis':basis,
               'errors':[],'windows':len(basis['scan_windows']),'bangers':[]}
        self.assertTrue(banger_finder.cache_current(saved,tr))
        for field,value in [('video_id','wrong'),('errors',[{'error':'failed'}]),('windows',100),('evidence_basis',{})]:
            broken=copy.deepcopy(saved);broken[field]=value
            self.assertFalse(banger_finder.cache_current(broken,tr),field)
        with patch.object(banger_finder,'creative_direction',return_value='changed'):
            self.assertFalse(banger_finder.cache_current(saved,tr))
        self.assertFalse(banger_finder.cache_current(saved,None))
    def test_real_heldout_inventory_retains_uncertainty_and_source(self):
        data=json.loads((Path(__file__).parent/'fixtures/source_selection_heldout.json').read_text(encoding='utf-8'))
        self.assertEqual(len(data['items']),5)
        by={x['source_video_id']:x for x in data['items']}
        self.assertEqual(by['50L_VvhYRXs']['research_route'],'hold')
        self.assertEqual(by['hLkacu7GObk']['research_route'],'uncertain')
        self.assertIn('jurisdiction',by['l19Ijva3Rsk']['reason'])
        for row in data['items']:
            tr=Transcript(row['source_video_id'],[Word(w['t'],w['w']) for w in row['words']],source=row['transcript_source'])
            got=ss.candidate(tr.video_id,row['case_key'],row['windows'],tr,DIRECTION)
            self.assertGreater(len(got['words']),100)
            self.assertFalse(row['audio_listened']);self.assertFalse(row['frames_reviewed'])

if __name__=='__main__':unittest.main()
