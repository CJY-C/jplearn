import copy
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts'))
import check_n2_stance as chapter
import check_n2_contrast as prior
from audit_curriculum import audit


class StanceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.g, cls.r = [json.loads((ROOT / 'content/batches' / e['batch']).read_bytes())
                        for e in chapter.ENTRIES]
        cls.sentences = {s['id']: s for s in cls.g['sentences'] + cls.r['sentences']}

    def test_last_seven_reference_patterns_are_covered_without_lowering_n2_goals(self):
        report = chapter.check_prior_changes()
        self.assertEqual((report['grammarFunctions'], report['grammarQuestions'],
                          report['ordinaryReadings'], report['assessmentReadings'],
                          report['readingQuestions'], report['newWordRoots']), (7, 42, 7, 2, 18, 0))
        self.assertEqual(report['protectedEarlierAssessments'], 91)
        runtime, metadata, _, _ = chapter.reconstruct(chapter.sources())
        result = audit(json.loads(runtime), metadata['content/syllabus.json'],
                       json.loads((ROOT / 'content/reference/openjlpt-grammar.json').read_bytes()))
        self.assertFalse(result['errors'])
        self.assertFalse(result['wordContextGaps'])
        n2 = result['stages'][-1]
        self.assertEqual(n2['grammarPatterns'], dict(covered=123, required=123, missing=[]))
        self.assertEqual(n2['required'], dict(words=2500, knowledgePoints=140, readings=140,
                                               lessons=100, assessments=28))
        self.assertEqual(n2['deficits'], dict(words=1586, knowledgePoints=12, readings=12))
        self.assertFalse(result['complete'])

    def test_homographs_and_irregular_verb_readings_are_not_interchangeable(self):
        for sid, surface, reading, wid in [
            ('sgn2l005c', '上', 'じょう', None),
            ('rn2l002sd', '来', 'き', 'v0031'),
            ('rn2l007se', '来', 'き', 'v0031'),
            ('rn2l008sc', '開', 'ひら', 'vn4o002'),
            ('rn2l009sd', '立', 'た', 'vn6125'),
            ('rn2l009se', '歌', 'うた', 'vn5041'),
        ]:
            sentences = copy.deepcopy(self.sentences)
            segment = next(p for p in sentences[sid]['segments'] if p['text'] == surface)
            segment.update(reading=reading, itemID=wid)
            with self.subTest(sid=sid), self.assertRaisesRegex(AssertionError, 'Incorrect sense or reading'):
                chapter.verify_links(self.g, self.r, sentences)

    def test_volitional_ending_cannot_teach_the_adverb_mou(self):
        sentences = copy.deepcopy(self.sentences)
        parts = sentences['rn2l007sd']['segments']
        position = next(i for i, p in enumerate(parts) if p['text'].startswith('もうとした'))
        ending = parts[position]
        adverb = next(p for p in parts if p['text'] == 'もう' and p['itemID'])
        parts[position:position+1] = [adverb, dict(ending, text=ending['text'][2:])]
        self.assertEqual(chapter.text(sentences['rn2l007sd']), chapter.text(self.sentences['rn2l007sd']))
        with self.assertRaisesRegex(AssertionError, 'Volitional ending'):
            chapter.verify_links(self.g, self.r, sentences)

    def test_declared_target_needs_evidence_in_both_training_and_assessment(self):
        for index in [4, 7]:
            r = copy.deepcopy(self.r)
            a = r['readings'][index]
            for q in a['questions']:
                q['evidenceSentenceIDs'] = [a['sentenceIDs'][0], a['sentenceIDs'][2]]
            with self.subTest(article=a['id']), self.assertRaisesRegex(AssertionError, 'Missing textual evidence'):
                chapter.verify_links(self.g, r, self.sentences)

    def test_assessments_are_not_directly_teachable_and_not_duplicated(self):
        g = copy.deepcopy(self.g)
        g['lessons'][0]['readingID'] = 'rn2l008'
        with self.assertRaisesRegex(AssertionError, 'Practice link'):
            chapter.verify_links(g, self.r, self.sentences)
        r = copy.deepcopy(self.r)
        r['readings'][-1]['grammarIDs'].append('gn2l001')
        with self.assertRaisesRegex(AssertionError, 'Missing independent transfer'):
            chapter.verify_links(self.g, r, self.sentences)

    def test_prior_checkpoint_cannot_mask_a_lost_reference_or_an_edited_question(self):
        catalog = ROOT / 'content/catalog.json'
        altered = json.loads(catalog.read_bytes())
        altered['references'].pop()
        read = Path.read_bytes
        with patch.object(Path, 'read_bytes', lambda p: chapter.encoded(altered) if p == catalog else read(p)):
            with self.assertRaisesRegex(AssertionError, 'Historical content changed.*content/catalog.json'):
                prior.check_prior_changes()
        runtime = (ROOT / chapter.RESOURCE).read_bytes()
        q = self.r['readings'][-1]['questions'][-1]
        modified = runtime.replace(q['prompt'].encode(), b'unrelated question')
        self.assertNotEqual(runtime, modified)
        with self.assertRaisesRegex(AssertionError, 'differs from reconstruction'):
            prior.check_prior_changes(resource=modified)


if __name__ == '__main__':
    unittest.main()
