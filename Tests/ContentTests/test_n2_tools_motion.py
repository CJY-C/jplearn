import copy
import json
from pathlib import Path
import sys
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts'))
from check_n2_tools_motion import (
    RESOURCE, check_prior_changes, check_sources, check_selected_dictionary,
    check_context_isolation, expected_manifest, expected_workflow, inspect_batch,
    plain, previous, read_review, source_review,
)
from check_n2_basis_response import check_prior_changes as check_basis
from check_n2_social_settings import check_prior_changes as check_social
from check_runtime_integration import check_prior_changes as check_runtime


class ToolsMotionVocabularyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.index, cls.batch, _ = source_review()
        cls.before = json.loads(previous(RESOURCE))
        cls.review = read_review()

    def test_distinct_families_contexts_and_shared_pants_reading_are_accounted_separately(self):
        proof = check_sources()
        self.assertTrue(proof['registered'])
        self.assertEqual((proof['newN2Roots'], proof['newMeaningTargets'], proof['additionalSenses']), (75, 76, 1))
        self.assertEqual((proof['contexts'], proof['exercises'], proof['lessons']), (152, 76, 15))
        self.assertEqual((proof['annotatedOccurrences'], proof['nonlexicalAnnotations']), (901, 9))
        self.assertEqual((proof['oldHeldoutReadingsProtected'], proof['oldHeldoutLeaks']), (89, 0))
        self.assertEqual(proof['unknownOccurrences'], 0)
        self.assertEqual(proof['independentLanguageReviews'], 0)
        self.assertFalse(proof['nativeIOSCompiled'])

    def test_dictionary_reading_selection_keeps_gikun_but_not_obsolete_or_wrong_sense_facts(self):
        self.assertEqual(check_selected_dictionary(self.review, self.batch, self.before), 75)
        for mode in ['obsoletePrimary', 'differentPantsSense', 'unreviewedReadingRecord', 'lostReadingOwner']:
            changed = copy.deepcopy(self.review)
            words = copy.deepcopy(self.batch)
            if mode == 'obsoletePrimary':
                grey = next(f for f in changed['wordEntries'] if f['itemID'] == 'vn2s008')
                grey['primaryReading'] = 'かいしょく'
            elif mode == 'differentPantsSense':
                next(f for f in changed['wordEntries'] if f['itemID'] == 'vn2s076')['senseOrdinals'] = [1]
            elif mode == 'unreviewedReadingRecord':
                entry = changed['dictionaryEntries']['1552390']
                entry['readings'][0]['information'] = ['out-dated or obsolete kana usage']
            else:
                next(w for w in words['items'] if w['id'] == 'vn2s076').pop('readingOwnerID')
            with self.subTest(mode=mode), self.assertRaises(AssertionError):
                check_selected_dictionary(changed, words, self.before)

    def test_unrelated_sense_and_homophone_bindings_are_rejected(self):
        cases = [('svn2s026a', '引', 'vn5224'), ('svn2s030a', '引', 'vn5s001'),
                 ('svn2s028a', '描', 'vn3p002'), ('svn2s028b', '流', 'vn3g055'),
                 ('svn2s039a', '当', 'vn3l123'), ('svn2s010b', 'パンツ', 'vn2s076'),
                 ('svn2s046a', '溜まる', 'vn2s047'), ('svn2s056a', '焚く', 'vn4820')]
        for sid, surface, wrong in cases:
            changed = copy.deepcopy(self.batch)
            sentence = next(s for s in changed['sentences'] if s['id'] == sid)
            next(s for s in sentence['segments'] if s['text'] == surface)['itemID'] = wrong
            with self.subTest(sentence=sid), self.assertRaisesRegex(AssertionError, 'Incorrect semantic binding'):
                inspect_batch(self.before, changed, self.review)

    def test_meaning_answers_and_pre_answer_reading_cues_are_not_interchangeable(self):
        changed = copy.deepcopy(self.batch)
        question = next(q for q in changed['exercises'] if q['targetID'] == 'vn2s076')
        question['answerIndex'] = (question['answerIndex'] + 1) % 3
        with self.assertRaisesRegex(AssertionError, 'Incorrect word answer'):
            inspect_batch(self.before, changed, self.review)
        changed = copy.deepcopy(self.batch)
        next(w for w in changed['items'] if w['id'] == 'vn2s071')['readingCue'] = '整词读さすが'
        with self.assertRaisesRegex(AssertionError, 'Pre-answer cue gives reading'):
            check_selected_dictionary(self.review, changed, self.before)

    def test_old_assessment_protection_includes_fragments_across_block_boundaries(self):
        old_sentences = {s['id']: s for s in self.before['sentences']}
        left, right = next((plain(old_sentences[a]), plain(old_sentences[b]))
                           for r in self.before['readings'] if r.get('purpose') == 'assessment'
                           for a, b in zip(r['sentenceIDs'], r['sentenceIDs'][1:])
                           if min(len(plain(old_sentences[a])), len(plain(old_sentences[b]))) >= 10)
        changed = copy.deepcopy(self.batch['sentences'])
        changed[0]['segments'].append(dict(text=left[-10:] + right[:10], reading=None, itemID=None))
        with self.assertRaisesRegex(AssertionError, 'Heldout fragment reused'):
            check_context_isolation(self.before, changed)

    def test_older_entrypoints_check_live_new_words_before_using_their_historical_snapshot(self):
        self.assertTrue(check_basis()['allOldCollectionsPreserved'])
        pack = json.loads((ROOT / RESOURCE).read_text())
        for mode in ['newReading', 'borrowedPantsMeaning']:
            changed = copy.deepcopy(pack)
            if mode == 'newReading':
                next(w for w in changed['items'] if w['id'] == 'vn2s008')['reading'] = 'かいしょく'
            else:
                s = next(s for s in changed['sentences'] if s['id'] == 'svn2s076b')
                next(p for p in s['segments'] if p['itemID'] == 'vn2s076')['itemID'] = 'vn2s010'
            encoded = json.dumps(changed, ensure_ascii=False).encode()
            for gate in [check_prior_changes, check_basis, check_social, check_runtime]:
                with self.subTest(mode=mode, gate=gate.__module__), self.assertRaises(AssertionError):
                    gate(resource=encoded)
        # A frozen handover must never conceal the actual current catalog.
        read = Path.read_bytes
        catalog = ROOT / 'content/catalog.json'
        with mock.patch.object(Path, 'read_bytes', lambda p: b'{"references": []}' if p == catalog else read(p)):
            with self.assertRaises(AssertionError):
                check_basis()

    def test_integer_derivation_snapshot_and_manual_workflow_keep_their_boundaries(self):
        self.assertEqual(expected_manifest()['vocabularySnapshots'][-1], dict(
            throughSource='n2-basis-response-readings.tsv', wordSourcesThrough='n3-basis-response-prerequisites.tsv'))
        self.assertEqual(self.review['numericScope']['newIntegerCards'], 0)
        self.assertFalse(self.review['numericScope']['newDerivedMasteryEvents'])
        self.assertEqual({e['taughtBy'] for e in self.review['nonlexicalAnnotations']}, {'rulenum', 'gn419'})
        workflow = expected_workflow()
        self.assertIn(b'on:\n  workflow_dispatch:', workflow)
        for event in ['push', 'pull_request', 'schedule']:
            self.assertNotIn(('\n  ' + event + ':').encode(), workflow)
        command = b'          python3 scripts/check_n2_tools_motion.py\n'
        self.assertEqual(workflow.count(command), 1)
        with self.assertRaises(AssertionError):
            check_runtime(workflow=workflow.replace(command, b''))


if __name__ == '__main__':
    unittest.main()
