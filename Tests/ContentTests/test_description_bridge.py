import copy
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts'))
from audit_curriculum import audit
from build_content import make_pack
from check_description_bridge import IDS, check_sources, check_prior_changes, source_review, handoff_data
from check_n2_time import check_prior_changes as check_time_history
from check_n2_possibility import check_prior_changes as check_possibility_history


class DescriptionBridgeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pack = make_pack()
        cls.readings = {r['id']: r for r in cls.pack['readings']}

    def test_scope_evidence_covers_heads_actors_and_reported_judgment_without_new_cards(self):
        proof = check_sources()
        self.assertTrue(proof['registered'])
        self.assertEqual((proof['readings'], proof['practiceReadings'], proof['assessments'],
                          proof['questions'], proof['grammarWitnesses']), (3, 2, 1, 9, 32))
        self.assertEqual((proof['newRoots'], proof['newGrammarCards'], proof['oldSourcesChecked']), (0, 0, 115))
        self.assertEqual((proof['annotatedOccurrences'], proof['unknownOccurrences'],
                          proof['oldHeldoutReadingsChecked'], proof['oldHeldoutLeaks']), (445, 0, 77, 0))
        self.assertEqual(proof['independentLanguageReviews'], 0)
        self.assertFalse(proof['nativeIOSCompiled'])
        for rid in IDS:
            passage = self.readings[rid]
            self.assertTrue({'g008', 'g019', 'gn426', 'gn431'} <= set(passage['grammarIDs']))
            self.assertTrue(all(v['itemID'] and not v.get('properName') for v in passage['vocabulary']))
        self.assertIn('gn310', self.readings['rnbx001']['grammarIDs'])
        self.assertIn('gn336', self.readings['rnbx003']['grammarIDs'])

    def test_reconstruction_rejects_old_edits_new_answers_and_homophonous_wrong_meanings(self):
        self.assertTrue(check_prior_changes(self.pack)['allOldCollectionsPreserved'])
        for field in ['oldTranslation', 'newAnswer', 'phoneMeaning', 'variantKnown']:
            changed = copy.deepcopy(self.pack)
            if field == 'oldTranslation':
                changed['sentences'][0]['translation'] = 'Unreviewed historical change'
            elif field == 'newAnswer':
                q = next(r for r in changed['readings'] if r['id'] == 'rnbx003')['questions'][1]
                q['answerIndex'] = (q['answerIndex'] + 1) % len(q['choices'])
            elif field == 'phoneMeaning':
                sentence = next(s for s in changed['sentences'] if s['id'] == 'rnbx003se')
                next(s for s in sentence['segments'] if s['itemID'] == 'vn4q002')['itemID'] = 'vn5422'
            else:
                passage = next(r for r in changed['readings'] if r['id'] == 'rnbx002')
                passage['vocabulary'].append(dict(text='脚', itemID='vn5101'))
            with self.subTest(field=field), self.assertRaises(AssertionError):
                check_prior_changes(changed)

    def test_earlier_proofs_cannot_freeze_away_the_latest_description(self):
        self.assertTrue(check_time_history(self.pack)['subsequentDescriptionBridgeVerified'])
        self.assertTrue(check_possibility_history(self.pack)['subsequentNarrationVerified'])
        changed = copy.deepcopy(self.pack)
        next(s for s in changed['sentences'] if s['id'] == 'rnbx003sf')['translation'] = 'A hidden successor edit'
        for check in [check_time_history, check_possibility_history]:
            with self.subTest(check=check.__module__), self.assertRaises(AssertionError):
                check(changed)

    def test_assessment_is_unexposed_and_registration_only_advances_the_description_bridge(self):
        self.assertEqual([self.readings[i]['purpose'] for i in IDS], ['practice', 'practice', 'assessment'])
        heldout = set(self.readings['rnbx003']['sentenceIDs'])
        self.assertTrue(all(not heldout.intersection(i.get('exampleSentenceIDs', [])) for i in self.pack['items']))
        self.assertTrue(all(e['sentenceID'] not in heldout for e in self.pack['exercises']))
        self.assertTrue(all(l.get('readingID') not in IDS and not heldout.intersection(l['sentenceIDs'])
                            for l in self.pack['lessons']))
        syllabus = json.loads(handoff_data('content/syllabus.json'))
        reference = json.loads((ROOT / 'content/reference/openjlpt-grammar.json').read_text())
        # Use this bridge's reconstructed stage so a later chapter cannot erase its evidence.
        actual = audit(source_review()[0], syllabus, reference)
        n2 = actual['stages'][-1]
        self.assertEqual(n2['required'], dict(words=2500, knowledgePoints=140, readings=140, lessons=100, assessments=28))
        self.assertEqual(n2['actual'], dict(words=561, knowledgePoints=72, readings=62, lessons=170, assessments=14))
        self.assertEqual((n2['grammarPatterns']['covered'], n2['grammarPatterns']['required']), (66, 123))
        self.assertEqual([(b['actual'], b['required']) for b in actual['readingBridges']], [(3, 3)] * 3 + [(0, 3)] * 3)
        self.assertFalse(actual['complete'])
        self.assertFalse(actual['errors'])
