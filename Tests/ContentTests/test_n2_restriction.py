import copy
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts'))
from audit_curriculum import audit
from build_content import make_pack
from check_n2_restriction import IDS, GIDS, REVIEW, WORD_REVIEW, REFERENCES, check_sources, check_prior_changes, source_review, handoff_data
from check_integration_bridge import check_prior_changes as check_integration
from check_argument_bridge import check_prior_changes as check_argument


class RestrictionChapterTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pack = make_pack()
        cls.items = {i['id']: i for i in cls.pack['items']}
        cls.readings = {r['id']: r for r in cls.pack['readings']}

    def test_polysemy_is_separate_while_productive_synonyms_share_the_same_function(self):
        proof = check_sources()
        self.assertEqual((proof['newRoots'], proof['newGrammarCards'], proof['grammarPatterns'], proof['grammarContexts']), (4, 12, 13, 72))
        self.assertEqual((proof['readings'], proof['practiceReadings'], proof['assessments'], proof['questions']), (10, 8, 2, 20))
        self.assertEqual((proof['oldSourcesChecked'], proof['grammarWitnesses']), (120, 53))
        syllabus = json.loads((ROOT / 'content/syllabus.json').read_text())['grammarCoverage']
        self.assertEqual(syllabus['N2:ni-kagitte']['itemIDs'], ['gn2g002', 'gn2g003'])
        self.assertNotEqual(self.items['gn2g002']['meaning'], self.items['gn2g003']['meaning'])
        self.assertEqual(syllabus['N2:ni-kakawarazu']['itemIDs'], syllabus['N2:o-towazu']['itemIDs'])
        self.assertEqual(syllabus['N2:wa-tomokaku']['itemIDs'], syllabus['N2:wa-sateoki']['itemIDs'])
        review = json.loads((ROOT / REVIEW).read_text())
        self.assertTrue(set(GIDS) <= {g for rid in IDS[:8] for g in review['grammarWitnesses'][rid]})
        self.assertEqual(len(review['questionEvidence']), 20)
        contrast = [f['grammarID'] for f in review['boundGrammarAnnotations']
                    if (f['targetID'], f['key']) == ('gn2g004', 'f')]
        self.assertEqual(contrast, ['gn2g004', 'gn2g001'])
        self.assertEqual(proof['independentLanguageReviews'], 0)
        self.assertFalse(proof['nativeIOSCompiled'])

    def test_selected_grade_sense_and_unlisted_day_night_reading_do_not_claim_official_levels(self):
        review = json.loads((ROOT / WORD_REVIEW).read_text())
        facts = {f['itemID']: f for f in review['wordEntries']}
        self.assertEqual(facts['vn2m003']['senseOrdinals'], [2])
        self.assertIn('grade in school', facts['vn2m003']['selectedSenseFacts'][0]['glosses'])
        self.assertNotIn('academic year', facts['vn2m003']['selectedSenseFacts'][0]['glosses'])
        self.assertEqual(facts['vn2m002']['primaryReading'], 'ちゅうや')
        self.assertEqual(facts['vn2m002']['referenceFacts'], [])
        self.assertIn('Unlisted', facts['vn2m002']['levelDecision'])
        refs = json.loads((ROOT / REFERENCES).read_text())
        self.assertEqual((refs['sourceScope'][-1]['providerLevel'], refs['sourceScope'][-1]['projectReferenceLevel']), ('N1', 'N2'))
        self.assertFalse(refs['copiedSourceExamples'])

    def test_reconstruction_rejects_historical_edits_new_answers_and_sense_reassignment(self):
        self.assertTrue(check_prior_changes(self.pack)['allOldCollectionsPreserved'])
        for mode in ['oldTranslation', 'newAnswer', 'exchangeSense', 'gradeSense']:
            changed = copy.deepcopy(self.pack)
            if mode == 'oldTranslation':
                changed['sentences'][0]['translation'] = 'Unreviewed historical edit'
            elif mode == 'newAnswer':
                q = next(r for r in changed['readings'] if r['id'] == 'rn2609')['questions'][0]
                q['answerIndex'] = (q['answerIndex'] + 1) % 3
            elif mode == 'exchangeSense':
                s = next(s for s in changed['sentences'] if s['id'] == 'rn2609sa')
                next(t for t in s['segments'] if t['text'] == '交換')['itemID'] = 'vn3p004'
            else:
                next(i for i in changed['items'] if i['id'] == 'vn2m003')['meaning'] = '学年度'
            with self.subTest(mode=mode), self.assertRaises(AssertionError):
                check_prior_changes(changed)

    def test_historical_entrypoints_verify_the_actual_latest_restriction_content(self):
        self.assertTrue(check_integration(self.pack)['subsequentRestrictionChapterVerified'])
        changed = copy.deepcopy(self.pack)
        next(s for s in changed['sentences'] if s['id'] == 'rn2610sc')['translation'] = 'Hidden new cause drift'
        for check in [check_integration, check_argument]:
            with self.subTest(check=check.__module__), self.assertRaises(AssertionError):
                check(changed)

    def test_heldout_isolation_and_original_full_course_requirements_remain_in_force(self):
        proof = check_sources()
        self.assertEqual((proof['oldHeldoutReadingsChecked'], proof['oldHeldoutLeaks'], proof['fragmentCharacters']), (81, 0, 20))
        self.assertTrue(proof['acrossBlockBoundaries'])
        heldout = {sid for rid in IDS[-2:] for sid in self.readings[rid]['sentenceIDs']}
        self.assertTrue(all(not heldout.intersection(i.get('exampleSentenceIDs', [])) for i in self.pack['items']))
        self.assertTrue(all(e['sentenceID'] not in heldout for e in self.pack['exercises']))
        self.assertTrue(all(l.get('readingID') not in IDS[-2:] and not heldout.intersection(l['sentenceIDs']) for l in self.pack['lessons']))
        actual = audit(source_review()[0], json.loads(handoff_data('content/syllabus.json')),
                       json.loads((ROOT / 'content/reference/openjlpt-grammar.json').read_text()))
        n2 = actual['stages'][-1]
        self.assertEqual(n2['required'], dict(words=2500, knowledgePoints=140, readings=140, lessons=100, assessments=28))
        self.assertEqual(n2['actual'], dict(words=612, knowledgePoints=84, readings=81, lessons=189, assessments=19))
        self.assertEqual((n2['grammarPatterns']['covered'], n2['grammarPatterns']['required']), (79, 123))
        self.assertEqual([(b['actual'], b['required']) for b in actual['readingBridges']], [(3, 3)] * 6)
        self.assertFalse(actual['complete'])
        self.assertFalse(actual['errors'])
