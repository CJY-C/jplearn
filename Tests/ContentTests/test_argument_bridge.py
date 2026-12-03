import copy
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts'))
from audit_curriculum import audit
from build_content import make_pack
from check_argument_bridge import IDS, WORD_REVIEW, SNAPSHOT, check_sources, check_prior_changes, source_review, handoff_data
from check_honorific_bridge import check_prior_changes as check_honorific
from check_description_bridge import check_prior_changes as check_description
from word_links import lexical_words
from compile_course import vocabulary_snapshots


class ArgumentBridgeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pack = make_pack()
        cls.items = {i['id']: i for i in cls.pack['items']}
        cls.readings = {r['id']: r for r in cls.pack['readings']}

    def test_new_roots_have_two_contexts_and_selected_modern_readings_without_alias_credit(self):
        proof = check_sources()
        self.assertTrue(proof['registered'])
        self.assertEqual((proof['newRoots'], proof['newWordContexts'], proof['lessons'], proof['newGrammarCards']), (47, 94, 6, 0))
        review = json.loads((ROOT / WORD_REVIEW).read_text())
        self.assertEqual(len(lexical_words([self.items[f['itemID']] for f in review['wordEntries']])), 47)
        self.assertEqual(review['dictionary']['distributionDate'], '2026-11-16')
        self.assertTrue(all(f['existingRootIDs'] == [] for f in review['wordEntries']))
        self.assertEqual(self.items['vn2l026']['readingCue'], '语法中与复数相对的单数')
        self.assertEqual(self.items['vn2l027']['readingCue'], '数学中的小数，如0.5')
        for wid in ['vn2l001', 'vn2l002', 'vn2l017', 'vn2l022']:
            self.assertFalse(self.items[wid].get('acceptedReadings'))
        exercises = {e['targetID']: e for e in self.pack['exercises']}
        self.assertTrue(any('固体' in c for c in exercises['vn2l038']['choices']))
        self.assertTrue(any('节奏' in c for c in exercises['vn2l021']['choices']))
        self.assertTrue(any('节奏' in c for c in exercises['vn2l023']['choices']))
        self.assertEqual(proof['independentLanguageReviews'], 0)
        self.assertFalse(proof['nativeIOSCompiled'])
        manifest = json.loads(handoff_data('content/manuscripts.json'))
        self.assertEqual(manifest['vocabularySnapshots'][-1], SNAPSHOT)
        declared = {r['source']: {line.split('\t')[1]
                    for line in (ROOT / 'content/authoring' / r['source']).read_text().splitlines()
                    if line.startswith('W\t')} for r in manifest['entries']}
        all_declared = set().union(*declared.values())
        static = {i['id'] for i in source_review()[0]['items'] if i['kind'] == 'word'} - all_declared
        contexts = vocabulary_snapshots(manifest['entries'], manifest, static, declared)
        new_ids = {f['itemID'] for f in review['wordEntries']}
        self.assertFalse(new_ids & contexts['n3-condition-prerequisites.tsv'])
        self.assertFalse(new_ids & contexts['n2-honorific-relations-readings.tsv'])
        self.assertIn('vn2k001', contexts['n2-honorific-relations-readings.tsv'])
        self.assertNotIn('n2-argument-foundation-words.tsv', contexts)

    def test_quoted_voices_positive_positions_and_concessions_have_separate_text_evidence(self):
        proof = check_sources()
        self.assertEqual((proof['readings'], proof['assessments'], proof['questions'], proof['grammarWitnesses']), (3, 1, 9, 25))
        self.assertEqual((proof['annotatedOccurrences'], proof['unknownOccurrences']), (402, 0))
        for rid in IDS:
            questions = {q['ability']: q for q in self.readings[rid]['questions']}
            self.assertEqual(len(questions), 3)
            self.assertTrue({'gn430', 'gn310', 'gn2c012'} <= set(self.readings[rid]['grammarIDs']))
        q = next(q for q in self.readings['rnba003']['questions'] if q['ability'] == 'conditionedPositiveChoice')
        self.assertIn('选择小工具', q['choices'][q['answerIndex']])
        q = next(q for q in self.readings['rnba001']['questions'] if q['ability'] == 'concessionAndSufficiency')
        self.assertIn('承认', q['choices'][q['answerIndex']])

    def test_live_history_rejects_changed_answers_readings_meanings_and_semantic_bindings(self):
        self.assertTrue(check_prior_changes(self.pack)['allOldCollectionsPreserved'])
        for mode in ['oldTranslation', 'newAnswer', 'archaicReading', 'wrongPerformanceSense', 'wrongSingularMeaning']:
            changed = copy.deepcopy(self.pack)
            if mode == 'oldTranslation':
                changed['sentences'][0]['translation'] = 'Historical edit'
            elif mode == 'newAnswer':
                q = next(r for r in changed['readings'] if r['id'] == 'rnba003')['questions'][1]
                q['answerIndex'] = (q['answerIndex'] + 1) % 3
            elif mode == 'archaicReading':
                next(i for i in changed['items'] if i['id'] == 'vn2l017')['acceptedReadings'] = ['なことば']
            elif mode == 'wrongPerformanceSense':
                sentence = next(s for s in changed['sentences'] if s['id'] == 'rnba003sa')
                next(s for s in sentence['segments'] if s['itemID'] == 'vn4s006')['itemID'] = 'v0041'
            else:
                next(i for i in changed['items'] if i['id'] == 'vn2l026')['meaning'] = '奇数'
            with self.subTest(mode=mode), self.assertRaises(AssertionError):
                check_prior_changes(changed)

    def test_parent_entrypoints_cannot_freeze_away_a_corrupt_live_successor(self):
        self.assertTrue(check_honorific(self.pack)['subsequentArgumentBridgeVerified'])
        changed = copy.deepcopy(self.pack)
        next(s for s in changed['sentences'] if s['id'] == 'rnba003sd')['translation'] = 'Hidden successor edit'
        for check in [check_honorific, check_description]:
            with self.subTest(check=check.__module__), self.assertRaises(AssertionError):
                check(changed)

    def test_unseen_assessment_and_current_audit_preserve_the_full_unfinished_goal(self):
        proof = check_sources()
        self.assertEqual((proof['oldHeldoutReadingsChecked'], proof['oldHeldoutLeaks'], proof['fragmentCharacters']), (79, 0, 20))
        self.assertTrue(proof['acrossBlockBoundaries'])
        heldout = set(self.readings['rnba003']['sentenceIDs'])
        self.assertTrue(all(not heldout.intersection(i.get('exampleSentenceIDs', [])) for i in self.pack['items']))
        self.assertTrue(all(e['sentenceID'] not in heldout for e in self.pack['exercises']))
        syllabus = json.loads(handoff_data('content/syllabus.json'))
        reference = json.loads((ROOT / 'content/reference/openjlpt-grammar.json').read_text())
        actual = audit(source_review()[0], syllabus, reference)
        n2 = actual['stages'][-1]
        self.assertEqual(n2['required'], dict(words=2500, knowledgePoints=140, readings=140, lessons=100, assessments=28))
        self.assertEqual(n2['actual'], dict(words=608, knowledgePoints=72, readings=68, lessons=176, assessments=16))
        self.assertEqual((n2['grammarPatterns']['covered'], n2['grammarPatterns']['required']), (66, 123))
        self.assertEqual([(b['actual'], b['required']) for b in actual['readingBridges']], [(3, 3)] * 5 + [(0, 3)])
        self.assertFalse(actual['complete'])
        self.assertFalse(actual['errors'])
