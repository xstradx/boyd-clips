import importlib.util
import ast
from pathlib import Path
import unittest
import numpy as np
from boydclips.render import strip_caption_artifact
from boydclips import longform,house
from boydclips import hearing_asr,captions

ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('isolated_clean_cut',ROOT/'tools/clean_cut.py')
clean=importlib.util.module_from_spec(spec);spec.loader.exec_module(clean)

class RenderRegressions(unittest.TestCase):
    def test_uncertainty_survives_but_non_speech_cues_do_not(self):
        self.assertEqual(strip_caption_artifact('[unclear]'),'[unclear]')
        self.assertEqual(strip_caption_artifact('[inaudible]'),'[inaudible]')
        self.assertEqual(strip_caption_artifact('[clears throat]'),'')
        self.assertIn('physical altercation',strip_caption_artifact('[unclear] physical altercation'))
    def test_full_court_tile_retains_both_edges_without_stretching(self):
        source=np.zeros((600,1280,3),np.uint8)
        # Edge markers stand for the two principal faces that the old center crop lost.
        source[190:230,8:48]=(0,0,255);source[190:230,590:630]=(0,255,0)
        result=clean.contain_panel(source,[6,186,628,348],952,714)
        self.assertGreater(int((result[:,:,2]>200).sum()),1500)
        self.assertGreater(int((result[:,:,1]>200).sum()),1500)
        scale=min(952/628,714/348)
        self.assertEqual(round(628*scale),952);self.assertEqual(round(348*scale),528)
        self.assertTrue(np.all(result[:90]==clean.BG))
    def test_court_push_cannot_remove_edge_participants(self):
        source=np.zeros((600,1280,3),np.uint8);source[190:230,590:630]=(0,255,0)
        lay={'court_tile':[6,186,628,348],'court_crop':[140,186,464,348],
             'boyd_crop':[810,186,464,348],'boyd_side':'right'}
        normal=clean.compose(source,lay);zoomed=clean.compose(source,lay,{'court':.1})
        self.assertTrue(np.array_equal(normal[:,:952],zoomed[:,:952]))
        self.assertGreater(int((normal[:,:952,1]>200).sum()),1500)
    def test_actual_house_compose_uses_shared_full_camera_fallback(self):
        from PIL import Image,ImageDraw
        from boydclips.source_frame import fit_available_tile
        tree=ast.parse((ROOT/'tools/house_longform.py').read_text(encoding='utf-8'))
        functions=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in ('available_camera','compose')]
        source=np.zeros((720,1280,3),np.uint8);source[190:230,8:48]=(255,0,0);source[190:230,590:630]=(0,255,0)
        calls=[]
        def tile(frame,who,*args):
            calls.append(who)
            if who=='defendant':raise AssertionError('tight defendant tile must not run')
            return Image.new('RGBA',(1920,1080),(50,50,50,255))
        scope={'np':np,'Image':Image,'ImageDraw':ImageDraw,'fit_available_tile':fit_available_tile,
               'in_fullcam':lambda n:False,'layout':lambda *a:[('defendant',0,960,0,1),('boyd',960,1920,0,1)],
               'PLAN':{'source_tiles':{'defendant':[6,186,628,348]}},'tile':tile,'SRC_T':[100.],
               'W':1920,'H':1080,'GROUND':(21,24,29),'XS':[960]}
        exec(compile(ast.Module(body=functions,type_ignores=[]),'house_compose_actual','exec'),scope)
        final=np.asarray(scope['compose'](Image.fromarray(source),None,0))
        self.assertGreater(int((final[:,:950,0]>200).sum()),1500)
        self.assertGreater(int((final[:,:950,1]>200).sum()),1500)
        self.assertEqual(calls,['boyd'])
    def test_complete_short_hearing_has_no_eight_minute_floor(self):
        self.assertEqual(longform.SPEC_MIN_S,0)
        self.assertIsNone(house.length_note(456))
    def test_caption_probability_and_inference_are_not_lost_or_claimed_verified(self):
        words=hearing_asr.to_awords([{'t':1,'e':1.2,'w':'Maybe','p':.42}])
        self.assertEqual(words[0].probability,.42)
        result=captions.normalize_stream([{'i':5,'t':1,'e':1.2,'w':'Maybe','speaker':'other','probability':.42,
            'source_proof':{'audio_listened':False}}, {'i':6,'t':1.22,'e':1.4,'w':'so','speaker':'unknown'}])
        self.assertEqual(result[0]['probability'],.42)
        self.assertEqual(result[0]['source_proof'],{'audio_listened':False})
        self.assertEqual(result[1]['speaker_original'],'unknown')
        self.assertEqual(result[1]['speaker_status'],'inferred_context')
        merged=captions.normalize_stream([{'i':1,'t':1,'e':1.1,'w':'y','speaker':'other','probability':.95},
                                         {'i':2,'t':1.1,'e':1.2,'w':"'all",'speaker':'other','probability':.1}])
        self.assertEqual(merged[0]['src'],[1,2]);self.assertEqual(merged[0]['probability'],.1)
        self.assertEqual(len(merged[0]['source_word_provenance']),2)

if __name__=='__main__':unittest.main()
