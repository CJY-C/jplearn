#!/usr/bin/env python3
"""Reconstruct the narrative-perspective bridge from its reviewed manuscript.

Checks authored evidence, explicit word annotations and history preservation.
This is not full NLP segmentation, independent Japanese review, or native testing.
"""
from collections import Counter
from functools import lru_cache
import copy
import hashlib
import json
import re
import subprocess

from build_content import ROOT, validate
from compile_grammar import RUBY
from compile_readings import compile_manuscript
from word_links import resolve_word, word_lookup

BASELINE = 'ac04ebfda000183559a653c3d5a0f9910b65d88b'
BASELINE_SHA256 = 'b82fe46234358e527a84257a2a2dda7a255c271b7114a0ec23210eee341d0f93'
RESOURCE = 'Sources/LearningCore/Resources/foundation.json'
MANUSCRIPT = 'n2-narrative-perspective-readings.tsv'
ENTRY = dict(kind='reading', source=MANUSCRIPT, batch='111-n2-narrative-perspective-readings.json')
REVIEW = 'content/staging/n2-narration-review.json'
REFERENCES = 'content/staging/n2-narration-references.json'
LEDGER = ROOT / 'content/source-checks/n2-narration-bridge.json'
IDS = ['rnbn001', 'rnbn002', 'rnbn003']
COLLECTIONS = ['items', 'sentences', 'exercises', 'lessons', 'readings', 'introModules', 'learningRules']
VERSION_CHANGE = dict(old='0.21.0', new='0.22.0', oldBuild=32, newBuild=33)


def sha(data):
    return hashlib.sha256(data).hexdigest()


@lru_cache(maxsize=None)
def previous(path):
    return subprocess.check_output(['git', 'show', BASELINE + ':' + path], cwd=ROOT)


@lru_cache(maxsize=1)
def handoff_checkpoint():
    path = ROOT / 'content/source-checks/n2-time-chapter.json'
    if not path.exists():
        return None
    from check_n2_time import check_prior_changes as check_time
    ledger = json.loads(path.read_text())
    assert (ledger['baselineCommit'], ledger['baselineRuntimeSHA256']) == (
        '6ff383954f72d4af84aba0a47aa5bea0784a1182',
        'e71c808cf22c9c187711c54fead24a9204954f093404052ca2fe348ebc64353b')
    # A historical snapshot is valid only after the live successor has passed.
    check_time()
    return ledger['baselineCommit']


def handoff_data(path):
    checkpoint = handoff_checkpoint()
    if checkpoint is None:
        return (ROOT / path).read_bytes()
    return subprocess.check_output(['git', 'show', checkpoint + ':' + path], cwd=ROOT)


def source_path():
    authored = ROOT / 'content/authoring' / MANUSCRIPT
    staged = ROOT / 'content/staging' / MANUSCRIPT
    assert authored.exists() != staged.exists(), 'Keep exactly one narrative manuscript'
    return authored if authored.exists() else staged


def text(sentence):
    return ''.join(s['text'] for s in sentence['segments'])


def fragments(value):
    return {value[i:i + 20] for i in range(len(value) - 19)}


