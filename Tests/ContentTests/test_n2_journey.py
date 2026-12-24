import copy
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts'))
import check_n2_journey as journey
from audit_curriculum import audit


class JourneyChapterTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.words, cls.readings = [json.loads((ROOT / 'content/batches' / e['batch']).read_bytes())
                                   for e in journey.ENTRIES]

    def test_new_chapter_keeps_assessments_and_counts_only_new_roots(self):
        report = journey.check_prior_changes()
        self.assertEqual((report['previousAssessments'], report['assessments']), (93, 1))
        runtime, _ = journey.expected()
        result = audit(json.loads(runtime), json.loads(journey.previous('content/syllabus.json')),
                       json.loads(journey.previous('content/reference/openjlpt-grammar.json')))
        self.assertFalse(result['errors'] or result['wordContextGaps'])
        n2 = result['stages'][-1]
        self.assertEqual(n2['actual'], dict(words=1014, knowledgePoints=128, readings=131,
                                            assessments=30, lessons=317))
        self.assertEqual(n2['grammarPatterns'], dict(covered=123, required=123, missing=[]))
        self.assertEqual(n2['deficits'], dict(words=1486, knowledgePoints=12, readings=9))

    def test_readings_cannot_be_attached_twice_or_to_unknown_units(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / 'words.tsv'
            for unit in ['lvn2u08', 'unknown']:
                path.write_text(journey.WORDS.read_text() + f'\nT\t{unit}\trn2m002\n')
                with self.assertRaisesRegex(ValueError, 'Invalid lesson passage'):
                    journey.compile_words(path, {})

    def test_missing_passages_and_held_out_passages_are_never_lesson_practice(self):
        pack = json.loads(journey.expected()[0])
        lesson = next(u for u in pack['lessons'] if u['id'] == 'lvn2u08')
        self.assertEqual(lesson['readingID'], 'rn2m001')
        for rid in ['missing', 'rn2m003']:
            lesson['readingID'] = rid
            with self.assertRaisesRegex(AssertionError, 'invalid practice reading'):
                journey.validate(pack)
        with self.assertRaisesRegex(AssertionError, 'invalid practice reading'):
            journey.validate(pack, pending_reading_ids={'rn2m003'})
        lesson['readingID'] = 'missing'
        journey.validate(pack, pending_reading_ids={'missing'})
        with self.assertRaisesRegex(AssertionError, 'invalid practice reading'):
            journey.validate(pack, pending_reading_ids={'another'})

    def test_reading_practice_cannot_assume_vocabulary_from_later_units(self):
        readings = copy.deepcopy(self.readings)
        readings['readings'][0]['vocabulary'][0]['itemID'] = 'vn2u060'
        with self.assertRaisesRegex(AssertionError, 'before its new vocabulary'):
            journey.verify_links(self.words, readings, json.loads(journey.previous(journey.RESOURCE)))

    def test_direction_guest_and_line_have_context_specific_readings(self):
        baseline = json.loads(journey.previous(journey.RESOURCE))
        for sid, surface, wrong in [('rn2m001sc', '方', 'かた'), ('rn2m003sa', '方', 'ほう'),
                                    ('rn2m003sf', '行', 'い'), ('rn2m003se', '降', 'ふ')]:
            with self.subTest(sid=sid):
                readings = copy.deepcopy(self.readings)
                sentence = next(s for s in readings['sentences'] if s['id'] == sid)
                next(p for p in sentence['segments'] if p['text'] == surface)['reading'] = wrong
                with self.assertRaisesRegex(AssertionError, sid):
                    journey.verify_links(self.words, readings, baseline)

    def test_dictionary_and_exercise_keys_reject_invented_readings_and_wrong_answers(self):
        facts = json.loads(journey.FACTS.read_bytes())['entries']
        for name, wrong in [('関西', 'かんせい'), ('東西', 'ひがしにし')]:
            items = copy.deepcopy(self.words['items'])
            next(w for w in items if w['text'] == name)['acceptedReadings'] = [wrong]
            with self.assertRaisesRegex(AssertionError, 'Unverified reading'):
                journey.verify_words(items, facts, [], prefix='vn2u', count=60, allowed_misc={'abbreviation'})
        words = copy.deepcopy(self.words)
        question = words['exercises'][0]
        question['answerIndex'] = (question['answerIndex'] + 1) % len(question['choices'])
        with self.assertRaises(AssertionError):
            journey.verify_links(words, self.readings, json.loads(journey.previous(journey.RESOURCE)))

    def test_older_resource_cannot_silently_drop_the_new_chapter(self):
        with self.assertRaisesRegex(AssertionError, 'differs from reconstruction'):
            journey.check_prior_changes(journey.previous(journey.RESOURCE))
