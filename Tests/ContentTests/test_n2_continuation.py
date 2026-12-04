import copy
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts'))
from check_n2_continuation import check_prior_changes, check_sources, expected_workflow
from check_n2_body import check_prior_changes as check_body
from check_runtime_integration import check_prior_changes as check_runtime


class ContinuationChapterTests(unittest.TestCase):
    def test_grouped_forms_have_original_reading_witnesses_and_isolated_assessments(self):
        proof = check_sources()
        self.assertTrue(proof['registered'])
        self.assertEqual((proof['newGrammar'], proof['newPatterns'], proof['grammarContexts']), (7, 6, 42))
        self.assertEqual((proof['practiceReadings'], proof['newAssessments'], proof['readingQuestions']), (6, 2, 16))
        self.assertEqual((proof['newWordRoots'], proof['unknownOccurrences'], proof['oldHeldoutLeaks']), (0, 0, 0))
        self.assertTrue(proof['acrossBlockBoundaries'])
        self.assertEqual(proof['independentLanguageReviews'], 0)
        self.assertFalse(proof['nativeIOSCompiled'])

    def test_historical_gates_validate_the_live_chapter_before_using_the_old_checkpoint(self):
        self.assertTrue(check_prior_changes()['allOldCollectionsPreserved'])
        pack = json.loads((ROOT / 'Sources/LearningCore/Resources/foundation.json').read_text())
        for mode in ['completionConfusedWithResolution', 'assessmentAnswer', 'oldTableSense']:
            changed = copy.deepcopy(pack)
            if mode == 'completionConfusedWithResolution':
                next(i for i in changed['items'] if i['id'] == 'gn2i003')['explanation'] = '困り抜く proves the problem was solved.'
            elif mode == 'assessmentAnswer':
                q = next(r for r in changed['readings'] if r['id'] == 'rn2808')['questions'][0]
                q['answerIndex'] = (q['answerIndex'] + 1) % 3
            else:
                s = next(s for s in changed['sentences'] if s['id'] == 'rn2801sd')
                next(t for t in s['segments'] if t['itemID'] == 'vn4o006')['itemID'] = 'vn6200'
            encoded = json.dumps(changed, ensure_ascii=False).encode()
            for gate in [check_prior_changes, check_body, check_runtime]:
                with self.subTest(mode=mode, gate=gate.__module__), self.assertRaises(AssertionError):
                    gate(resource=encoded)

    def test_workflow_preserves_manual_dispatch_and_every_prior_annotation_gate(self):
        workflow = expected_workflow()
        self.assertIn(b'on:\n  workflow_dispatch:', workflow)
        for event in ['push', 'pull_request', 'schedule']:
            self.assertNotIn(('\n  ' + event + ':').encode(), workflow)
        for command in [b'          python3 scripts/check_n2_continuation.py\n',
                        b'          python3 scripts/check_n2_body.py\n',
                        b'          python3 scripts/check_ios_test_runs.py preflight build/annotation-smoke.log\n']:
            self.assertEqual(workflow.count(command), 1)
            with self.subTest(command=command), self.assertRaises(AssertionError):
                check_runtime(workflow=workflow.replace(command, b''))