@lru_cache(maxsize=1)
def source_review():
    review = json.loads((ROOT / REVIEW).read_text())
    registered = review['registered']
    assert isinstance(registered, bool)
    assert review['baselineCommit'] == BASELINE
    assert review['baselineResourceSHA256'] == BASELINE_SHA256
    assert review['versionChange'] == VERSION_CHANGE
    assert review['independentLanguageReviews'] == 0 and review['nativeIOSCompiled'] is False
    before_bytes = previous(RESOURCE)
    assert sha(before_bytes) == BASELINE_SHA256
    before = json.loads(before_bytes)
    assert before['version'] == VERSION_CHANGE['old']
    manifest = json.loads(previous('content/manuscripts.json'))
    assert len(manifest['entries']) == 109
    assert review['previousAuthoringSHA256'].keys() == {e['source'] for e in manifest['entries']}
    for entry in manifest['entries']:
        path = 'content/authoring/' + entry['source']
        old = previous(path)
        assert sha(old) == review['previousAuthoringSHA256'][entry['source']]
        assert (ROOT / path).read_bytes() == old, (path, 'unreviewed historical source change')
    path = source_path()
    assert path.parent == ROOT / ('content/authoring' if registered else 'content/staging')
    assert sha(path.read_bytes()) == review['manuscriptSHA256'], 'Narration manuscript review is stale'
    assert sha((ROOT / REFERENCES).read_bytes()) == review['referencesSHA256']
    references = json.loads((ROOT / REFERENCES).read_text())
    refs = references['references']
    assert [r['id'] for r in refs] == ['noda2025comprehension', 'fujiwara2019reference']
    assert not {r['id'] for r in refs} & {r['id'] for r in before['references']}
    assert all(r['url'].startswith('https://www.jstage.jst.go.jp/') and
               r['checkedScope'] == r['attribution'] for r in refs)
    assert references['bundledFullTexts'] is False and references['copiedSourceExamples'] is False
    assert references['independentLanguageReviews'] == 0
    assert references['sourceScope'] == review['primarySourceScope']
    facts = {r['id']: r for r in references['sourceScope']}
    assert (facts['noda2025comprehension']['publicationDate'],
            facts['noda2025comprehension']['read']) == ('2025-03-31', 'HTML abstract and metadata only')
    assert (facts['fujiwara2019reference']['publicationDate'],
            facts['fujiwara2019reference']['webPublicationDate'],
            facts['fujiwara2019reference']['notRead']) == ('2019-12-31', '2022-01-01', 'PDF pages3–8')

    index = copy.deepcopy(before)
    index['references'] += refs
    batch = compile_manuscript(path, index)
    assert list(batch) == ['sentences', 'readings']
    assert [r['id'] for r in batch['readings']] == IDS and len(batch['sentences']) == 18
    assert Counter(r['purpose'] for r in batch['readings']) == {'practice': 2, 'assessment': 1}
    lookup = word_lookup(before['items'])
    declared, unknown, bound = {}, [], []
    for line in path.read_text().splitlines():
        row = line.split('\t')
        if row[0] == 'P':
            assert len(row) == 4
            declared.setdefault(row[1], []).append(tuple(row[2:4]))
        elif row[0] == 'S':
            for surface, reading, lemma in RUBY.findall(row[4]):
                if lemma == '?':
                    unknown.append((row[1], surface, reading))
                elif lemma == '-':
                    bound.append([row[1], row[2], surface, reading])
                else:
                    assert resolve_word(lookup, surface, reading, lemma or None), (row[:3], surface)
    assert declared == {'rnbn003': [('直樹', 'なおき'), ('葵', 'あおい')]}
    assert Counter(unknown) == {('rnbn003', '直樹', 'なおき'): 2, ('rnbn003', '葵', 'あおい'): 2}
    assert bound == review['boundGrammarAnnotations'] == []
    sentences = {s['id']: s for s in batch['sentences']}
    items = {i['id']: i for i in before['items']}
    questions = {q['id']: q for r in batch['readings'] for q in r['questions']}
    assert len(questions) == 9 and questions.keys() == review['questionEvidence'].keys()
    assert {r['questionID'] for r in review['narrativeFrameChecks']} == questions.keys()
    assert all(r['decision'] and r['readingID'] in IDS for r in review['narrativeFrameChecks'])
    checks = []
    for passage in batch['readings']:
        assert passage['level'] == 'N2'
        assert len(passage['sentenceIDs']) == 6 and len(passage['paragraphs']) == 2
        assert len(passage['questions']) == 3
        for occurrence in passage['vocabulary']:
            if occurrence['itemID'] is None:
                assert passage['id'] == IDS[-1] and occurrence.get('properName') is True
                assert occurrence['text'] in {'直樹', '葵'}
            else:
                assert items[occurrence['itemID']]['kind'] == 'word'
                assert not occurrence.get('properName', False)
        for question in passage['questions']:
            fact = review['questionEvidence'][question['id']]
            assert fact['answer'] == question['choices'][question['answerIndex']]
            assert fact['ability'] == question['ability']
            assert fact['evidenceSentenceIDs'] == question['evidenceSentenceIDs']
            assert fact['reasoning'] == question['explanation'] and len(fact['rejectedInferences']) == 2
            # Internal block letters are metadata, never labels visible to the learner.
            assert not re.search(r'(?<![A-Za-z])[a-f](?:段|中|明确|才|否定|也|又|承接|转入)',
                                 question['prompt'] + question['explanation'] + ''.join(question['choices']))
            assert fact['anchors']
            for anchor in fact['anchors']:
                assert anchor['sentenceID'] in question['evidenceSentenceIDs']
                assert anchor['text'] in text(sentences[anchor['sentenceID']])
        witnesses = review['grammarWitnesses'][passage['id']]
        assert witnesses.keys() == set(passage['grammarIDs'])
        for gid, witness in witnesses.items():
            assert items[gid]['kind'] == 'grammar'
            assert witness['sentenceID'] in passage['sentenceIDs']
            assert witness['text'] in text(sentences[witness['sentenceID']])
        body = ''.join(text(sentences[sid]) for sid in passage['sentenceIDs'])
        japanese = len(re.findall(r'[一-龯ぁ-ゖァ-ヺ]', body))
        assert japanese >= 350
        checks.append(dict(id=passage['id'], purpose=passage['purpose'], japaneseCharacters=japanese,
                           blocks=6, paragraphs=2, questions=3, occurrences=len(passage['vocabulary']),
                           unknownOccurrences=sum(v['itemID'] is None for v in passage['vocabulary']),
                           properNames=passage.get('properNames', [])))
    assert checks == review['passageChecks']
    assert [(p['japaneseCharacters'], p['occurrences'], p['unknownOccurrences']) for p in checks] == [
        (539, 148, 0), (507, 138, 0), (509, 154, 4)]
    witnesses = review['grammarWitnesses']['rnbn002']
    assert witnesses['gn402'] == dict(sentenceID='rnbn002sb', text='見せてくれる弟')
    assert witnesses['gn403'] == dict(sentenceID='rnbn002sd', text='見てもらいたい')
    assert sum(len(w) for w in review['grammarWitnesses'].values()) == 20
    for decision in review['semanticBindings']:
        assert items[decision['itemID']]['kind'] == 'word' and decision['reason']
        assert all(items[i]['kind'] == 'word' for i in decision['notItemIDs'])
        assert any(seg.get('itemID') == decision['itemID'] for s in sentences.values() for seg in s['segments'])

    new_texts = [text(s) for s in batch['sentences']]
    assert len(set(new_texts)) == 18
    assert not set(new_texts) & {text(s) for s in before['sentences']}
    old_heldout = {sid for r in before['readings'] if r.get('purpose') == 'assessment' for sid in r['sentenceIDs']}
    old_fragments = set().union(*(fragments(text(s)) for s in before['sentences'] if s['id'] in old_heldout))
    assert all(not fragments(t) & old_fragments for t in new_texts), 'Old heldout text exposed'
    heldout = set(batch['readings'][-1]['sentenceIDs'])
    training = set().union(*(fragments(text(s)) for s in before['sentences'] + batch['sentences'] if s['id'] not in heldout))
    assert all(not fragments(text(sentences[sid])) & training for sid in heldout), 'Assessment repeats training'
    expected = copy.deepcopy(index)
    expected['version'] = VERSION_CHANGE['new']
    for key, values in batch.items():
        assert not {r['id'] for r in values} & {r['id'] for r in expected[key]}
        expected[key] += values
    assert not any(heldout.intersection(i.get('exampleSentenceIDs', [])) for i in expected['items'])
    assert all(e['sentenceID'] not in heldout for e in expected['exercises'])
    assert all(l.get('readingID') not in IDS and not heldout.intersection(l['sentenceIDs']) for l in expected['lessons'])
    validate(expected)

    catalog = json.loads(previous('content/catalog.json'))
    catalog['references'] += refs
    catalog['version'] = VERSION_CHANGE['new']
    syllabus = json.loads(previous('content/syllabus.json'))
    bridge = next(b for b in syllabus['readingBridges'] if b['id'] == 'narration')
    assert bridge['minimumReadings'] == 3 and bridge['readingIDs'] == []
    bridge['readingIDs'] = IDS
    expected_manifest = dict(manifest, entries=manifest['entries'] + [ENTRY])
    for name, meta in [('catalog.json', catalog), ('syllabus.json', syllabus), ('manuscripts.json', expected_manifest)]:
        actual = handoff_data('content/' + name)
        if registered:
            assert json.loads(actual) == meta, (name, 'unexpected registered metadata change')
        else:
            assert actual == previous('content/' + name), (name, 'draft changed registered metadata')
    config = previous('Version.xcconfig')
    next_config = config.decode().replace('MARKETING_VERSION = 0.21.0', 'MARKETING_VERSION = 0.22.0').replace(
        'CURRENT_PROJECT_VERSION = 32', 'CURRENT_PROJECT_VERSION = 33').encode()
    assert next_config != config
    assert handoff_data('Version.xcconfig') == (next_config if registered else config)
    actual = handoff_data(RESOURCE)
    if registered:
        assert json.loads(actual) == expected, 'Narration or historical resource differs from reconstruction'
    else:
        assert actual == before_bytes, 'Draft changed runtime resource'
    summary = dict(registered=registered, readings=3, practiceReadings=2, assessments=1, questions=9,
                   grammarWitnesses=20, newRoots=0, newGrammarCards=0, oldSourcesChecked=109,
                   annotatedOccurrences=440, unknownNameOccurrences=4, oldHeldoutLeaks=0,
                   versionChange=VERSION_CHANGE, passageChecks=checks,
                   independentLanguageReviews=0, nativeIOSCompiled=False,
                   scope='Explicit authored annotations and evidence; not full segmentation or independent review')
    return expected, batch, summary


