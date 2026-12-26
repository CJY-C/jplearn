import copy
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts'))
import check_n2_roles as roles
from audit_curriculum import audit


class RolesChapterTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.g, cls.r = [json.loads((ROOT / 'content/batches' / e['batch']).read_bytes())
                        for e in roles.ENTRIES]
        cls.old = json.loads(roles.previous(roles.RESOURCE))

    def test_grammar_and_reading_goals_without_invented_reference_patterns(self):
        result = roles.check_prior_changes()
        self.assertEqual((result['previousAssessments'], result['assessments']), (94, 2))
        pack = json.loads(roles.expected()[0])
        for key in ['items', 'sentences', 'lessons', 'exercises', 'readings', 'references']:
            self.assertEqual(pack[key][:len(self.old[key])], self.old[key])
        report = audit(pack, json.loads(roles.previous('content/syllabus.json')),
                       json.loads(roles.previous('content/reference/openjlpt-grammar.json')))
        self.assertFalse(report['errors'] or report['wordContextGaps'])
        n2 = report['stages'][-1]
        self.assertEqual(n2['actual'], dict(words=1054, knowledgePoints=140, readings=140,
                                            assessments=32, lessons=337))
        self.assertEqual(n2['grammarPatterns'], dict(covered=123, required=123, missing=[]))
        self.assertEqual(n2['deficits'], dict(words=1446))
        self.assertFalse(report['complete'])

    def test_unmapped_skills_need_a_separate_reference(self):
        pack = dict(self.old, references=self.old['references'] + [roles.REFERENCE])
        source = roles.GRAMMAR.read_text()
        b = next(line for line in source.splitlines() if line.startswith('B\t'))
        with TemporaryDirectory() as folder:
            path = Path(folder) / 'test.tsv'
            for replacement in ('', b.replace('tufskeigo', 'projectopen'), b.replace('tufskeigo', 'openjlpt')):
                path.write_text(source.replace(b, replacement))
                with self.assertRaisesRegex(AssertionError, 'independent reference'):
                    roles.compile_grammar(path, pack)
            path.write_text(source.replace('\t-\n', '\t-,other\n', 1))
            with self.assertRaisesRegex(AssertionError, 'invalid pattern'):
                roles.compile_grammar(path, pack)

    def test_same_spelling_does_not_allow_wrong_sense(self):
        r = copy.deepcopy(self.r)
        row = next(s for s in r['sentences'] if s['id'] == 'rn2n001se')
        part = next(p for p in row['segments'] if p['text'] == '行')
        part.update(reading='い', itemID='v0030')
        with self.assertRaisesRegex(AssertionError, 'Wrong reading or sense'):
            roles.verify_links(self.g, r, self.old)

    def test_reject_future_material_and_inadequate_evidence(self):
        g = copy.deepcopy(self.g)
        g['items'][0]['prerequisiteIDs'].append('gn2m012')
        with self.assertRaises(AssertionError):
            roles.verify_links(g, self.r, self.old)
        for change in ('future', 'assessment', 'evidence'):
            r = copy.deepcopy(self.r)
            if change == 'future':
                r['readings'][0]['grammarIDs'].append('gn2m012')
            elif change == 'assessment':
                r['readings'][-1]['purpose'] = 'practice'
            else:
                r['readings'][-1]['questions'][0]['evidenceSentenceIDs'] = ['rn2n009sa'] * 2
            with self.assertRaises(AssertionError):
                roles.verify_links(self.g, r, self.old)

    def test_assessment_cannot_be_taught_even_across_a_paragraph_break(self):
        r = self.r
        blocks = [roles.text(s) for s in r['sentences'] if s['id'] in r['readings'][-1]['sentenceIDs']]
        fragment = blocks[1][-10:] + blocks[2][:10]
        g = copy.deepcopy(self.g)
        g['sentences'][0]['segments'].append(dict(text=fragment, reading=None, itemID=None))
        g['exercises'][0]['evidence'] += fragment
        with self.assertRaisesRegex(AssertionError, 'Assessment leaked'):
            roles.verify_links(g, r, self.old)
