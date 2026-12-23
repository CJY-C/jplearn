import copy
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts'))
import check_n2_house as house


class HouseVocabularyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.batch = json.loads((ROOT / house.BATCH).read_bytes())
        cls.facts = json.loads(house.FACTS.read_bytes())['entries']

    def test_eight_units_with_two_contexts_per_word_keep_earlier_assessments(self):
        result = house.check_prior_changes()
        self.assertEqual(result['previousAssessments'], 93)
        self.assertEqual(result['newRoots'], 40)
        self.assertEqual([len(u['itemIDs']) for u in self.batch['lessons']], [5] * 8)

    def test_irregular_and_restricted_forms_are_scoped_to_the_written_word(self):
        words = copy.deepcopy(self.batch['items'])
        self.assertEqual(words[20]['reading'], 'ゆかた')
        self.assertEqual(words[20]['acceptedReadings'], ['よくい'])
        for n, extra in [(23, 'じょうり'), (36, 'はだぎぬ')]:
            with self.subTest(text=words[n]['text']):
                words[n]['acceptedReadings'] = [extra]
                with self.assertRaisesRegex(AssertionError, 'Unverified reading'):
                    house.verify_words(words, self.facts, [])
                del words[n]['acceptedReadings']

    def test_turning_a_corner_cannot_use_the_music_reading(self):
        batch = copy.deepcopy(self.batch)
        sentence = next(s for s in batch['sentences'] if s['id'] == 'svn2t008b')
        next(p for p in sentence['segments'] if p['text'] == '曲')['reading'] = 'きょく'
        with self.assertRaisesRegex(AssertionError, '008b'):
            house.verify_examples(batch, json.loads(house.previous(house.RESOURCE)))

    def test_replacing_a_new_sentence_fails_before_historical_projection(self):
        runtime, _ = house.expected()
        changed = runtime.replace('先穿上白色分趾袜'.encode(), b'wrong')
        self.assertNotEqual(changed, runtime)
        with self.assertRaisesRegex(AssertionError, 'differs from reconstruction'):
            house.check_prior_changes(changed)
