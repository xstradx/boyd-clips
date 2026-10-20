"""Persisted manifest -> actual prep resolver -> actual planner -> shared render guard.

No media probing/rendering, model call, credential loader or publishing.
"""
import hashlib,importlib.util,json,tempfile
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from boydclips import pipeline,source_selection as ss
from boydclips.config import Config
from boydclips.discover import Docket
from test_source_selection import reviewed,DIRECTION

ROOT=Path(__file__).resolve().parents[1]
def tool(name):
    spec=importlib.util.spec_from_file_location('isolated_'+name,ROOT/'tools'/(name+'.py'))
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module);return module
prep_tool=tool('house_prep');planner=tool('house_plan')

def default(schema):
    if schema['type']=='object':return {k:default(schema['properties'][k]) for k in schema.get('required',[])}
    if schema['type']=='array':return []
    if schema['type']=='number':return 0
    return schema.get('enum',[''])[0]

class HouseHandoffTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name)
        self.item,self.transcript,self.review=reviewed()
        self.receipt=ss.require_current(self.review,self.item,DIRECTION)
        selection=self.root/'selection.json';selection.write_text(json.dumps(self.review,indent=2),encoding='utf-8')
        self.artifact={'path':str(selection),'sha256':hashlib.sha256(selection.read_bytes()).hexdigest()}
        self.source=self.root/'fixture.mp4';self.source.write_bytes(b'fixture identity bytes; never decoded')
        Path(str(self.source)+'.section.json').write_text(json.dumps({'t0_source_s':0,'section_window_s':[0,145]}),encoding='utf-8')
        self.folder=self.root/'2026-10-16_abcdefghijk_10';self.folder.mkdir()
        (self.folder/'speakers_words.json').write_text('[]',encoding='utf-8')
    def manifest(self):
        p=pipeline.Pipeline.__new__(pipeline.Pipeline)
        p.cfg=Config({'analysis':{'model':'offline-fixture'}})
        p.store=SimpleNamespace(case_key=lambda *a:self.item['case_key'])
        p._analyzer=SimpleNamespace(prompt_versions={},usage_events=[],calls_used=0)
        case={'start_s':10,'end_s':140,'story_windows':[[10,140]],'safety':{'safety_pass':True},'scores':{},'total_score':0,
              'source_selection_receipt':self.receipt,'source_selection_artifact':self.artifact}
        class StopAfterManifest(RuntimeError):pass
        p._write_packaging_txt=lambda *a:(_ for _ in ()).throw(StopAfterManifest())
        with patch.object(pipeline.readiness,'stamp_manifest'),patch.object(pipeline,'creative_direction',return_value=DIRECTION):
            with self.assertRaises(StopAfterManifest):
                p._write_manifest(self.folder,Docket('abcdefghijk','Fixture',145,'2026-10-16','unknown'),case,{},
                                  {'case_key':self.item['case_key'],'longform':{},'short':{}},source=self.source,offset=0)
        return json.loads((self.folder/'manifest.json').read_text(encoding='utf-8'))
    def plan(self,context):
        answer=default(planner.PLAN_SCHEMA)
        answer.update({'edit':{'a':0,'b':145,'why':'Complete story'},'cold_open':{'a':20,'b':24,'why':'Declared preview'},
                       'opening':{'mode':'dialogue','reason':'The source exchange supplies context'},'defendant_leaves':-1})
        answer.pop('intro',None)
        prep={'case':context['case_key'],'source':str(context['source']),'offset':context['offset'],
              'speakers_words':str(context['speakers_words']),'tiles':{},'source_tiles':{'defendant':[6,186,628,348]},'span':[0,145],
              'source_selection':context['source_selection'],'source_selection_artifact':context['source_selection_artifact']}
        words=self.root/'words_large.json'
        words.write_text(json.dumps([{'t':w['t'],'e':w['t']+.4,'w':w['w']} for w in self.item['words']]),encoding='utf-8')
        prep.update(ss.bind_house_inputs(context['manifest_path'],context['source'],context['offset'],
            context['speakers_words'],words,self.root/'HOUSE_SOURCE_CONTRACT.json',DIRECTION))
        with patch('boydclips.creative_direction.current',return_value=DIRECTION):
            return planner.assemble(prep,answer,'2026-10-16')
    def test_actual_full_pair_manifest_is_consumable_by_prep_and_planner(self):
        man=self.manifest()
        self.assertEqual(man['source']['file_path'],str(self.source.resolve()))
        self.assertEqual(man['source']['offset_s'],0)
        self.assertEqual(man['case']['case_key'],self.item['case_key'])
        with patch('boydclips.creative_direction.current',return_value=DIRECTION):ctx=prep_tool.resolve_case(str(self.folder))
        plan=self.plan(ctx)
        self.assertEqual(plan['source_selection'],self.receipt)
        self.assertEqual(plan['source_tiles']['defendant'],[6,186,628,348])
        self.assertEqual(plan['intro']['scenes'],[]);self.assertEqual(plan['intro']['vo_script'],'')
        self.assertEqual(ss.require_house_plan(plan,DIRECTION)['status'],'source_story_preserved')
        self.assertEqual(plan['cold_open_rule'],'declared_longform_preview_preserve_chronology')
        self.assertFalse(plan['source_selection']['publishing_permission'])
    def test_house_cut_or_final_timeline_cannot_drop_actual_ruling(self):
        self.manifest()
        with patch('boydclips.creative_direction.current',return_value=DIRECTION):ctx=prep_tool.resolve_case(str(self.folder))
        plan=self.plan(ctx);plan['cuts']=[[125,140,'drop ruling']]
        with self.assertRaises(ss.SelectionHold):ss.require_house_plan(plan,DIRECTION)
        plan['cuts']=[]
        with self.assertRaises(ss.SelectionHold):ss.require_house_plan(plan,DIRECTION,[[0,125]])
        ss.require_house_plan(plan,DIRECTION,[[0,145]])
    def test_changed_media_or_selection_stops_actual_prep_before_media_work(self):
        self.manifest();self.source.write_bytes(b'changed source')
        with patch('boydclips.creative_direction.current',return_value=DIRECTION):
            with self.assertRaises(prep_tool.Refusal):prep_tool.resolve_case(str(self.folder))
        self.source.write_bytes(b'fixture identity bytes; never decoded')
        Path(self.artifact['path']).write_text('{}',encoding='utf-8')
        with patch('boydclips.creative_direction.current',return_value=DIRECTION):
            with self.assertRaises(prep_tool.Refusal):prep_tool.resolve_case(str(self.folder))
    def test_new_lf_preview_does_not_delete_its_chronological_exchange(self):
        plan={'cold_open_rule':'declared_longform_preview_preserve_chronology','cold_open':[20,24],
              'edit':[0,145],'cuts':[]}
        notes=planner.Notes();planner.cut_cold_open_from_body(plan,[],notes);planner.check_cold_open_replay(plan,notes)
        self.assertEqual(plan['cuts'],[]);self.assertEqual(notes.blockers,[])

if __name__=='__main__':unittest.main()
