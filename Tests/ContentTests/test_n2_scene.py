import copy
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts'))
import check_n2_scene as scene
import check_n2_commerce as commerce
from audit_curriculum import audit


class SceneChapterTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.batch = json.loads((ROOT / scene.BATCH).read_bytes())
        cls.facts = json.loads(scene.FACTS.read_bytes())['entries']
        cls.previous = json.loads(scene.previous(scene.RESOURCE))

    def test_book_selection_adds_no_reference_patterns_or_reading_changes(self):
        result = scene.check_prior_changes()
        self.assertEqual((result['newRoots'], result['contexts'], result['previousAssessments']), (40, 80, 96))
        pack = json.loads(scene.expected()[0])
        self.assertEqual(pack['readings'], self.previous['readings'])
        report = audit(pack, json.loads(scene.previous('content/syllabus.json')),
                       json.loads(scene.previous('content/reference/openjlpt-grammar.json')))
        self.assertFalse(report['errors'] or report['wordContextGaps'])
        n2 = report['stages'][-1]
        self.assertEqual(n2['actual'], dict(words=1134, lessons=353, knowledgePoints=140,
                                           readings=140, assessments=32))
        self.assertEqual(n2['grammarPatterns'], dict(covered=123, required=123, missing=[]))
        self.assertEqual(n2['deficits'], dict(words=1366))
        with self.assertRaisesRegex(AssertionError, 'Scene'):
            commerce.check_prior_changes(scene.previous(scene.RESOURCE))

    def test_dictionary_senses_readings_and_credit(self):
        entries = {item['word']: item for item in self.facts}
        for hand in ['右手', '左手']:
            self.assertEqual(entries[hand]['selectedSenses'], [1, 2])
            self.assertEqual(sum(i['text'] == hand for i in self.batch['items']), 1)
        for key, value in [('reading', 'みぎで'), ('acceptedReadings', ['みぎがわ']),
                           ('meaning', '右脚'), ('lexemeID', 'v0001')]:
            items = copy.deepcopy(self.batch['items'])
            items[0][key] = value
            with self.subTest(key=key), self.assertRaises(AssertionError):
                scene.verify_dictionary(items, self.facts, self.previous['items'],
                                        prefix='vn2x', count=40, allowed_misc=set())

    def test_narrative_bindings_keep_the_physical_context(self):
        for key, spelling, field, wrong in [
            ('003a', '触', 'itemID', 'vn3p003'), ('015b', '流れる', 'itemID', 'vn3g055'),
            ('016b', '下', 'reading', 'した'), ('018a', '行く手', 'reading', 'いくて'),
            ('023b', '閉', 'reading', 'と'), ('034a', '方', 'itemID', 'vn5710')
        ]:
            batch = copy.deepcopy(self.batch)
            s = next(s for s in batch['sentences'] if s['id'] == 'svn2x' + key)
            next(p for p in s['segments'] if p['text'] == spelling)[field] = wrong
            with self.subTest(key=key), self.assertRaisesRegex(AssertionError, 'Unexpected reading or sense'):
                scene.verify_links(batch, self.previous)
