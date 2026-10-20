"""Actual handoff counterexamples; dummy local bytes, no decoding or services."""
import copy
import ast
import json
import unittest
from pathlib import Path
from unittest.mock import patch, Mock
from types import SimpleNamespace

from test_source_house_handoff import HouseHandoffTests, prep_tool, DIRECTION
from test_source_house_handoff import planner, default
from source_contract_fixture import historical_fixture
from boydclips import source_selection as ss
import house_trim


class SourceContractRegressions(HouseHandoffTests):
    def prepared(self):
        self.manifest()
        with patch('boydclips.creative_direction.current', return_value=DIRECTION):
            context = prep_tool.resolve_case(str(self.folder))
        return self.plan(context)

    def test_render_rejects_substituted_media_and_timebase_after_prep(self):
        plan = self.prepared()
        self.assertEqual(ss.require_house_plan(plan, DIRECTION)['status'], 'source_story_preserved')
        other = self.root / 'different-hearing.mp4'
        other.write_bytes(b'different media, deliberately never decoded')
        for field, value in [('source', str(other)), ('offset', 9999.0)]:
            changed = copy.deepcopy(plan)
            changed[field] = value
            with self.subTest(field=field), self.assertRaises(ss.SelectionHold):
                ss.require_house_plan(changed, DIRECTION, [[0, 145]])
        self.source.write_bytes(b'same path, replacement media')
        with self.assertRaises(ss.SelectionHold):
            ss.require_house_plan(plan, DIRECTION)

    def test_render_rejects_substituted_words_after_prep(self):
        plan = self.prepared()
        other = self.root / 'different-words.json'
        other.write_text('[]', encoding='utf-8')
        changed = copy.deepcopy(plan)
        changed['speakers_words'] = str(other)
        with self.assertRaises(ss.SelectionHold):
            ss.require_house_plan(changed, DIRECTION)
        for key in ('speakers_words', 'source_words'):
            path = Path(plan[key])
            original = path.read_bytes()
            path.write_text('[{"t":999,"e":1000,"w":"replacement"}]', encoding='utf-8')
            with self.subTest(changed_bytes=key), self.assertRaises(ss.SelectionHold):
                ss.require_house_plan(plan, DIRECTION)
            path.write_bytes(original)
        changed = copy.deepcopy(plan)
        changed['source_words'] = str(other)
        with self.assertRaises(ss.SelectionHold):
            ss.require_house_plan(changed, DIRECTION)

    def test_render_rejects_replaced_sidecar_and_contract_bytes(self):
        plan = self.prepared()
        for path in [Path(str(self.source) + '.section.json'), Path(plan['source_contract_artifact']['path'])]:
            original = path.read_bytes()
            path.write_text('{}', encoding='utf-8')
            with self.subTest(path=path.name), self.assertRaises(ss.SelectionHold):
                ss.require_house_plan(plan, DIRECTION)
            path.write_bytes(original)

    def test_fresh_held_short_inputs_bind_without_fabricating_manifest(self):
        man = self.manifest()
        path = self.folder / 'manifest.json'
        path.unlink()
        failed = self.folder / 'FAILED.json'
        failed.write_text(json.dumps({'case': man['case'], 'error': 'Short held; source remains usable'}), encoding='utf-8')
        package = {'case_key': self.item['case_key'], 'section': str(self.source), 'offset': 0.,
                   'source_sha256': man['source']['sha256']}
        for key in ('editorial_contract', 'source_selection', 'source_selection_artifact'):
            package[key] = man[key]
        (self.folder / 'package_input.json').write_text(json.dumps(package), encoding='utf-8')
        with patch('boydclips.creative_direction.current', return_value=DIRECTION):
            context = prep_tool.resolve_case(str(self.folder))
        plan = self.plan(context)
        self.assertFalse(path.exists())
        self.assertEqual(ss.require_house_plan(plan, DIRECTION)['status'], 'source_story_preserved')
        failed.write_text('{}', encoding='utf-8')
        with self.assertRaises(ss.SelectionHold):
            ss.require_house_plan(plan, DIRECTION)

    def test_preview_omit_cannot_delete_the_chronological_ruling(self):
        plan = self.prepared()
        plan['cold_open_omit'] = [129, 132]
        with self.assertRaisesRegex(ss.SelectionHold, 'disposition'):
            ss.require_house_plan(plan, DIRECTION)

    def test_actual_finish_rechecks_final_spans_before_copy_or_encoder(self):
        plan = self.prepared()
        tool = Path(__file__).resolve().parents[1] / 'tools' / 'house_longform.py'
        tree = ast.parse(tool.read_text(encoding='utf-8'))
        fn = next(node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == 'cut_omit_from_body')
        copied, encoded = Mock(), Mock()
        scope = {'PLAN': plan, 'creative_direction': lambda: DIRECTION, 'require_house_plan': ss.require_house_plan,
                 '_timeline': lambda cuts: ([], [[0., 125.]]), 'CUTS_ALL': [], 'SCR': self.root,
                 'shutil': SimpleNamespace(copy2=copied), 'subprocess': SimpleNamespace(run=encoded)}
        exec(compile(ast.Module(body=[fn], type_ignores=[]), str(tool), 'exec'), scope)
        with self.assertRaisesRegex(ss.SelectionHold, 'disposition'):
            scope['cut_omit_from_body']()
        copied.assert_not_called()
        encoded.assert_not_called()

    def test_fresh_receipt_loss_cannot_downgrade_to_legacy(self):
        plan = self.prepared()
        plan['edit'] = [0, 125]
        fields = ['source_selection', 'source_selection_artifact', 'source_contract',
                  'source_contract_artifact', 'source_contract_required']
        for removed in [fields[:1], fields[1:2], fields[:2], fields[2:3], fields[3:4], fields[4:],
                        fields, ['source_words']]:
            changed = copy.deepcopy(plan)
            for key in removed:
                changed.pop(key, None)
            with self.subTest(removed=removed), self.assertRaises(ss.SelectionHold):
                ss.require_house_plan(changed, DIRECTION)

    def test_prep_serialization_loss_is_rejected_by_actual_assembler(self):
        plan = self.prepared()
        prep = {key: plan[key] for key in ('case', 'source', 'offset', 'speakers_words', 'tiles', 'span',
            'source_selection', 'source_selection_artifact', 'source_contract_required',
            'source_contract', 'source_contract_artifact', 'source_words')}
        answer = default(planner.PLAN_SCHEMA)
        answer.update({'edit': {'a': 0, 'b': 125, 'why': 'Missing ruling'},
            'cold_open': {'a': 20, 'b': 24, 'why': 'Preview'},
            'opening': {'mode': 'dialogue', 'reason': 'Full source supplies clear context'}, 'defendant_leaves': -1})
        for removed in [('source_selection',), ('source_selection_artifact',),
                        ('source_selection', 'source_selection_artifact'), ('source_contract_required',),
                        ('source_selection', 'source_selection_artifact', 'source_contract_required',
                         'source_contract', 'source_contract_artifact')]:
            changed = copy.deepcopy(prep)
            for key in removed:
                changed.pop(key, None)
            with self.subTest(removed=removed), patch('boydclips.creative_direction.current', return_value=DIRECTION):
                with self.assertRaises(ss.SelectionHold):
                    planner.assemble(changed, answer, '2026-10-16')

    def test_legacy_requires_explicit_bound_dated_history(self):
        old = {'case': self.item['case_key'], 'source': str(self.source), 'offset': 0.,
               'speakers_words': str(self.folder / 'speakers_words.json'), 'edit': [0, 125]}
        plan = copy.deepcopy(old)
        with self.assertRaises(ss.SelectionHold):
            ss.require_house_plan(plan, DIRECTION)
        plan['legacy_source_evidence'] = historical_fixture(old, self.root / 'historical')
        result = ss.require_house_plan(plan, DIRECTION)
        self.assertEqual(result['status'], 'legacy_plan_with_historical_evidence')
        self.assertFalse(result['publishing_permission'])
        evidence_path = Path(plan['legacy_source_evidence']['path'])
        evidence = json.loads(evidence_path.read_text(encoding='utf-8'))
        evidence['recorded_at_utc'] = '2026-10-17T00:00:00Z'
        evidence_path.write_text(json.dumps(evidence), encoding='utf-8')
        plan['legacy_source_evidence'] = ss.file_record(evidence_path)
        with self.assertRaisesRegex(ss.SelectionHold, 'historical record'):
            ss.require_house_plan(plan, DIRECTION)

    def test_manifest_receipt_loss_fails_before_prep_work(self):
        self.manifest()
        p = self.folder / 'manifest.json'
        original = json.loads(p.read_text(encoding='utf-8'))
        for removed in [('source_selection',), ('source_selection_artifact',),
                        ('source_selection', 'source_selection_artifact'),
                        ('source_selection', 'source_selection_artifact', 'editorial_contract')]:
            changed = copy.deepcopy(original)
            for key in removed:
                changed.pop(key, None)
            p.write_text(json.dumps(changed), encoding='utf-8')
            with self.subTest(removed=removed), patch('boydclips.creative_direction.current', return_value=DIRECTION):
                with self.assertRaises(prep_tool.Refusal):
                    prep_tool.resolve_case(str(self.folder))

    def test_normal_silence_trim_protects_evidence_without_weakening_actual_cut_guard(self):
        receipt = copy.deepcopy(self.receipt)
        receipt['decision']['exchange'] = [{'a': 20., 'b': 24., 'quote': 'You missed reporting'}]
        words = [{'t': 10., 'e': 11., 'w': 'setup'}, {'t': 20., 'e': 20.4, 'w': 'You'},
                 {'t': 22.5, 'e': 22.9, 'w': 'missed'}, {'t': 23., 'e': 24., 'w': 'reporting'},
                 {'t': 130., 'e': 131., 'w': 'disposition'}]
        old = house_trim.segments(words, 0, 145)
        self.assertTrue(all(any(a <= w['t'] and w['e'] <= b for a, b in old) for w in words))
        with self.assertRaisesRegex(ss.SelectionHold, 'exchange'):
            ss.require_story_spans(receipt, old)
        kept = house_trim.segments(words, 0, 145, protected=ss.protected_story_spans(receipt))
        ss.require_story_spans(receipt, kept)
        for cut in [[22.4, 23.], [129., 132.]]:
            with self.subTest(cut=cut), self.assertRaises(ss.SelectionHold):
                ss.require_story_spans(receipt, house_trim.clip_cuts(kept, [cut]))

    def test_actual_renderer_timeline_protects_citations_and_checks_real_cuts(self):
        receipt = copy.deepcopy(self.receipt)
        receipt['decision']['exchange'] = [{'a': 20., 'b': 24., 'quote': 'You missed reporting'}]
        words = [{'t': 10., 'e': 11., 'w': 'setup'}, {'t': 20., 'e': 20.4, 'w': 'You'},
                 {'t': 22.5, 'e': 22.9, 'w': 'missed'}, {'t': 23., 'e': 24., 'w': 'reporting'},
                 {'t': 130., 'e': 131., 'w': 'disposition'}]
        tool = Path(__file__).resolve().parents[1] / 'tools' / 'house_longform.py'
        tree = ast.parse(tool.read_text(encoding='utf-8'))
        fn = next(node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == '_timeline')
        scope = {'house_trim': house_trim, 'TWORDS_ALL': words, 'E0': 0., 'E1': 145.,
                 'GAP': 1., 'KEEP': .3, 'PLAN': {'edit': [0, 145]},
                 'SOURCE_SELECTION_CHECK': {'protected_story_spans': ss.protected_story_spans(receipt)}}
        exec(compile(ast.Module(body=[fn], type_ignores=[]), str(tool), 'exec'), scope)
        _, kept = scope['_timeline']([])
        ss.require_story_spans(receipt, kept)
        for cut in [[22.4, 23.], [129., 132.]]:
            _, removed = scope['_timeline']([cut])
            with self.subTest(cut=cut), self.assertRaises(ss.SelectionHold):
                ss.require_story_spans(receipt, removed)


if __name__ == '__main__':
    unittest.main()
