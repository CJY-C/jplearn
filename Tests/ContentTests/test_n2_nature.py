import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts'))
from audit_curriculum import audit
from build_content import make_pack
from check_n2_nature import IDS, REVIEW, REFERENCES, check_sources, check_prior_changes, source_path, FILES, source_review, handoff_data
from check_n2_restriction import check_prior_changes as check_restriction
from check_integration_bridge import check_prior_changes as check_integration
from compile_words import compile_manuscript


class NatureVocabularyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pack = make_pack()
        cls.items = {i['id']: i for i in cls.pack['items']}
        cls.facts = {f['text']: f for f in json.loads((ROOT / REVIEW).read_text())['wordEntries']}

    def test_all_main_terms_and_real_prerequisites_are_registered_without_extra_alias_credit(self):
        proof = check_sources()
        self.assertEqual((proof['newRoots'], proof['N2Roots'], proof['N3PrerequisiteRoots'], proof['newSenses']), (133, 128, 5, 0))
        self.assertEqual((proof['wordContexts'], proof['exercises'], proof['lessons']), (266, 133, 28))
        self.assertEqual((proof['annotatedOccurrences'], proof['unknownOccurrences'], proof['criticalSenseBindings']), (1888, 0, 13))
        self.assertEqual((proof['oldSourcesChecked'], proof['oldHeldoutReadingsChecked'], proof['oldHeldoutLeaks']), (123, 83, 0))
        self.assertTrue(proof['acrossBlockBoundaries'])
        self.assertEqual(proof['independentLanguageReviews'], 0)
        self.assertFalse(proof['nativeIOSCompiled'])
        self.assertEqual(len({self.items[i]['jmdictEntryID'] for i in IDS}), 133)
        self.assertTrue(all(not self.items[i].get('lexemeID') and not self.items[i].get('readingOwnerID') for i in IDS))
        self.assertNotIn('遭う', self.facts)
        self.assertNotIn('生長', self.facts)

    def test_selected_senses_and_exact_written_forms_limit_accepted_readings(self):
        for name in ['圧縮', '蒸発', '熱する', '果実', '銅', '粒', '電波', '発電', '蒔く', '編む']:
            self.assertEqual(self.facts[name]['senseOrdinals'], [1], name)
        for name in ['実る', '貝', '寿命', '牧場']:
            self.assertEqual(self.facts[name]['senseOrdinals'], [1, 2], name)
        for name in ['三日月', '粒', '電波', 'プラスチック', 'ビニール']:
            self.assertEqual(self.facts[name]['acceptedReadings'], [], name)
        self.assertEqual(self.facts['三日月']['primaryReading'], 'みかづき')
        self.assertEqual(self.facts['銅']['acceptedReadings'], ['あか', 'あかがね'])
        self.assertEqual(self.facts['工程']['referenceFacts'], [])
        self.assertIn('Unlisted', self.facts['工程']['levelDecision'])

    def test_scientific_usage_notes_point_to_checked_definitions_without_copied_examples(self):
        refs = json.loads((ROOT / REFERENCES).read_text())
        self.assertFalse(refs['bundledFullTexts'])
        self.assertFalse(refs['copiedSourceExamples'])
        self.assertEqual(len(refs['references']), 5)
        for name, source in [('水蒸気', 'jmanaturevapor'), ('湯気', 'jmanaturevapor'),
                             ('電力', 'tepconaturepower'), ('電流', 'tepconaturepower'),
                             ('コンクリート', 'jcaconcretematerials'), ('セメント', 'jcacementmaterials'),
                             ('体積', 'benessenaturevolume'), ('容積', 'benessenaturevolume')]:
            word = self.items[self.facts[name]['itemID']]
            self.assertIn(source, word['sourceIDs'])
            self.assertTrue(any(c['sourceID'] == source and c['status'] == 'sourceChecked' for c in word['citations']))
        self.assertIn('小水滴', self.items['vn2n075']['explanation'])
        self.assertIn('Wh', self.items['vn2n119']['explanation'])
        self.assertIn('月牙', self.items['vn2n062']['meaning'])

    def test_reconstruction_rejects_old_history_drift_and_new_sense_or_answer_changes(self):
        self.assertTrue(check_prior_changes(self.pack)['allOldCollectionsPreserved'])
        for mode in ['oldTranslation', 'newAnswer', 'copperIdentity', 'sunlightSense']:
            changed = copy.deepcopy(self.pack)
            if mode == 'oldTranslation':
                changed['sentences'][0]['translation'] = 'Unexpected historical edit'
            elif mode == 'newAnswer':
                q = next(e for e in changed['exercises'] if e['targetID'] == 'vn2n095')
                q['answerIndex'] = (q['answerIndex'] + 1) % 3
            elif mode == 'copperIdentity':
                next(w for w in changed['items'] if w['id'] == 'vn2n095')['lexemeID'] = 'vn5320'
            else:
                sentence = next(s for s in changed['sentences'] if s['id'] == 'svn2n077b')
                next(t for t in sentence['segments'] if t['text'] == '射')['itemID'] = 'vn5423'
            with self.subTest(mode=mode), self.assertRaises(AssertionError):
                check_prior_changes(changed)

    def test_earlier_chapter_checks_verify_live_nature_content_before_their_checkpoint(self):
        self.assertTrue(check_restriction(self.pack)['subsequentNatureVocabularyVerified'])
        changed = copy.deepcopy(self.pack)
        next(s for s in changed['sentences'] if s['id'] == 'svn2n128a')['translation'] = 'Hidden new drift'
        for check in [check_restriction, check_integration]:
            with self.subTest(check=check.__module__), self.assertRaises(AssertionError):
                check(changed)

    def test_additional_citations_reject_unknown_sources_duplicate_links_and_orphan_words(self):
        original = source_path(FILES[2]).read_text()
        for record, error in [('B\tvn2n001\tmissing-source\tUnverified locator\n', ValueError),
                              ('B\tvn2n075\tjmanaturevapor\tRepeated source\n', ValueError),
                              ('B\tmissing-word\tjmanaturevapor\tOrphan locator\n', AssertionError)]:
            with self.subTest(record=record), tempfile.TemporaryDirectory() as folder:
                path = Path(folder) / 'invalid.tsv'
                path.write_text(original + record)
                with self.assertRaises(error):
                    compile_manuscript(path, self.pack)

    def test_full_original_requirements_remain_unmet_without_lowering_the_n2_scope(self):
        result = audit(source_review()[0], json.loads(handoff_data('content/syllabus.json')),
                       json.loads((ROOT / 'content/reference/openjlpt-grammar.json').read_text()))
        n2 = result['stages'][-1]
        self.assertEqual(result['stages'][2]['actual']['words'], 1706)
        self.assertEqual(n2['required'], dict(words=2500, knowledgePoints=140, readings=140, lessons=100, assessments=28))
        self.assertEqual(n2['actual'], dict(words=740, knowledgePoints=84, readings=81, lessons=216, assessments=19))
        self.assertEqual((n2['grammarPatterns']['covered'], n2['grammarPatterns']['required']), (79, 123))
        self.assertFalse(result['complete'])
        self.assertFalse(result['errors'])
