import copy
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts'))
from audit_curriculum import audit
from build_content import make_pack
from check_honorific_bridge import IDS, check_sources, check_prior_changes, source_review, handoff_data
from check_description_bridge import check_prior_changes as check_description_history
from check_n2_time import check_prior_changes as check_time_history


class HonorificBridgeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pack = make_pack()
        cls.readings = {r['id']: r for r in cls.pack['readings']}

    def test_relationship_evidence_separates_actors_beneficiaries_and_listeners_without_new_cards(self):
        proof = check_sources()
        self.assertTrue(proof['registered'])
        self.assertEqual((proof['readings'], proof['practiceReadings'], proof['assessments'],
                          proof['questions'], proof['grammarWitnesses'], proof['relationshipChecks']), (3, 2, 1, 9, 39, 9))
        self.assertEqual((proof['newRoots'], proof['newGrammarCards'], proof['oldSourcesChecked']), (0, 0, 116))
        self.assertEqual((proof['annotatedOccurrences'], proof['unknownOccurrences'],
                          proof['oldHeldoutReadingsChecked'], proof['oldHeldoutLeaks']), (390, 0, 78, 0))
        self.assertTrue(proof['acrossBlockBoundaries'])
        self.assertEqual(proof['independentLanguageReviews'], 0)
        self.assertFalse(proof['nativeIOSCompiled'])
        self.assertTrue({'gn401', 'gn402', 'gn404', 'gn493'} <= set(self.readings['rnbh002']['grammarIDs']))
        self.assertTrue({'g015', 'gn477', 'gn478', 'gn493'} <= set(self.readings['rnbh003']['grammarIDs']))
        for rid in IDS:
            self.assertTrue(all(v['itemID'] and not v.get('properName') for v in self.readings[rid]['vocabulary']))

    def test_reconstruction_rejects_old_edits_new_answers_and_swapped_honorific_or_person_bindings(self):
        self.assertTrue(check_prior_changes(self.pack)['allOldCollectionsPreserved'])
        for field in ['oldTranslation', 'newAnswer', 'receiverAsGiver', 'directionAsPerson']:
            changed = copy.deepcopy(self.pack)
            if field == 'oldTranslation':
                changed['sentences'][0]['translation'] = 'Unreviewed historical edit'
            elif field == 'newAnswer':
                q = next(r for r in changed['readings'] if r['id'] == 'rnbh003')['questions'][1]
                q['answerIndex'] = (q['answerIndex'] + 1) % len(q['choices'])
            elif field == 'receiverAsGiver':
                sentence = next(s for s in changed['sentences'] if s['id'] == 'rnbh001sf')
                next(s for s in sentence['segments'] if s['itemID'] == 'v0119')['itemID'] = 'v0117'
            else:
                sentence = next(s for s in changed['sentences'] if s['id'] == 'rnbh002sc')
                next(s for s in sentence['segments'] if s['itemID'] == 'vn5710')['itemID'] = 'vn3x003'
            with self.subTest(field=field), self.assertRaises(AssertionError):
                check_prior_changes(changed)

    def test_earlier_proofs_must_validate_the_live_honorific_successor(self):
        self.assertTrue(check_description_history(self.pack)['subsequentHonorificBridgeVerified'])
        self.assertTrue(check_time_history(self.pack)['subsequentDescriptionBridgeVerified'])
        changed = copy.deepcopy(self.pack)
        next(s for s in changed['sentences'] if s['id'] == 'rnbh003se')['translation'] = 'A hidden successor edit'
        for check in [check_description_history, check_time_history]:
            with self.subTest(check=check.__module__), self.assertRaises(AssertionError):
                check(changed)

    def test_assessment_is_unexposed_and_only_the_honorific_bridge_advances(self):
        self.assertEqual([self.readings[i]['purpose'] for i in IDS], ['practice', 'practice', 'assessment'])
        heldout = set(self.readings['rnbh003']['sentenceIDs'])
        self.assertTrue(all(not heldout.intersection(i.get('exampleSentenceIDs', [])) for i in self.pack['items']))
        self.assertTrue(all(e['sentenceID'] not in heldout for e in self.pack['exercises']))
        self.assertTrue(all(l.get('readingID') not in IDS and not heldout.intersection(l['sentenceIDs'])
                            for l in self.pack['lessons']))
        syllabus = json.loads(handoff_data('content/syllabus.json'))
        reference = json.loads((ROOT / 'content/reference/openjlpt-grammar.json').read_text())
        actual = audit(source_review()[0], syllabus, reference)
        n2 = actual['stages'][-1]
        self.assertEqual(n2['required'], dict(words=2500, knowledgePoints=140, readings=140, lessons=100, assessments=28))
        self.assertEqual(n2['actual'], dict(words=561, knowledgePoints=72, readings=65, lessons=170, assessments=15))
        self.assertEqual((n2['grammarPatterns']['covered'], n2['grammarPatterns']['required']), (66, 123))
        self.assertEqual([(b['actual'], b['required']) for b in actual['readingBridges']], [(3, 3)] * 4 + [(0, 3)] * 2)
        self.assertFalse(actual['complete'])
        self.assertFalse(actual['errors'])