def check_sources():
    return source_review()[2]


def check_prior_changes(current=None):
    actual = current if current is not None else json.loads((ROOT / RESOURCE).read_text())
    later = None
    if (ROOT / 'content/source-checks/n2-time-chapter.json').exists():
        from check_n2_time import check_prior_changes as check_time
        later = check_time(actual)
        actual = json.loads(handoff_data(RESOURCE))
    expected, batch, summary = source_review()
    assert summary['registered'] is True
    ledger = json.loads(LEDGER.read_text())
    assert (ledger['baselineCommit'], ledger['baselineRuntimeSHA256']) == (BASELINE, BASELINE_SHA256)
    assert actual == expected, 'Narration bridge or historical course differs from reconstruction'
    assert sha(handoff_data(RESOURCE)) == ledger['runtimeSHA256']
    assert ledger['manuscripts'] == [MANUSCRIPT] and ledger['manifestAdditions'] == [ENTRY]
    assert ledger['versionChange'] == VERSION_CHANGE
    assert ledger['newSourceSHA256'] == {MANUSCRIPT: sha(source_path().read_bytes())}
    assert ledger['reviewSHA256'] == {name: sha((ROOT / name).read_bytes()) for name in [REVIEW, REFERENCES]}
    review = json.loads((ROOT / REVIEW).read_text())
    assert ledger['oldSourceInputSHA256'] == review['previousAuthoringSHA256']
    assert ledger['newIDs'] == {key: [v['id'] for v in batch.get(key, [])] for key in COLLECTIONS}
    assert json.loads((ROOT / 'content/batches' / ENTRY['batch']).read_text()) == batch
    return dict(baselineCommit=BASELINE, oldSourcesChecked=109, newReadings=3,
                changedOldAssociations=0, allOldCollectionsPreserved=True,
                subsequentTimeChapterVerified=bool(later),
                reviewedTopLevelChanges=['version'])


if __name__ == '__main__':
    result = dict(source=check_sources())
    if result['source']['registered']:
        result['compatibility'] = check_prior_changes()
    print(json.dumps(result, ensure_ascii=False))
