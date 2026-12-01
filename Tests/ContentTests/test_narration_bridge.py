import copy
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts'))
from audit_curriculum import audit
from build_content import make_pack
from check_narration_bridge import IDS, check_sources, check_prior_changes, source_review, handoff_data
from check_n2_possibility import check_prior_changes as check_possibility_history


class NarrationBridgeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pack = make_pack()
        cls.readings = {r['id']: r for r in cls.pack['readings']}

    def test_reviewed_frames_and_proper_names_do_not_invent_word_or_grammar_cards(self):
        proof = check_sources()
        self.assertTrue(proof['registered'])
        self.assertEqual((proof['readings'], proof['practiceReadings'], proof['assessments'],
                          proof['questions'], proof['grammarWitnesses']), (3, 2, 1, 9, 20))
        self.assertEqual((proof['newRoots'], proof['newGrammarCards'], proof['oldSourcesChecked']), (0, 0, 109))
        self.assertEqual((proof['annotatedOccurrences'], proof['unknownNameOccurrences'], proof['oldHeldoutLeaks']), (440, 4, 0))
        self.assertEqual(proof['independentLanguageReviews'], 0)
        self.assertFalse(proof['nativeIOSCompiled'])
        self.assertTrue({'gn402', 'gn403'} <= set(self.readings['rnbn002']['grammarIDs']))
        names = [v for v in self.readings['rnbn003']['vocabulary'] if v['itemID'] is None]
        self.assertEqual(sorted(v['text'] for v in names), ['直樹', '直樹', '葵', '葵'])
        self.assertTrue(all(v['properName'] for v in names))
        self.assertFalse(any(i['text'] in {'直樹', '葵'} for i in self.pack['items']))

    def test_reconstruction_rejects_old_edits_new_answers_and_fabricated_name_bindings(self):
        self.assertTrue(check_prior_changes(self.pack)['allOldCollectionsPreserved'])
        for field in ['oldTranslation', 'newAnswer', 'nameBinding']:
            changed = copy.deepcopy(self.pack)
            if field == 'oldTranslation':
                changed['sentences'][0]['translation'] = 'An unreviewed historical alteration'
            elif field == 'newAnswer':
                q = next(r for r in changed['readings'] if r['id'] == 'rnbn001')['questions'][0]
                q['answerIndex'] = (q['answerIndex'] + 1) % len(q['choices'])
            else:
                reading = next(r for r in changed['readings'] if r['id'] == 'rnbn003')
                next(v for v in reading['vocabulary'] if v['itemID'] is None)['itemID'] = 'v0021'
            with self.subTest(field=field), self.assertRaises(AssertionError):
                check_prior_changes(changed)

    def test_earlier_possibility_proof_cannot_freeze_away_the_newest_reading(self):
        self.assertTrue(check_possibility_history(self.pack)['subsequentNarrationVerified'])
        changed = copy.deepcopy(self.pack)
        next(s for s in changed['sentences'] if s['id'] == 'rnbn003sf')['translation'] = 'A hidden successor edit'
        with self.assertRaises(AssertionError):
            check_possibility_history(changed)

    def test_assessment_is_unexposed_and_other_completion_targets_are_unchanged(self):
        self.assertEqual([self.readings[i]['purpose'] for i in IDS], ['practice', 'practice', 'assessment'])
        heldout = set(self.readings['rnbn003']['sentenceIDs'])
        self.assertTrue(all(not heldout.intersection(i.get('exampleSentenceIDs', [])) for i in self.pack['items']))
        self.assertTrue(all(e['sentenceID'] not in heldout for e in self.pack['exercises']))
        self.assertTrue(all(l.get('readingID') not in IDS and not heldout.intersection(l['sentenceIDs'])
                            for l in self.pack['lessons']))
        # Keep this chapter's historical counts exact as later chapters grow.
        historical = source_review()[0]
        syllabus = json.loads(handoff_data('content/syllabus.json'))
        reference = json.loads((ROOT / 'content/reference/openjlpt-grammar.json').read_text())
        actual = audit(historical, syllabus, reference)
        n2 = actual['stages'][-1]
        self.assertEqual(n2['required'], dict(words=2500, knowledgePoints=140, readings=140, lessons=100, assessments=28))
        self.assertEqual(n2['actual']['words'], 547)
        self.assertEqual((n2['actual']['readings'], n2['actual']['assessments']), (49, 11))
        self.assertEqual(n2['grammarPatterns']['required'], 123)
        self.assertEqual([(b['actual'], b['required']) for b in actual['readingBridges']], [(3, 3)] * 2 + [(0, 3)] * 4)
        self.assertEqual(self.pack['version'], '0.22.0')
        self.assertFalse(actual['complete'])
        self.assertFalse(actual['errors'])
