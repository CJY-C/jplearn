import copy
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts'))
from audit_curriculum import audit
from build_content import make_pack
from check_n2_degree import check_sources, check_prior_changes
from check_n2_nature import check_prior_changes as check_nature
from check_n2_restriction import check_prior_changes as check_restriction


class DegreeEmotionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pack = make_pack()

    def test_original_functions_have_distinct_contexts_and_independent_assessments(self):
        proof = check_sources()
        self.assertTrue(proof['registered'])
        self.assertEqual((proof['newWordRoots'], proof['newGrammar'], proof['grammarContexts']), (0, 13, 78))
        self.assertEqual((proof['newReadings'], proof['practiceReadings'], proof['assessments'], proof['questions']), (10, 8, 2, 20))
        self.assertEqual((proof['annotatedOccurrences'], proof['unknownOccurrences']), (2143, 0))
        self.assertEqual((proof['oldSourcesChecked'], proof['oldHeldoutReadingsChecked']), (126, 83))
        self.assertEqual((proof['oldHeldoutLeaks'], proof['newAssessmentLeaks']), (0, 0))
        self.assertTrue(proof['acrossBlockBoundaries'])
        self.assertEqual(proof['independentLanguageReviews'], 0)
        self.assertFalse(proof['nativeIOSCompiled'])

    def test_existing_tentative_cause_and_viewpoint_are_reused_without_duplicate_functions(self):
        coverage = json.loads((ROOT / 'content/syllabus.json').read_text())['grammarCoverage']
        self.assertEqual(coverage['N2:sei-ka']['itemIDs'], ['gn373'])
        self.assertEqual(coverage['N2:kara-shite']['itemIDs'], ['gn2h011', 'gn2b004'])
        self.assertEqual(coverage['N2:dake-atte-dake-ni']['itemIDs'], ['gn2h008', 'gn2h009'])
        self.assertEqual(coverage['N2:ue-ni']['itemIDs'], coverage['N2:bakari-ka']['itemIDs'])
        self.assertEqual(coverage['N2:ue-ni']['itemIDs'], ['gn2h010'])
        self.assertEqual(check_sources()['reusedFunctions'], ['gn373', 'gn2b004'])

    def test_live_content_cannot_escape_earlier_checkpoints_by_changing_meanings_answers_or_purpose(self):
        self.assertTrue(check_prior_changes(self.pack)['allOldCollectionsPreserved'])
        for mode in ['historicalTranslation', 'assessmentAnswer', 'interpretationSense', 'assessmentPurpose']:
            changed = copy.deepcopy(self.pack)
            if mode == 'historicalTranslation':
                changed['sentences'][0]['translation'] = 'Unexpected historical edit'
            elif mode == 'assessmentAnswer':
                question = next(r for r in changed['readings'] if r['id'] == 'rn2710')['questions'][0]
                question['answerIndex'] = (question['answerIndex'] + 1) % 3
            elif mode == 'interpretationSense':
                sentence = next(s for s in changed['sentences'] if s['id'] == 'rn2708sa')
                token = next(t for t in sentence['segments'] if t['text'] == '受け取')
                token['itemID'] = 'vn6157'
            else:
                next(r for r in changed['readings'] if r['id'] == 'rn2709')['purpose'] = 'practice'
            for check in [check_prior_changes, check_nature, check_restriction]:
                with self.subTest(mode=mode, check=check.__module__), self.assertRaises(AssertionError):
                    check(changed)

    def test_current_audit_preserves_full_n2_requirements_and_reports_remaining_gaps(self):
        result = audit(self.pack, json.loads((ROOT / 'content/syllabus.json').read_text()),
                       json.loads((ROOT / 'content/reference/openjlpt-grammar.json').read_text()))
        n2 = result['stages'][-1]
        self.assertEqual(n2['required'], dict(words=2500, knowledgePoints=140, readings=140, lessons=100, assessments=28))
        self.assertEqual(n2['actual'], dict(words=740, knowledgePoints=97, readings=91, lessons=229, assessments=21))
        self.assertEqual((n2['grammarPatterns']['covered'], n2['grammarPatterns']['required']), (94, 123))
        self.assertEqual(result['stages'][2]['actual']['words'], 1706)
        self.assertFalse(result['complete'])
        self.assertFalse(result['errors'])
