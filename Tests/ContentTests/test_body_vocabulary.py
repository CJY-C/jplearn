import copy
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts'))
from check_n2_body import check_prior_changes, check_sources, expected_workflow
from check_n2_degree import check_prior_changes as check_degree
from check_runtime_integration import check_prior_changes as check_runtime


class BodyVocabularyTests(unittest.TestCase):
    def test_body_targets_have_real_contexts_and_do_not_credit_old_spellings_or_shared_readings_as_new_roots(self):
        summary = check_sources()
        self.assertTrue(summary['registered'])
        self.assertEqual((summary['newN2Roots'], summary['newN3Roots'], summary['additionalSenses']), (23, 5, 2))
        self.assertEqual((summary['newMeaningTargets'], summary['contexts'], summary['lessons']), (30, 60, 8))
        self.assertEqual(summary['oldHeldoutReadingsProtected'], 85)
        self.assertEqual(summary['oldHeldoutLeaks'], 0)
        self.assertEqual(summary['unknownOccurrences'], 0)
        self.assertTrue(summary['acrossBlockBoundaries'])
        self.assertEqual(summary['independentLanguageReviews'], 0)
        self.assertFalse(summary['nativeIOSCompiled'])

    def test_current_reconstruction_rejects_wrong_meaning_targets_answers_and_unreviewed_old_records(self):
        pack = json.loads((ROOT / 'Sources/LearningCore/Resources/foundation.json').read_text())
        changes = [
            lambda p: next(w for w in p['items'] if w['id'] == 'vn2p007').update(meaning='Already knows every meaning of 消化'),
            lambda p: next(e for e in p['exercises'] if e['id'] == 'evn2p023a').update(answerIndex=-1),
            lambda p: next(s for s in p['sentences'] if s['id'] == 'svn3g055a').update(translation='Unreviewed old edit'),
        ]
        for change in changes:
            changed = copy.deepcopy(pack); change(changed)
            with self.subTest(change=change), self.assertRaises(AssertionError):
                check_prior_changes(resource=json.dumps(changed, ensure_ascii=False).encode())

    def test_historical_runtime_and_degree_gates_cannot_freeze_away_a_new_water_meaning_or_wrong_binding(self):
        pack = json.loads((ROOT / 'Sources/LearningCore/Resources/foundation.json').read_text())
        sentence = next(s for s in pack['sentences'] if s['id'] == 'svn3z001a')
        segment = next(s for s in sentence['segments'] if s['itemID'] == 'vn3z006')
        segment['itemID'] = 'vn3g055'
        with self.assertRaises(AssertionError):
            check_runtime(resource=json.dumps(pack, ensure_ascii=False).encode())
        with self.assertRaises(AssertionError):
            check_degree(pack)
        self.assertTrue(check_runtime()['subsequentBodyChapterVerified'])
        self.assertTrue(check_degree()['allOldCollectionsPreserved'])

    def test_actual_manual_workflow_must_keep_both_body_and_annotation_regressions(self):
        workflow = expected_workflow()
        self.assertIn(b'on:\n  workflow_dispatch:', workflow)
        for event in ['push', 'pull_request', 'schedule']:
            self.assertNotIn(('\n  ' + event + ':').encode(), workflow)
        for check in [b'          python3 scripts/check_n2_body.py\n',
                      b'          python3 scripts/check_ios_test_runs.py preflight build/annotation-smoke.log\n']:
            self.assertEqual(workflow.count(check), 1)
            with self.subTest(check=check), self.assertRaises(AssertionError):
                check_runtime(workflow=workflow.replace(check, b''))
