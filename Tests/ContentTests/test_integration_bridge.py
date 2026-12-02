import copy
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts'))
from audit_curriculum import audit
from build_content import make_pack
from check_integration_bridge import IDS, REVIEW, check_sources, check_prior_changes, source_review, handoff_data
from check_argument_bridge import check_prior_changes as check_argument
from check_honorific_bridge import check_prior_changes as check_honorific


class IntegrationBridgeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pack = make_pack()
        cls.readings = {r['id']: r for r in cls.pack['readings']}

    def test_each_question_has_evidence_from_multiple_distinct_documents_without_new_cards(self):
        proof = check_sources()
        self.assertTrue(proof['registered'])
        self.assertEqual((proof['readings'], proof['documents'], proof['questions'],
                          proof['crossDocumentQuestions'], proof['grammarWitnesses']), (3, 9, 9, 9, 21))
        self.assertEqual((proof['newRoots'], proof['newGrammarCards'], proof['oldSourcesChecked']), (0, 0, 119))
        self.assertEqual((proof['annotatedOccurrences'], proof['unknownOccurrences']), (496, 0))
        review = json.loads((ROOT / REVIEW).read_text())
        for rid in IDS:
            passage = self.readings[rid]
            docs = review['documents'][rid]
            self.assertEqual([d['sentenceIDs'] for d in docs], [p['sentenceIDs'] for p in passage['paragraphs']])
            self.assertEqual(len(docs), 3)
            for question in passage['questions']:
                self.assertGreaterEqual(len(review['questionEvidence'][question['id']]['requiredDocumentIDs']), 2)
        self.assertEqual(proof['independentLanguageReviews'], 0)
        self.assertFalse(proof['nativeIOSCompiled'])

    def test_reconstruction_rejects_changed_history_answers_person_and_height_bindings(self):
        self.assertTrue(check_prior_changes(self.pack)['allOldCollectionsPreserved'])
        for mode in ['oldTranslation', 'newAnswer', 'directionInsteadOfParticipant', 'degreeInsteadOfTreeHeight']:
            changed = copy.deepcopy(self.pack)
            if mode == 'oldTranslation':
                changed['sentences'][0]['translation'] = 'Unreviewed old edit'
            elif mode == 'newAnswer':
                q = next(r for r in changed['readings'] if r['id'] == 'rnbi003')['questions'][1]
                q['answerIndex'] = (q['answerIndex'] + 1) % 3
            else:
                sid, correct, wrong = ('rnbi001sa', 'vn5710', 'vn3x003') if mode == 'directionInsteadOfParticipant' else ('rnbi003sb', 'v0041', 'vn4s006')
                sentence = next(s for s in changed['sentences'] if s['id'] == sid)
                next(s for s in sentence['segments'] if s['itemID'] == correct)['itemID'] = wrong
            with self.subTest(mode=mode), self.assertRaises(AssertionError):
                check_prior_changes(changed)

    def test_earlier_entrypoints_verify_live_integration_before_checking_history(self):
        self.assertTrue(check_argument(self.pack)['subsequentIntegrationBridgeVerified'])
        changed = copy.deepcopy(self.pack)
        next(s for s in changed['sentences'] if s['id'] == 'rnbi002sd')['translation'] = 'Hidden observer-role drift'
        for check in [check_argument, check_honorific]:
            with self.subTest(check=check.__module__), self.assertRaises(AssertionError):
                check(changed)

    def test_all_bridges_can_be_filled_while_the_full_n2_course_is_still_incomplete(self):
        proof = check_sources()
        self.assertEqual((proof['oldHeldoutReadingsChecked'], proof['oldHeldoutLeaks'], proof['fragmentCharacters']), (80, 0, 20))
        self.assertTrue(proof['acrossBlockBoundaries'])
        self.assertEqual([self.readings[r]['purpose'] for r in IDS], ['practice', 'practice', 'assessment'])
        heldout = set(self.readings['rnbi003']['sentenceIDs'])
        self.assertTrue(all(not heldout.intersection(i.get('exampleSentenceIDs', [])) for i in self.pack['items']))
        self.assertTrue(all(e['sentenceID'] not in heldout for e in self.pack['exercises']))
        self.assertTrue(all(l.get('readingID') not in IDS and not heldout.intersection(l['sentenceIDs']) for l in self.pack['lessons']))
        actual = audit(source_review()[0], json.loads(handoff_data('content/syllabus.json')),
                       json.loads((ROOT / 'content/reference/openjlpt-grammar.json').read_text()))
        n2 = actual['stages'][-1]
        self.assertEqual(n2['required'], dict(words=2500, knowledgePoints=140, readings=140, lessons=100, assessments=28))
        self.assertEqual(n2['actual'], dict(words=608, knowledgePoints=72, readings=71, lessons=176, assessments=17))
        self.assertEqual((n2['grammarPatterns']['covered'], n2['grammarPatterns']['required']), (66, 123))
        self.assertEqual([(b['actual'], b['required']) for b in actual['readingBridges']], [(3, 3)] * 6)
        self.assertFalse(actual['complete'])
        self.assertFalse(actual['errors'])
