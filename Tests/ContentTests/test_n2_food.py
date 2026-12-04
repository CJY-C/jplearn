import copy
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts'))
from check_n2_food import check_prior_changes, check_sources, expected_manifest, expected_workflow
from check_n2_continuation import check_prior_changes as check_continuation
from check_runtime_integration import check_prior_changes as check_runtime


class FoodVocabularyTests(unittest.TestCase):
    def test_source_checked_words_group_variants_and_keep_distinct_meanings_and_homographs(self):
        proof = check_sources()
        self.assertTrue(proof['registered'])
        self.assertEqual((proof['newN2Roots'], proof['newN3Roots'], proof['additionalSenses']), (26, 6, 2))
        self.assertEqual((proof['newMeaningTargets'], proof['contexts'], proof['exercises']), (34, 68, 34))
        self.assertEqual((proof['oldHeldoutReadingsProtected'], proof['oldHeldoutLeaks']), (87, 0))
        self.assertEqual(proof['unknownOccurrences'], 0)
        self.assertEqual(proof['independentLanguageReviews'], 0)
        self.assertFalse(proof['nativeIOSCompiled'])

    def test_earlier_gates_cannot_hide_new_wrong_readings_meanings_or_root_credit(self):
        self.assertTrue(check_prior_changes()['allOldCollectionsPreserved'])
        pack = json.loads((ROOT / 'Sources/LearningCore/Resources/foundation.json').read_text())
        for mode in ['restrictedReading', 'borrowedMeaning', 'duplicateRoot']:
            changed = copy.deepcopy(pack)
            if mode == 'restrictedReading':
                next(w for w in changed['items'] if w['id'] == 'vn2q011')['acceptedReadings'] = ['からい']
            elif mode == 'borrowedMeaning':
                sentence = next(s for s in changed['sentences'] if s['id'] == 'svn2q023a')
                next(s for s in sentence['segments'] if s['itemID'] == 'vn2q023')['itemID'] = 'vn3i164'
            else:
                next(w for w in changed['items'] if w['id'] == 'vn2q025')['lexemeID'] = None
            for gate in [check_prior_changes, check_continuation, check_runtime]:
                with self.subTest(mode=mode, gate=gate.__module__), self.assertRaises(AssertionError):
                    gate(resource=json.dumps(changed, ensure_ascii=False).encode())

    def test_new_word_lookup_freezes_old_sources_and_workflow_stays_manual(self):
        manifest = expected_manifest()
        self.assertEqual(manifest['vocabularySnapshots'][-1], dict(
            throughSource='n2-continuation-readings.tsv', wordSourcesThrough='n2-body-and-perception.tsv'))
        workflow = expected_workflow()
        self.assertIn(b'on:\n  workflow_dispatch:', workflow)
        for event in ['push', 'pull_request', 'schedule']:
            self.assertNotIn(('\n  ' + event + ':').encode(), workflow)
        for command in [b'          python3 scripts/check_n2_food.py\n',
                        b'          python3 scripts/check_n2_continuation.py\n',
                        b'          python3 scripts/check_ios_test_runs.py preflight build/annotation-smoke.log\n']:
            self.assertEqual(workflow.count(command), 1)
            with self.subTest(command=command), self.assertRaises(AssertionError):
                check_runtime(workflow=workflow.replace(command, b''))
