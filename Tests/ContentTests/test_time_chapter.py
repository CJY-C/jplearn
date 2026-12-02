import copy
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts'))
from audit_curriculum import audit
from build_content import make_pack
from check_n2_time import IDS, READING_IDS, SNAPSHOT, check_sources, check_prior_changes, source_review, handoff_data
from check_narration_bridge import check_prior_changes as check_narration_history
from compile_course import vocabulary_snapshots
from word_links import resolve_word, word_lookup


class TimeChapterTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pack = make_pack()

    def test_sources_reuse_the_existing_root_and_keep_distinct_function_evidence(self):
        proof = check_sources()
        self.assertTrue(proof['registered'])
        self.assertEqual((proof['wordTargets'], proof['newWordRoots'], proof['newN2Roots'],
                          proof['additionalWordSenses'], proof['wordContexts']), (21, 20, 14, 1, 42))
        self.assertEqual((proof['grammarFunctions'], proof['grammarContexts'], proof['referencePatterns']), (12, 72, 13))
        self.assertEqual((proof['practiceReadings'], proof['assessments'], proof['readingQuestions']), (8, 2, 22))
        self.assertEqual((proof['previousAuthoringFilesChecked'], proof['oldHeldoutReadingsChecked'],
                          proof['sharedHeldoutFragments']), (110, 75, 0))
        self.assertEqual(proof['independentLanguageReviews'], 0)
        self.assertFalse(proof['nativeIOSCompiled'])
        items = {w['id']: w for w in self.pack['items']}
        self.assertEqual(items['vn2k001']['lexemeID'], 'vn3k065')
        self.assertEqual(items['vn2k001']['readingOwnerID'], 'vn3k065')
        self.assertNotEqual(items['vn2k001']['meaning'], items['vn3k065']['meaning'])
        mappings = json.loads((ROOT / 'content/syllabus.json').read_text())['grammarCoverage']
        self.assertEqual(mappings['N2:shidai']['itemIDs'], ['gn2f004'])
        self.assertEqual(mappings['N2:shidai-da-shidai-de']['itemIDs'], ['gn2f006'])
        self.assertEqual(mappings['N2:sai-ni']['itemIDs'], mappings['N2:ni-saishite']['itemIDs'])

    def test_source_vocabulary_snapshot_preserves_old_sense_without_weakening_the_resolver(self):
        pack = source_review()[0]
        manifest = json.loads(handoff_data('content/manuscripts.json'))
        self.assertEqual(manifest['vocabularySnapshots'], [SNAPSHOT])
        records = manifest['entries']
        declared = {}
        for record in records:
            declared[record['source']] = {line.split('\t')[1]
                for line in (ROOT / 'content/authoring' / record['source']).read_text().splitlines()
                if line.startswith('W\t')}
        all_declared = set().union(*declared.values())
        static = {w['id'] for w in pack['items'] if w['kind'] == 'word'} - all_declared
        contexts = vocabulary_snapshots(records, manifest, static, declared)
        self.assertEqual(len(contexts), 110)
        allowed = contexts['n3-condition-prerequisites.tsv']
        self.assertIn('vn3k065', allowed)
        self.assertNotIn('vn2k001', allowed)
        self.assertNotIn('n2-time-reading-words.tsv', contexts)
        with self.assertRaisesRegex(ValueError, 'Ambiguous word reference'):
            resolve_word(word_lookup(pack['items']), 'そろい', 'そろい', 'そろう')
        historical = [w for w in pack['items'] if w['kind'] != 'word' or w['id'] in allowed]
        self.assertEqual(resolve_word(word_lookup(historical), 'そろい', 'そろい', 'そろう')['id'], 'vn3k065')
        self.assertEqual(resolve_word(word_lookup(pack['items']), 'そろい', 'そろい', '@vn2k001')['id'], 'vn2k001')

    def test_invalid_snapshot_boundaries_cannot_silently_change_the_reviewed_context(self):
        records = [dict(kind=kind, source=name) for kind, name in [
            ('word', 'old.tsv'), ('reading', 'old-reading.tsv'),
            ('word', 'new.tsv'), ('reading', 'new-reading.tsv')]]
        snapshots = [
            [dict(throughSource='old-reading.tsv', wordSourcesThrough='new.tsv')],
            [dict(throughSource='old-reading.tsv', wordSourcesThrough='old-reading.tsv')],
            [dict(throughSource='missing.tsv', wordSourcesThrough='old.tsv')],
            [dict(throughSource='new.tsv', wordSourcesThrough='new.tsv'),
             dict(throughSource='old-reading.tsv', wordSourcesThrough='old.tsv')],
        ]
        for boundaries in snapshots:
            with self.subTest(boundaries=boundaries), self.assertRaises(AssertionError):
                vocabulary_snapshots(records, dict(vocabularySnapshots=boundaries),
                                     {'static'}, {'old.tsv': {'old'}, 'new.tsv': {'new'}})

    def test_exact_reconstruction_and_earlier_check_both_reject_new_or_historical_drift(self):
        self.assertTrue(check_prior_changes(self.pack)['allOldCollectionsPreserved'])
        self.assertTrue(check_narration_history(self.pack)['subsequentTimeChapterVerified'])
        for mutation in ['oldTranslation', 'newAnswer', 'wrongMeaning', 'inflatedRoot']:
            changed = copy.deepcopy(self.pack)
            if mutation == 'oldTranslation':
                changed['sentences'][0]['translation'] = 'Unreviewed historical change'
            elif mutation == 'newAnswer':
                question = next(r for r in changed['readings'] if r['id'] == 'rn2510')['questions'][0]
                question['answerIndex'] = (question['answerIndex'] + 1) % len(question['choices'])
            elif mutation == 'wrongMeaning':
                sentence = next(s for s in changed['sentences'] if s['id'] == 'rn2502sc')
                next(s for s in sentence['segments'] if s['itemID'] == 'vn2k001')['itemID'] = 'vn3k065'
            else:
                next(w for w in changed['items'] if w['id'] == 'vn2k001').pop('lexemeID')
            with self.subTest(mutation=mutation), self.assertRaises(AssertionError):
                check_prior_changes(changed)
            with self.subTest(earlier=mutation), self.assertRaises(AssertionError):
                check_narration_history(changed)

    def test_assessments_are_unexposed_and_full_n2_requirements_are_not_reduced(self):
        readings = {r['id']: r for r in self.pack['readings']}
        heldout = {sid for rid in READING_IDS[-2:] for sid in readings[rid]['sentenceIDs']}
        self.assertEqual(len(heldout), 12)
        self.assertTrue(all(not heldout.intersection(i.get('exampleSentenceIDs', [])) for i in self.pack['items']))
        self.assertTrue(all(e['sentenceID'] not in heldout for e in self.pack['exercises']))
        self.assertTrue(all(l.get('readingID') not in READING_IDS[-2:] and
                            not heldout.intersection(l['sentenceIDs']) for l in self.pack['lessons']))
        self.assertTrue(all(readings[l['readingID']]['purpose'] == 'practice'
                            for l in self.pack['lessons'] if set(l['itemIDs']) & set(IDS)))
        result = audit(source_review()[0], json.loads(handoff_data('content/syllabus.json')),
                       json.loads((ROOT / 'content/reference/openjlpt-grammar.json').read_text()))
        n2 = result['stages'][-1]
        self.assertEqual(n2['required'], dict(words=2500, knowledgePoints=140, readings=140, lessons=100, assessments=28))
        self.assertEqual(n2['actual'], dict(words=561, knowledgePoints=72, readings=59, lessons=170, assessments=13))
        self.assertEqual((n2['grammarPatterns']['covered'], n2['grammarPatterns']['required']), (66, 123))
        self.assertEqual([(b['actual'], b['required']) for b in result['readingBridges']], [(3, 3)] * 2 + [(0, 3)] * 4)
        self.assertFalse(result['complete'])
        self.assertFalse(result['errors'])
