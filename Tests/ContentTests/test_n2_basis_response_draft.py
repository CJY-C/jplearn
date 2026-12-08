import copy
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts'))
from check_n2_basis_response_draft import (
    RESOURCE, check_draft, check_selected_dictionary, compile_draft, compile_reading_draft,
    inspect_batches, inspect_readings, plain, previous, read_review,
)


class BasisResponseDraftTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pack, cls.words, cls.grammar, _ = compile_draft()
        cls.readings = compile_reading_draft(cls.pack, cls.grammar)
        cls.review = read_review()

    def test_draft_preserves_current_course_and_awards_no_coverage(self):
        proof = check_draft()
        self.assertFalse(proof['registered'])
        self.assertEqual((proof['grammarDraftFunctions'], proof['grammarContexts']), (9, 54))
        self.assertEqual((proof['prerequisiteRoots'], proof['prerequisiteContexts']), (6, 12))
        self.assertEqual((proof['grammarFunctionCredit'], proof['newN2WordRootCredit'], proof['referencePatternCredit']), (0, 0, 0))
        self.assertEqual(proof['oldContentFilesPreserved'], 413)
        self.assertEqual(proof['oldHeldoutLeaks'], 0)
        self.assertIn('registration and runtime gates', proof['pending'])
        self.assertEqual((proof['readingDraft']['practice'], proof['readingDraft']['assessments']), (8, 2))

    def test_semantic_check_rejects_wrong_word_credit_readings_and_quantity_answers(self):
        cases = [
            ('expectationBorrowsAnswer', 'Expectation response cannot borrow answer-word mastery'),
            ('tableBorrowsDesk', 'Incorrect sense binding'),
            ('physicalPaintingBorrowsNarration', 'Incorrect sense binding'),
            ('guidanceReadAsPhysicalBelow', 'AssertionError'),
            ('perUnitConfusedWithTotal', 'Incorrect semantic answer'),
            ('seriousRelationConfusedWithDeath', 'Incorrect semantic answer'),
        ]
        for mode, message in cases:
            changed = copy.deepcopy(self.grammar)
            sentences = {s['id']: s for s in changed['sentences']}
            if mode == 'expectationBorrowsAnswer':
                next(s for s in sentences['sgn2j002a']['segments'] if s['text'] == '応')['itemID'] = 'vn5051'
            elif mode == 'tableBorrowsDesk':
                next(s for s in sentences['sgn2j001b']['segments'] if s['text'] == '表')['itemID'] = 'vn6200'
            elif mode == 'physicalPaintingBorrowsNarration':
                next(s for s in sentences['sgn2j003b']['segments'] if s['text'] == '描')['itemID'] = 'vn3p002'
            elif mode == 'guidanceReadAsPhysicalBelow':
                next(s for s in sentences['sgn2j004b']['segments'] if s['text'] == '下')['reading'] = 'した'
            else:
                target = 'egn2j008a' if mode == 'perUnitConfusedWithTotal' else 'egn2j007b'
                q = next(q for q in changed['exercises'] if q['id'] == target)
                q['answerIndex'] = (q['answerIndex'] + 1) % 3
            with self.subTest(mode=mode):
                if message == 'AssertionError':
                    with self.assertRaises(AssertionError):
                        inspect_batches(self.pack, self.words, changed, self.review)
                else:
                    with self.assertRaisesRegex(AssertionError, message):
                        inspect_batches(self.pack, self.words, changed, self.review)

    def test_heldout_text_is_checked_across_old_reading_block_boundaries(self):
        before = json.loads(previous(RESOURCE))
        old_sentences = {s['id']: s for s in before['sentences']}
        left, right = next((plain(old_sentences[a]), plain(old_sentences[b]))
                           for r in before['readings'] if r.get('purpose') == 'assessment'
                           for a, b in zip(r['sentenceIDs'], r['sentenceIDs'][1:])
                           if min(len(plain(old_sentences[a])), len(plain(old_sentences[b]))) >= 10)
        leaked = left[-10:] + right[:10]
        self.assertEqual(len(leaked), 20)
        changed = copy.deepcopy(self.grammar)
        changed['sentences'][0]['segments'].append(dict(text=leaked, reading=None, itemID=None))
        with self.assertRaisesRegex(AssertionError, 'Heldout fragment reused'):
            inspect_batches(self.pack, self.words, changed, self.review)

    def test_dictionary_selection_keeps_days_sense_and_rejects_flagged_readings(self):
        before = json.loads(previous(RESOURCE))
        self.assertEqual(check_selected_dictionary(self.review, self.words, before), 6)
        changed = copy.deepcopy(self.review)
        changed['selectedDictionaryEntries'][2]['selectedSenses'] = [1]
        with self.assertRaisesRegex(AssertionError, 'Selected dictionary sense'):
            check_selected_dictionary(changed, self.words, before)
        changed = copy.deepcopy(self.review)
        changed['selectedDictionaryEntries'][0]['dictionaryEntry']['readings'][0]['information'] = ['obsolete']
        with self.assertRaises(AssertionError):
            check_selected_dictionary(changed, self.words, before)

    def test_full_readings_use_context_words_and_scaffolded_functional_parts(self):
        proof = inspect_readings(self.pack, self.words, self.grammar, self.readings, self.review)
        self.assertEqual((proof['readings'], proof['blocks'], proof['questions']), (10, 60, 20))
        self.assertEqual((proof['oldHeldoutLeaks'], proof['newAssessmentTrainingLeaks']), (0, 0))
        self.assertEqual(proof['annotatedLexicalOccurrences'], 1384)
        self.assertEqual(proof['nonlexicalAnnotations'], 24)
        self.assertTrue(all(500 <= n <= 650 for n in proof['characters'].values()))

    def test_readings_reject_wrong_senses_quantity_answers_evidence_and_hidden_unknown_words(self):
        for mode, message in [
            ('recordingBorrowsStop', 'Incorrect reading sense binding'),
            ('paintingBorrowsNarration', 'Incorrect reading sense binding'),
            ('perSheetConfusedWithPerPerson', 'Incorrect reading answer'),
            ('answerPointsAtUnrelatedBlock', 'Incorrect answer evidence'),
            ('unknownRemovedFromReadiness', 'Missing reading word target'),
        ]:
            changed = copy.deepcopy(self.readings)
            sentences = {s['id']: s for s in changed['sentences']}
            if mode == 'recordingBorrowsStop':
                next(s for s in sentences['rn2903sa']['segments'] if s['text'] == '録')['itemID'] = 'vn4o005'
            elif mode == 'paintingBorrowsNarration':
                next(s for s in sentences['rn2910sa']['segments'] if s['text'] == '描')['itemID'] = 'vn3p002'
            elif mode == 'perSheetConfusedWithPerPerson':
                q = next(r for r in changed['readings'] if r['id'] == 'rn2910')['questions'][0]
                q['answerIndex'] = (q['answerIndex'] + 1) % 3
            elif mode == 'answerPointsAtUnrelatedBlock':
                q = next(r for r in changed['readings'] if r['id'] == 'rn2908')['questions'][1]
                q['evidenceSentenceIDs'] = ['rn2908sa']
            else:
                r = changed['readings'][0]
                r['vocabulary'][0]['itemID'] = None
                r['paragraphs'][0]['vocabulary'][0]['itemID'] = None
            with self.subTest(mode=mode), self.assertRaisesRegex(AssertionError, message):
                inspect_readings(self.pack, self.words, self.grammar, changed, self.review)

    def test_new_assessment_cannot_copy_practice_boundary_or_grammar_example(self):
        sentences = {s['id']: s for s in self.readings['sentences']}
        pieces = [
            plain(sentences['rn2901sa'])[-10:] + plain(sentences['rn2901sb'])[:10],
            plain(self.grammar['sentences'][0])[:20],
        ]
        for leaked in pieces:
            self.assertEqual(len(leaked), 20)
            changed = copy.deepcopy(self.readings)
            target = next(s for s in changed['sentences'] if s['id'] == 'rn2909sa')
            target['segments'].append(dict(text=leaked, reading=None, itemID=None))
            with self.subTest(leaked=leaked), self.assertRaisesRegex(AssertionError, 'New assessment overlaps training'):
                inspect_readings(self.pack, self.words, self.grammar, changed, self.review)


if __name__ == '__main__':
    unittest.main()
