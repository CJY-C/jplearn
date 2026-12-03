import copy
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts'))
from check_n2_degree import check_prior_changes as check_degree
from check_runtime_integration import check_prior_changes, expected_workflow


class RuntimeIntegrationTests(unittest.TestCase):
    def test_hotfix_parity_preserves_the_verified_course_and_separates_native_acceptance(self):
        result = check_prior_changes()
        self.assertEqual(result['copiedHotfixFiles'], 27)
        self.assertEqual(result['oldAuthoringFilesPreserved'], 128)
        self.assertEqual(result['build'], 37)
        self.assertEqual(result['buildTrigger'], 'workflow_dispatch')
        self.assertTrue(result['courseUnchanged'])
        self.assertFalse(result['native022Executed'])
        self.assertTrue(check_degree()['allOldCollectionsPreserved'])

    def test_metadata_checkpoint_cannot_hide_course_changes_or_skip_the_annotation_preflight(self):
        resource = (ROOT / 'Sources/LearningCore/Resources/foundation.json').read_bytes()
        changed = json.loads(resource)
        next(i for i in changed['items'] if i['id'] == 'gn2h001')['meaning'] = 'Unexpected new meaning'
        with self.assertRaises(AssertionError):
            check_prior_changes(resource=json.dumps(changed, ensure_ascii=False).encode())
        with self.assertRaises(AssertionError):
            check_degree(changed)
        workflow = expected_workflow()
        self.assertIn(b'on:\n  workflow_dispatch:', workflow)
        for event in ['push', 'pull_request', 'schedule']:
            self.assertNotIn(('\n  '+event+':').encode(), workflow)
        check = b'          python3 scripts/check_ios_test_runs.py preflight build/annotation-smoke.log\n'
        self.assertEqual(workflow.count(check), 1)
        with self.assertRaises(AssertionError):
            check_prior_changes(workflow=workflow.replace(check, b''))
