import copy
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts'))
import check_n2_school as school
import check_n2_journey as journey
from audit_curriculum import audit


class SchoolChapterTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.batch = json.loads((ROOT / school.BATCH).read_bytes())
        cls.facts = json.loads(school.FACTS.read_bytes())['entries']

    def test_earlier_readings_and_targets_survive_the_school_chapter(self):
        result = school.check_prior_changes()
        self.assertEqual(result['previousAssessments'], 94)
        self.assertEqual((result['newRoots'], result['contexts'], result['lessons']), (40, 80, 8))
        pack = json.loads(school.expected()[0])
        report = audit(pack, json.loads(school.previous('content/syllabus.json')),
                       json.loads(school.previous('content/reference/openjlpt-grammar.json')))
        self.assertFalse(report['errors'] or report['wordContextGaps'])
        self.assertEqual(report['stages'][-1]['actual'], dict(words=1054, knowledgePoints=128,
                                                             readings=131, lessons=325, assessments=30))
        self.assertEqual(report['stages'][-1]['deficits'], dict(words=1446, knowledgePoints=12, readings=9))

    def test_transitive_pairs_and_same_characters_are_not_interchangeable(self):
        pack = json.loads(school.previous(school.RESOURCE))
        for sid, surface, wrong, field in [
            ('001a', '通', 'とお', 'reading'), ('002a', '渡', 'vn5044', 'itemID'),
            ('017b', '点', 'vn3a101', 'itemID'), ('038b', '閉', 'し', 'reading'),
            ('040b', '訪', 'おとず', 'reading')
        ]:
            with self.subTest(sid=sid):
                batch = copy.deepcopy(self.batch)
                sentence = next(s for s in batch['sentences'] if s['id'] == 'svn2v' + sid)
                next(s for s in sentence['segments'] if s['text'] == surface)[field] = wrong
                with self.assertRaisesRegex(AssertionError, sid):
                    school.verify_links(batch, pack)

    def test_dictionary_direction_and_selected_dictionary_senses(self):
        terms = {w['text']: w for w in self.batch['items']}
        senses = {f['reference']['word']: f['selectedSenses'] for f in self.facts}
        for name, sense, direction in [('和英', 2, '从日语查英语'), ('英和', 2, '从英语查日语'),
                                       ('漢和', 3, '用日语解释汉字')]:
            self.assertEqual(senses[name], [sense])
            self.assertIn(direction, terms[name]['meaning'])
        self.assertTrue(any({terms['和英']['id'], terms['英和']['id']} <= set(u['itemIDs'])
                            for u in self.batch['lessons']))
        corrupted = copy.deepcopy(self.batch['items'])
        next(w for w in corrupted if w['text'] == '和英')['meaning'] = terms['英和']['meaning']
        with self.assertRaises(AssertionError):
            school.verify_words(corrupted, self.facts, [], prefix='vn2v', count=40, allowed_misc={'abbreviation'})

    def test_journey_verifier_cannot_ignore_a_missing_school_chapter(self):
        with self.assertRaisesRegex(AssertionError, 'School chapter'):
            journey.check_prior_changes(school.previous(school.RESOURCE))
