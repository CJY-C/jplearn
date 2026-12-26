import copy
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts'))
import check_n2_commerce as commerce
import check_n2_roles as roles
from audit_curriculum import audit


class CommerceChapterTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.batch = json.loads((ROOT / commerce.BATCH).read_bytes())
        cls.previous = json.loads(commerce.previous(commerce.RESOURCE))

    def test_preserve_assessments_and_add_only_distinct_words(self):
        result = commerce.check_prior_changes()
        self.assertEqual((result['newRoots'], result['contexts'], result['lessons']), (40, 80, 8))
        pack = json.loads(commerce.expected()[0])
        self.assertEqual(pack['readings'], self.previous['readings'])
        report = audit(pack, json.loads(commerce.previous('content/syllabus.json')),
                       json.loads(commerce.previous('content/reference/openjlpt-grammar.json')))
        self.assertFalse(report['errors'] or report['wordContextGaps'])
        n2 = report['stages'][-1]
        self.assertEqual(n2['actual'], dict(words=1094, lessons=345, knowledgePoints=140,
                                           readings=140, assessments=32))
        self.assertEqual(n2['deficits'], dict(words=1406))

    def test_reject_counter_confusion_and_wrong_subtraction_sense(self):
        for sid, spelling, field, wrong in [
            ('002b', '人', 'reading', 'ひと'), ('004a', '人', 'itemID', 'v0020'),
            ('016a', '四', 'reading', 'よん'), ('016a', '月', 'reading', 'つき'),
            ('017b', '九', 'reading', 'きゅう'), ('018a', '二', 'itemID', 'vn5516'),
            ('028b', '引く', 'itemID', 'vn5224'), ('033a', '分', 'itemID', 'v0101'),
            ('036b', '働', 'itemID', 'vn3i082'), ('039b', '何', 'reading', 'なに')
        ]:
            batch = copy.deepcopy(self.batch)
            s = next(s for s in batch['sentences'] if s['id'] == 'svn2w' + sid)
            next(p for p in s['segments'] if p['text'] == spelling)[field] = wrong
            with self.subTest(sid=sid, spelling=spelling), self.assertRaises(AssertionError):
                commerce.verify_links(batch, self.previous)

    def test_search_spellings_and_earlier_snapshots_cannot_replace_the_live_chapter(self):
        for word, wrong in [('小遣い', 'こずかい'), ('ベテラン', 'ゔぇてらん')]:
            batch = copy.deepcopy(self.batch)
            next(item for item in batch['items'] if item['text'] == word)['acceptedReadings'] = [wrong]
            with self.assertRaises(AssertionError):
                commerce.verify_words(batch['items'], json.loads(commerce.FACTS.read_bytes())['entries'],
                                      [], prefix='vn2w', count=40, allowed_misc={'abbreviation'})
        with self.assertRaisesRegex(AssertionError, 'Commerce'):
            roles.check_prior_changes(commerce.previous(commerce.RESOURCE))
