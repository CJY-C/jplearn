import copy
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts'))
from build_content import encode_resource
import check_n2_contrast as chapter
import check_n2_tools_motion as prior


class ContrastTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.grammar, cls.reading = [
            json.loads((ROOT / 'content/batches' / entry['batch']).read_bytes())
            for entry in chapter.ENTRIES]
        cls.sentences = {s['id']: s for s in cls.reading['sentences']}

    def test_chapter_preserves_words_and_maps_each_group_to_unseen_transfer(self):
        report = chapter.check_prior_changes()
        self.assertEqual((report['grammarFunctionCredit'], report['referencePatternCredit'],
                          report['newWordRootCredit']), (8, 8, 0))
        self.assertEqual((report['grammarQuestions'], report['ordinaryReadings'],
                          report['assessmentReadings'], report['readingQuestions']), (48, 8, 2, 20))
        self.assertEqual(report['protectedEarlierAssessments'], 89)
        self.assertEqual(report['unresolvedAnnotatedLexicalOccurrences'], 0)
        self.assertEqual(len(report['criticalSenseBindings']), 48)

    def test_assessment_cannot_become_a_lesson_or_lose_a_target(self):
        g = copy.deepcopy(self.grammar)
        g['lessons'][0]['readingID'] = 'rn2k009'
        with self.assertRaisesRegex(AssertionError, 'Practice link'):
            chapter.check_links(g, self.reading, self.sentences)
        r = copy.deepcopy(self.reading)
        r['readings'][-1]['grammarIDs'].remove('gn2k004')
        with self.assertRaisesRegex(AssertionError, 'independent transfer'):
            chapter.check_links(self.grammar, r, self.sentences)

    def test_target_must_occur_in_text_even_when_listed_as_a_prerequisite(self):
        sentences = copy.deepcopy(self.sentences)
        for sid in self.reading['readings'][0]['sentenceIDs']:
            for segment in sentences[sid]['segments']:
                segment['text'] = segment['text'].replace('ことなく', 'ずに')
        with self.assertRaisesRegex(AssertionError, 'gn2k001'):
            chapter.check_links(self.grammar, self.reading, sentences)

    def test_assessment_fragment_is_detected_even_across_two_block_boundaries(self):
        old = json.loads(chapter.previous(chapter.RESOURCE))
        sentences = {s['id']: s for s in old['sentences']}
        left, right = [chapter.text(self.sentences['rn2k009s' + key]) for key in 'cd']
        for target, error in [('rn2k001', 'leaked into practice'), ('rn2k010', 'pair overlaps')]:
            r = copy.deepcopy(self.reading)
            by_id = {s['id']: s for s in r['sentences']}
            by_id[target + 'sa']['segments'].append(dict(text=left[-10:]))
            by_id[target + 'sb']['segments'].insert(0, dict(text=right[:10]))
            with self.subTest(target=target), self.assertRaisesRegex(AssertionError, error):
                chapter.check_isolation(sentences, old['readings'], self.grammar, r)

    def test_answer_change_is_not_hidden_by_the_historical_checkpoint(self):
        data = (ROOT / chapter.RESOURCE).read_bytes()
        pack = json.loads(data)
        self.assertEqual(encode_resource(pack), data)
        source = self.reading['readings'][-1]
        reading = next(r for r in pack['readings'] if r['id'] == source['id'])
        expected = source['questions'][1]
        question = next(q for q in reading['questions'] if q['id'] == expected['id'])
        self.assertEqual(question['answerIndex'], expected['answerIndex'])
        self.assertGreater(len(question['choices']), 1)
        question['answerIndex'] = (question['answerIndex'] + 1) % len(question['choices'])
        altered = encode_resource(pack)
        with self.assertRaisesRegex(AssertionError, 'differs from reconstruction'):
            prior.check_prior_changes(resource=altered)

    def test_live_metadata_cannot_drop_earlier_patterns(self):
        path = ROOT / 'content/syllabus.json'
        data = json.loads(path.read_bytes())
        data['grammarCoverage'].pop('N2:ni-tsuki')
        read = Path.read_bytes
        with patch.object(Path, 'read_bytes', lambda p: chapter.encoded(data) if p == path else read(p)):
            with self.assertRaisesRegex(AssertionError, 'syllabus'):
                prior.check_prior_changes()


if __name__ == '__main__':
    unittest.main()
