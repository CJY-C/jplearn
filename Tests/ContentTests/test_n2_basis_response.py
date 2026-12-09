import copy
import json
from pathlib import Path
import sys
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts'))
from check_n2_basis_response import (
    RESOURCE, check_sources, check_prior_changes, expected_workflow, check_selected_dictionary, compile_chapter, compile_reading_chapter,
    inspect_batches, inspect_readings, plain, previous, read_review,
)
from check_n2_social_settings import check_prior_changes as check_social
from check_runtime_integration import check_prior_changes as check_runtime


class BasisResponseChapterTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pack, cls.words, cls.grammar, _ = compile_chapter()
        cls.readings = compile_reading_chapter(cls.pack, cls.grammar)
        cls.review = read_review()

    def test_registered_chapter_preserves_old_course_and_does_not_pad_n2_word_credit(self):
        proof = check_sources()
        self.assertTrue(proof['registered'])
        self.assertEqual((proof['newGrammar'], proof['grammarContexts']), (9, 54))
        self.assertEqual((proof['newN3Roots'], proof['prerequisiteContexts']), (6, 12))
        self.assertEqual((proof['grammarFunctionCredit'], proof['newN2WordRootCredit'], proof['referencePatternCredit']), (9, 0, 8))
        self.assertEqual(proof['oldContentFilesPreserved'], 413)
        self.assertEqual(proof['oldHeldoutLeaks'], 0)
        self.assertEqual((proof['readingProof']['practice'], proof['readingProof']['assessments']), (8, 2))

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
        changed = copy.deepcopy(self.readings)
        target = next(s for s in changed['sentences'] if s['id'] == 'rn2909sa')
        target['segments'].append(dict(text=plain(sentences['rn2910sa'])[:20], reading=None, itemID=None))
        with self.assertRaisesRegex(AssertionError, 'New assessments overlap each other'):
            inspect_readings(self.pack, self.words, self.grammar, changed, self.review)

    def test_old_gates_check_live_reading_and_word_changes_before_using_historical_bytes(self):
        self.assertTrue(check_prior_changes()['allOldCollectionsPreserved'])
        self.assertTrue(check_runtime()['courseUnchanged'])
        actual = json.loads((ROOT / RESOURCE).read_text())
        for mode in ['borrowedRecording', 'assessmentAnswer', 'hiddenUnknown']:
            changed = copy.deepcopy(actual)
            if mode == 'borrowedRecording':
                s = next(s for s in changed['sentences'] if s['id'] == 'rn2903sa')
                next(t for t in s['segments'] if t['text'] == '録')['itemID'] = 'vn4o005'
            elif mode == 'assessmentAnswer':
                q = next(r for r in changed['readings'] if r['id'] == 'rn2910')['questions'][0]
                q['answerIndex'] = (q['answerIndex'] + 1) % 3
            else:
                r = next(r for r in changed['readings'] if r['id'] == 'rn2909')
                r['vocabulary'][0]['itemID'] = None
            encoded = json.dumps(changed, ensure_ascii=False).encode()
            for gate in [check_prior_changes, check_social, check_runtime]:
                with self.subTest(mode=mode, gate=gate.__module__), self.assertRaises(AssertionError):
                    gate(resource=encoded)
        catalog_path = ROOT / 'content/catalog.json'
        read_bytes = Path.read_bytes
        broken = json.loads(read_bytes(catalog_path))
        broken['references'].pop()
        encoded = json.dumps(broken, ensure_ascii=False).encode()
        def altered_catalog(path):
            return encoded if path == catalog_path else read_bytes(path)
        with mock.patch.object(Path, 'read_bytes', new=altered_catalog):
            for gate in [check_prior_changes, check_social, check_runtime]:
                with self.subTest(catalogGate=gate.__module__), self.assertRaisesRegex(
                        AssertionError, 'Historical content changed.*content/catalog.json'):
                    gate()

    def test_manual_workflow_keeps_current_content_and_previous_native_guards(self):
        workflow = expected_workflow()
        self.assertIn(b'on:\n  workflow_dispatch:', workflow)
        for event in ['push', 'pull_request', 'schedule']:
            self.assertNotIn(('\n  ' + event + ':').encode(), workflow)
        for command in [
            b'          python3 scripts/check_n2_basis_response.py\n',
            b'          python3 scripts/check_n2_social_settings.py\n',
            b'          python3 scripts/check_n2_food.py\n',
            b'          python3 scripts/check_ios_test_runs.py preflight build/annotation-smoke.log\n',
        ]:
            self.assertEqual(workflow.count(command), 1)
            with self.subTest(command=command), self.assertRaises(AssertionError):
                check_runtime(workflow=workflow.replace(command, b''))


if __name__ == '__main__':
    unittest.main()
