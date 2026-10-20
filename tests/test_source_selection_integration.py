from __future__ import annotations
import argparse,contextlib,hashlib,json,tempfile,sqlite3
from pathlib import Path
from types import SimpleNamespace,MethodType
import unittest
from unittest.mock import Mock,patch
from boydclips import cli,pipeline,source_selection as ss,source_exclusions,transcribe,longform
from boydclips.config import Config
from boydclips.discover import Docket
from boydclips.transcribe import Transcript,Word
from boydclips.state import Store

VIDEO='FrQqdT6I4yM'
KEY=VIDEO+':7359'

class IntegrationTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        row=next(r for r in json.loads((Path(__file__).parent/'fixtures/source_selection_heldout.json').read_text(encoding='utf-8'))['items'] if r['case_key']==KEY)
        self.transcript=Transcript(VIDEO,[Word(w['t'],w['w']) for w in row['words']],source=row['transcript_source'])
        self.case={'start_s':7359.,'end_s':7760.,'story_windows':[[7359.,7760.]],'eligible':True,
                   'safety':{'safety_pass':True},'total_score':100.,'summary':'Very high old score',
                   'cause_number':'2025CR002719','audio_quality':5}
        self.docket=Docket(VIDEO,'Source hearing',8000,'2025-07-21','unknown')
        cfg=Config({'paths':{'state_db':str(self.root/'state.sqlite3')},'output':{'clips_per_day':1},
                    'analysis':{'gates':{'recheck_selection':False},'max_model_calls_per_run':20}})
        p=pipeline.Pipeline.__new__(pipeline.Pipeline);p.cfg=cfg;p.work=self.root/'work';p.out=self.root/'out'
        p._analyzer=SimpleNamespace(calls_used=0,reserved_calls=0)
        p.store=SimpleNamespace(case_key=lambda video,start:f'{video}:{round(start)}',
            case_windows=lambda *a:[[7359.,7760.]],next_case_start=lambda *a:None,
            mark_docket=Mock(),save_case=Mock(),reset_unpublished_clips=Mock())
        p._prior_work=lambda:SimpleNamespace(block=lambda *a:None)
        p.discover=lambda:[self.docket]
        p.analyze_docket=lambda docket:[self.case]
        p.restamp_bangers=lambda:0
        p._bank_candidates=lambda *a:[]
        p._repeat_tiebreak=lambda video,cases:cases
        p._write_daily_record=Mock()
        p._hearing_lock=lambda *a:contextlib.nullcontext()
        p._short_viability=lambda *a:{'ok':True,'reason':''}
        p.cleanup=Mock();p.close=Mock()
        self.events=[];self.select=False;self.challenge=True
        p._analyzer._complete=self.complete
        p._produce_attempt=self.render
        self.pipe=p
    def complete(self,label,version,system,user,schema):
        self.events.append(label)
        if label=='source_selection':
            source=json.loads(user)['hearings'][0]
            # Real, held-out U-Haul source quotes, not invented score fixtures.
            row={'case_key':KEY,'decision':'select' if self.select else 'hold',
                 'goal':'Resolve the new theft indictment through existing probation',
                 'conflict':'Does no contact mean every U-Haul or only one location?',
                 'stakes':'Dismissal and amended probation conditions',
                 'reason':'The unusual restriction is the actual outcome, unlike an isolated joke',
                 'opening_explanation':'A location-specific question earns a nationwide-scope clarification',
                 'uncertainties':['Native captions; no audio/visual verification'],
                 'setup':[{'a':7623.28,'b':7632.32,'quote':'also no contact with U-Haul'}],
                 'exchange':[{'a':7635.76,'b':7647.7,'quote':'Is that every U-Haul'}],
                 'disposition':[{'a':7709.199,'b':7731.84,'quote':'no contact with U-Haul'}],
                 'arguments':[]}
            return {'decisions':[row],'ranked_keys':[KEY] if self.select else [],
                    'comparison':'This complete exchange merits review; routine warnings without an outcome do not.'}
        return {'checks':[{'case_key':KEY,'supported':self.challenge,'reason':'Only amendment/dismissal is supported',
                           'uncertainties':['No audio/visual verification']}]}
    def render(self,docket,case,attempt,**kwargs):
        self.events.append('render_stub')
        folder=self.root/'review';folder.mkdir(exist_ok=True)
        self.assertIn('source_selection_receipt',case)
        self.assertFalse(case['source_selection_receipt']['publishing_permission'])
        return {'review_dir':str(folder),'longform':{},'short':{},'package':{'hook_line':'Every U-Haul?'},
                'source_selection':case['source_selection_receipt']}
    def invoke_cli(self):
        args=argparse.Namespace(case=None,at=None,daily=True,moment=None,short_only=False,
                                dry_run=False,limit=1,verbose=False,receipt=None)
        # Real CLI -> real run_daily -> real source comparison -> real produce
        # -> real source receipt check. Only external work and final media are stubs.
        with patch.object(cli,'Pipeline',return_value=self.pipe),patch.object(cli,'setup_logging'),\
             patch.object(pipeline,'get_transcript',return_value=self.transcript),\
             patch.object(pipeline.readiness,'validate_candidate_bundle',return_value={'ready':True}),\
             patch.object(pipeline,'publish_pair',return_value={'skipped':['approval required']}) as publish:
            code=cli.cmd_run(args)
        return code,publish
    def test_high_old_score_incomplete_case_zero_pass_stops_all_downstream(self):
        code,publish=self.invoke_cli()
        self.assertEqual(code,0);self.assertEqual(self.events,['source_selection'])
        publish.assert_not_called()
        self.assertEqual(self.pipe._write_daily_record.call_args.args[-1],'held_source_selection_zero_pass')
    def test_actual_daily_and_shared_produce_reach_new_components_in_order(self):
        self.select=True;code,publish=self.invoke_cli()
        self.assertEqual(code,0)
        self.assertEqual(self.events,['source_selection','source_selection_verify','render_stub'])
        self.assertEqual(publish.call_count,1)
        path=next((self.pipe.out/'selection').glob('*.json'))
        artifact=self.case['source_selection_artifact']
        self.assertEqual(artifact['sha256'],hashlib.sha256(path.read_bytes()).hexdigest())
        self.assertFalse(json.loads(path.read_text(encoding='utf-8'))['human_approved'])
    def test_independent_rejection_blocks_render_and_publish(self):
        self.select=True;self.challenge=False;_,publish=self.invoke_cli()
        self.assertEqual(self.events,['source_selection','source_selection_verify']);publish.assert_not_called()
    def test_unavailable_or_malformed_selection_records_hold_before_downstream(self):
        for reply in (None, [], {}):
            self.pipe._analyzer._complete=lambda *args,value=reply:value
            with patch.object(pipeline,'get_transcript',return_value=self.transcript):
                result=self.pipe.run_daily()
            self.assertEqual(result,[])
            self.assertEqual(self.pipe._write_daily_record.call_args.args[-1],'held_source_selection')
        self.assertNotIn('render_stub',self.events)
    def test_explicit_produce_cannot_bypass_or_trust_changed_artifact(self):
        self.select=True
        with patch.object(pipeline,'get_transcript',return_value=self.transcript):
            self.pipe.produce(self.docket,self.case)
            Path(self.case['source_selection_artifact']['path']).write_text('{}',encoding='utf-8')
            with self.assertRaises(pipeline.EditorialHoldError):self.pipe.produce(self.docket,self.case)
        self.assertEqual(self.events.count('render_stub'),1)
    def test_unknown_viability_blocks_before_media(self):
        self.select=True;self.pipe._short_viability=lambda *a:{'ok':None,'reason':'alignment unavailable'}
        with patch.object(pipeline,'get_transcript',return_value=self.transcript):
            with self.assertRaises(pipeline.EditorialHoldError):self.pipe.produce(self.docket,self.case)
        self.assertNotIn('render_stub',self.events)
    def test_failed_safety_audio_or_jury_never_calls_model_or_media(self):
        for updates in ({'safety':{'safety_pass':False}},{'audio_quality':None},{'proceeding_type':'trial_segment'}):
            case={**self.case,**updates}
            with self.assertRaises(pipeline.EditorialHoldError):self.pipe.produce(self.docket,case)
        self.assertEqual(self.events,[])
    def test_canonical_current_held_rejected_sources_are_blocked(self):
        data,_receipt=source_exclusions.inventory()
        for vid,start,end in [('uh1SU4uK5uk',1435,2137),('CfPsASi2fdU',8614,9123),
                ('PPoxJB2Baa4',10096,10229),('d3RTFROyuBw',9332,9450),
                ('RyvEQ6E7LZY',11460,12000),('-2mn6E0yv4I',8203,8500)]:
            self.assertIsNotNone(source_exclusions.block(data,vid,start,end),vid)
    def test_unchanged_negative_review_is_consumed_and_changed_transcript_reopens(self):
        with patch.object(pipeline,'get_transcript',return_value=self.transcript):
            self.pipe._compare_source_candidates([(self.docket,self.case,'new',0)])
        cache=transcribe.cache_file(self.pipe.work/VIDEO,VIDEO)
        cache.parent.mkdir(parents=True,exist_ok=True);cache.write_text(self.transcript.to_json(),encoding='utf-8')
        self.pipe.store.get_case=lambda key:self.case
        self.assertEqual(self.pipe._source_reviewed_keys(),{KEY})
        self.transcript.words[-1].w+=' changed'
        cache.write_text(self.transcript.to_json(),encoding='utf-8')
        self.assertEqual(self.pipe._source_reviewed_keys(),set())
    def test_source_bank_explores_later_hearings_after_unchanged_zero_pass(self):
        # The same next-hearing boundary must be known at both observations;
        # learning a new boundary legitimately reopens the source review.
        self.pipe.store.next_case_start=lambda *a:7800.
        with patch.object(pipeline,'get_transcript',return_value=self.transcript):
            self.pipe._compare_source_candidates([(self.docket,self.case,'new',0)])
        cache=transcribe.cache_file(self.pipe.work/VIDEO,VIDEO);cache.parent.mkdir(parents=True,exist_ok=True)
        cache.write_text(self.transcript.to_json(),encoding='utf-8')
        conn=sqlite3.connect(':memory:');conn.row_factory=sqlite3.Row;self.addCleanup(conn.close)
        conn.execute('CREATE TABLE dockets(video_id TEXT,title TEXT,duration_s REAL,docket_date TEXT)')
        conn.execute('CREATE TABLE cases(case_key TEXT,video_id TEXT,start_s REAL,end_s REAL,cause_number TEXT,payload TEXT,safety_pass INTEGER,total_score REAL)')
        conn.execute('INSERT INTO dockets VALUES(?,?,?,?)',(VIDEO,'Fixture source',10000,'2025-07-21'))
        for a,b in [(7359,7760),(7800,7980),(8000,8180)]:
            case={**self.case,'start_s':a,'end_s':b,'story_windows':[[a,b]]}
            conn.execute('INSERT INTO cases VALUES(?,?,?,?,?,?,?,?)',(f'{VIDEO}:{a}',VIDEO,a,b,'',json.dumps(case),1,0))
        store=Store.__new__(Store);store._conn=conn;self.pipe.store=store
        self.pipe._bank_candidates=MethodType(pipeline.Pipeline._bank_candidates,self.pipe)
        rows=self.pipe._bank_candidates(1,set())
        self.assertEqual([c['start_s'] for _,c,_,_ in rows],[7800,8000])
        self.assertNotIn(KEY,[store.case_key(d.video_id,c['start_s']) for d,c,_,_ in rows])
    def test_independent_verifier_rejection_skips_repeat_model_work_and_changed_window_reopens(self):
        self.select=True;self.challenge=False
        with patch.object(pipeline,'get_transcript',return_value=self.transcript):
            self.assertEqual(self.pipe._compare_source_candidates([(self.docket,self.case,'new',0)]),[])
        cache=transcribe.cache_file(self.pipe.work/VIDEO,VIDEO);cache.parent.mkdir(parents=True,exist_ok=True)
        cache.write_text(self.transcript.to_json(),encoding='utf-8');self.pipe.store.get_case=lambda key:self.case
        self.assertEqual(self.pipe._source_reviewed_keys(),{KEY})
        self.events.clear()
        with patch.object(pipeline,'get_transcript',side_effect=AssertionError('unchanged rejected source must not be reread')):
            self.assertEqual(self.pipe._compare_source_candidates([(self.docket,self.case,'new',0)]),[])
        self.assertEqual(self.events,[])
        self.case['story_windows']=[[7359.,7758.]]
        self.assertEqual(self.pipe._source_reviewed_keys(),set())
    def test_daily_and_explicit_complete_hearing_stay_full_pair_below_eight_minutes(self):
        self.select=True
        self.pipe.cfg._data['output'].update({'longform':{'min_duration_s':0,'pad_before_s':4,'pad_after_s':3},'short':{}})
        del self.pipe.__dict__['_produce_attempt']
        self.pipe._story_memory=lambda *a:None
        reached=[]
        class StopBeforeMedia(RuntimeError):pass
        def stop(folder,workflow):
            reached.append(workflow);raise StopBeforeMedia('test boundary, before review folder/download')
        self.pipe._prepare_review_dir=stop
        with patch.object(pipeline,'get_transcript',return_value=self.transcript),\
             patch.object(longform,'resolve_sting',return_value=self.root/'sting.mp4'):
            with self.assertRaises(pipeline.DailyRunError):self.pipe.run_daily()
            with self.assertRaises(StopBeforeMedia):self.pipe.produce(self.docket,self.case)
        self.assertEqual(reached,['full_pair','full_pair'])

if __name__=='__main__':unittest.main()
