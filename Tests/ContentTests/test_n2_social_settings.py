import copy
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts'))
from check_n2_social_settings import check_prior_changes, check_sources, expected_manifest, expected_workflow
from check_n2_food import check_prior_changes as check_food
from check_runtime_integration import check_prior_changes as check_runtime


class SocialSettingsVocabularyTests(unittest.TestCase):
    def test_checked_roots_meaning_transfer_and_reading_prerequisites_do_not_pad_n2_credit(self):
        proof = check_sources()
        self.assertTrue(proof['registered'])
        self.assertEqual((proof['newN2Roots'], proof['newN3Roots'], proof['additionalSenses']), (50, 8, 1))
        self.assertEqual((proof['newMeaningTargets'], proof['contexts'], proof['exercises']), (59, 118, 59))
        self.assertEqual(proof['annotatedOccurrences'], 764)
        self.assertEqual((proof['oldHeldoutReadingsProtected'], proof['oldHeldoutLeaks']), (87, 0))
        self.assertEqual(proof['unknownOccurrences'], 0)
        self.assertEqual(proof['independentLanguageReviews'], 0)
        self.assertFalse(proof['nativeIOSCompiled'])

    def test_older_gates_validate_the_live_course_before_projecting_historical_metadata(self):
        self.assertTrue(check_prior_changes()['allOldCollectionsPreserved'])
        pack = json.loads((ROOT / 'Sources/LearningCore/Resources/foundation.json').read_text())
        for mode in ['readingContext', 'borrowedFlowMeaning', 'duplicateRoot']:
            changed = copy.deepcopy(pack)
            if mode == 'readingContext':
                next(w for w in changed['items'] if w['id'] == 'vn2r025')['acceptedReadings'] = ['ちょうじ']
            elif mode == 'borrowedFlowMeaning':
                sentence = next(s for s in changed['sentences'] if s['id'] == 'svn2r018a')
                next(s for s in sentence['segments'] if s['itemID'] == 'vn3ab009')['itemID'] = 'vn3a049'
            else:
                next(w for w in changed['items'] if w['id'] == 'vn3ab009')['lexemeID'] = None
            for gate in [check_prior_changes, check_food, check_runtime]:
                with self.subTest(mode=mode, gate=gate.__module__), self.assertRaises(AssertionError):
                    gate(resource=json.dumps(changed, ensure_ascii=False).encode())

    def test_old_word_lookup_stays_frozen_and_new_guard_preserves_the_manual_native_workflow(self):
        self.assertEqual(expected_manifest()['vocabularySnapshots'][-1], dict(
            throughSource='n2-food-and-household.tsv', wordSourcesThrough='n2-food-and-household.tsv'))
        workflow = expected_workflow()
        self.assertIn(b'on:\n  workflow_dispatch:', workflow)
        for event in ['push', 'pull_request', 'schedule']:
            self.assertNotIn(('\n  ' + event + ':').encode(), workflow)
        for command in [b'          python3 scripts/check_n2_social_settings.py\n',
                        b'          python3 scripts/check_n2_food.py\n',
                        b'          python3 scripts/check_n2_continuation.py\n',
                        b'          python3 scripts/check_ios_test_runs.py preflight build/annotation-smoke.log\n']:
            self.assertEqual(workflow.count(command), 1)
            with self.subTest(command=command), self.assertRaises(AssertionError):
                check_runtime(workflow=workflow.replace(command, b''))
