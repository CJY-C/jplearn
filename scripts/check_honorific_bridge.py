#!/usr/bin/env python3
"""Reconstruct the honorific relationship bridge and protect all earlier course records.

Explicit annotations, authored evidence and heldout isolation are checked here.
This is not complete NLP segmentation or independent Japanese language review.
"""
from collections import Counter
from functools import lru_cache
import copy
import hashlib
import io
import json
import re
import subprocess
import tarfile

from build_content import ROOT, validate
from compile_grammar import RUBY
from compile_readings import compile_manuscript
from word_links import resolve_word, word_lookup

BASELINE = '58fd2263c3805df50e13b6c1038006f86933eafd'
BASELINE_SHA256 = 'c8ab91c9e61f3babd54a7a12a7cb0dd186de4166590438bfe707be723347a19f'
RESOURCE = 'Sources/LearningCore/Resources/foundation.json'
MANUSCRIPT = 'n2-honorific-relations-readings.tsv'
ENTRY = dict(kind='reading', source=MANUSCRIPT, batch='118-n2-honorific-relations-readings.json')
REVIEW = 'content/staging/n2-honorific-review.json'
REFERENCES = 'content/staging/n2-honorific-references.json'
LEDGER = ROOT / 'content/source-checks/n2-honorific-bridge.json'
IDS = ['rnbh001', 'rnbh002', 'rnbh003']
COLLECTIONS = ['items', 'sentences', 'exercises', 'lessons', 'readings', 'introModules', 'learningRules']


def sha(data):
    return hashlib.sha256(data).hexdigest()


@lru_cache(maxsize=None)
def previous(path):
    return subprocess.check_output(['git', 'show', BASELINE + ':' + path], cwd=ROOT)


@lru_cache(maxsize=1)
def handoff_checkpoint():
    path = ROOT / 'content/source-checks/n2-argument-bridge.json'
    if not path.exists():
        return None
    from check_argument_bridge import check_prior_changes as check_argument
    ledger = json.loads(path.read_text())
    assert (ledger['baselineCommit'], ledger['baselineRuntimeSHA256']) == (
        '1191d28c7b20ebb852704ccb2e357f97a87547fe',
        '0ec19e9e0a9d4c0fc0a09dc464176c3ea174569fcdd203f321ac92811286a4b5')
    # Validate the live successor before interpreting the earlier stage.
    check_argument()
    return ledger['baselineCommit']


def handoff_data(path):
    checkpoint = handoff_checkpoint()
    if checkpoint is None:
        return (ROOT / path).read_bytes()
    return subprocess.check_output(['git', 'show', checkpoint + ':' + path], cwd=ROOT)


def source_path():
    authored = ROOT / 'content/authoring' / MANUSCRIPT
    staged = ROOT / 'content/staging' / MANUSCRIPT
    assert authored.exists() != staged.exists(), 'Keep exactly one honorific manuscript'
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
    assert (review['independentLanguageReviews'], review['nativeIOSCompiled']) == (0, False)
    before_bytes = previous(RESOURCE)
    assert sha(before_bytes) == BASELINE_SHA256
    before = json.loads(before_bytes)
    assert before['version'] == '0.22.0'
    old_sources = {}
    archive = subprocess.check_output(['git', 'archive', BASELINE, 'content/authoring'], cwd=ROOT)
    with tarfile.open(fileobj=io.BytesIO(archive)) as stream:
        for member in stream.getmembers():
            if not member.isfile():
                continue
            data = stream.extractfile(member).read()
            assert (ROOT / member.name).read_bytes() == data, (member.name, 'Historical source changed')
            old_sources[member.name] = sha(data)
    assert len(old_sources) == review['previousAuthoringFilesChecked'] == 116
    assert sha(json.dumps(old_sources, sort_keys=True).encode()) == review['previousAuthoringIndexSHA256']
    path = source_path()
    assert path.parent == ROOT / ('content/authoring' if registered else 'content/staging')
    assert sha(path.read_bytes()) == review['manuscriptSHA256'], 'Honorific manuscript review is stale'
    assert sha((ROOT / REFERENCES).read_bytes()) == review['referencesSHA256']
    references = json.loads((ROOT / REFERENCES).read_text())
    refs = references['references']
    assert [r['id'] for r in refs] == ['bunka2007keigo', 'bunkakeigobasics']
    assert not {r['id'] for r in refs} & {r['id'] for r in before['references']}
    assert all(r['url'].startswith('https://www.bunka.go.jp/') and
               r['checkedScope'] == r['attribution'] for r in refs)
    assert references['bundledFullTexts'] is False and references['copiedSourceExamples'] is False
    assert references['independentLanguageReviews'] == 0
    assert references['sourceScope'] == review['primarySourceScope']
    assert references['sourceScope'][0]['publicationDate'] == '2007-02-02'

    index = copy.deepcopy(before)
    index['references'] += refs
    batch = compile_manuscript(path, index)
    assert list(batch) == ['sentences', 'readings']
    assert [r['id'] for r in batch['readings']] == IDS and len(batch['sentences']) == 18
    assert [r['purpose'] for r in batch['readings']] == ['practice', 'practice', 'assessment']
    lookup = word_lookup(before['items'])
    unknown, bound = [], []
    for line in path.read_text().splitlines():
        row = line.split('\t')
        if row[0] != 'S':
            continue
        for surface, reading, lemma in RUBY.findall(row[4]):
            if lemma in ['?', '-']:
                (unknown if lemma == '?' else bound).append([row[1], row[2], surface, reading])
            else:
                assert resolve_word(lookup, surface, reading, lemma or None), (row[:3], surface)
    assert unknown == review['unknownAnnotations'] == []
    assert bound == review['boundGrammarAnnotations'] == [
        ['rnbh002', 'b', '時', 'とき'], ['rnbh002', 'e', '時', 'とき'], ['rnbh003', 'a', '時', 'とき']]
    sentences = {s['id']: s for s in batch['sentences']}
    items = {i['id']: i for i in before['items']}
    questions = {q['id']: q for r in batch['readings'] for q in r['questions']}
    assert len(questions) == 9 and questions.keys() == review['questionEvidence'].keys()
    relations = {r['questionID']: r for r in review['relationChecks']}
    assert len(relations) == 9 and relations.keys() == questions.keys()
    for relation in relations.values():
        assert all(relation.get(k) for k in ['speaker', 'addressee', 'actor', 'respectedPerson',
                                            'beneficiary', 'status', 'decision'])
    assert (relations['rnbh002q3']['actor'], relations['rnbh002q3']['beneficiary'],
            relations['rnbh002q3']['object']) == ('妹', '私', '白い紙袋')
    assert (relations['rnbh003q2']['respectedPerson'], relations['rnbh003q2']['listener']) == ('作者', '同僚')
    checks = []
    for passage in batch['readings']:
        assert passage['level'] == 'N2' and not passage.get('properNames')
        assert len(passage['sentenceIDs']) == 6 and len(passage['paragraphs']) == 2
        assert len(passage['questions']) == 3
        for occurrence in passage['vocabulary']:
            assert not occurrence.get('properName', False)
            assert occurrence['itemID'] is not None
            assert items[occurrence['itemID']]['kind'] == 'word'
        for question in passage['questions']:
            fact = review['questionEvidence'][question['id']]
            assert fact['answer'] == question['choices'][question['answerIndex']]
            assert fact['ability'] == question['ability']
            assert fact['evidenceSentenceIDs'] == question['evidenceSentenceIDs']
            assert fact['reasoning'] == question['explanation']
            assert Counter(fact['rejectedInferences']) == Counter(
                c for i, c in enumerate(question['choices']) if i != question['answerIndex'])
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
                           unknownOccurrences=sum(v['itemID'] is None for v in passage['vocabulary'])))
    assert checks == review['passageChecks']
    assert [(p['japaneseCharacters'], p['occurrences'], p['unknownOccurrences']) for p in checks] == [
        (435, 113, 0), (467, 137, 0), (509, 140, 0)]
    assert sum(len(w) for w in review['grammarWitnesses'].values()) == 39
    for decision in review['semanticBindings']:
        assert items[decision['itemID']]['kind'] == 'word' and decision['reason']
        assert all(items[i]['kind'] == 'word' for i in decision['notItemIDs'])
        assert any(seg.get('itemID') == decision['itemID'] for s in sentences.values() for seg in s['segments'])

    new_texts = [text(s) for s in batch['sentences']]
    assert len(set(new_texts)) == 18
    assert not set(new_texts) & {text(s) for s in before['sentences']}
    old_assessments = [r for r in before['readings'] if r.get('purpose') == 'assessment']
    assert len(old_assessments) == 78
    old_sentences = {s['id']: s for s in before['sentences']}

    def bodies(passages, sentence_index):
        return [''.join(text(sentence_index[sid]) for sid in r['sentenceIDs']) for r in passages]

    protected = set().union(*(fragments(t) for t in bodies(old_assessments, old_sentences)))
    assert all(not fragments(t) & protected for t in bodies(batch['readings'], sentences)), 'Old heldout text exposed'
    heldout = set(batch['readings'][-1]['sentenceIDs'])
    training_texts = [text(s) for s in before['sentences']] + bodies(before['readings'], old_sentences)
    training_texts += bodies(batch['readings'][:2], sentences)
    training = set().union(*(fragments(t) for t in training_texts))
    assert not fragments(bodies(batch['readings'][-1:], sentences)[0]) & training, 'Assessment repeats training'
    expected = copy.deepcopy(index)
    for key, values in batch.items():
        assert not {r['id'] for r in values} & {r['id'] for r in expected[key]}
        expected[key] += values
    assert not any(heldout.intersection(i.get('exampleSentenceIDs', [])) for i in expected['items'])
    assert all(e['sentenceID'] not in heldout for e in expected['exercises'])
    assert all(l.get('readingID') not in IDS and not heldout.intersection(l['sentenceIDs']) for l in expected['lessons'])
    validate(expected)

    catalog = json.loads(previous('content/catalog.json'))
    catalog['references'] += refs
    syllabus = json.loads(previous('content/syllabus.json'))
    bridge = next(b for b in syllabus['readingBridges'] if b['id'] == 'honorifics')
    assert bridge['minimumReadings'] == 3 and bridge['readingIDs'] == []
    bridge['readingIDs'] = IDS
    manifest = json.loads(previous('content/manuscripts.json'))
    assert len(manifest['entries']) == 116
    manifest['entries'].append(ENTRY)
    for name, meta in [('catalog.json', catalog), ('syllabus.json', syllabus), ('manuscripts.json', manifest)]:
        actual = handoff_data('content/' + name)
        if registered:
            assert json.loads(actual) == meta, (name, 'Unexpected registered metadata change')
        else:
            assert actual == previous('content/' + name), (name, 'Draft changed registered metadata')
    for unchanged in ['Version.xcconfig', 'content/manifest.json']:
        assert handoff_data(unchanged) == previous(unchanged), unchanged
    workflow = previous('.github/workflows/build.yml')
    marker = b'          python3 scripts/check_description_bridge.py\n'
    assert workflow.count(marker) == 1
    next_workflow = workflow.replace(marker, b'          python3 scripts/check_honorific_bridge.py\n' + marker)
    assert handoff_data('.github/workflows/build.yml') == (next_workflow if registered else workflow)
    actual = handoff_data(RESOURCE)
    if registered:
        assert json.loads(actual) == expected, 'Honorific bridge or historical resource differs'
    else:
        assert actual == before_bytes, 'Draft changed runtime resource'
    summary = dict(registered=registered, readings=3, practiceReadings=2, assessments=1, questions=9,
                   grammarWitnesses=39, relationshipChecks=9, newRoots=0, newGrammarCards=0, oldSourcesChecked=116,
                   annotatedOccurrences=390, unknownOccurrences=0, oldHeldoutLeaks=0,
                   oldHeldoutReadingsChecked=78, fragmentCharacters=20, acrossBlockBoundaries=True, passageChecks=checks,
                   independentLanguageReviews=0, nativeIOSCompiled=False,
                   scope=review['segmentationScope'])
    return expected, batch, summary


def check_sources():
    return source_review()[2]


def check_prior_changes(current=None):
    actual = current if current is not None else json.loads((ROOT / RESOURCE).read_text())
    later = None
    if (ROOT / 'content/source-checks/n2-argument-bridge.json').exists():
        from check_argument_bridge import check_prior_changes as check_argument
        later = check_argument(actual)
        actual = json.loads(handoff_data(RESOURCE))
    expected, batch, summary = source_review()
    assert summary['registered'] is True
    assert actual == expected, 'Honorific bridge or historical course differs from reconstruction'
    ledger = json.loads(LEDGER.read_text())
    assert (ledger['baselineCommit'], ledger['baselineRuntimeSHA256']) == (BASELINE, BASELINE_SHA256)
    assert sha(handoff_data(RESOURCE)) == ledger['runtimeSHA256']
    assert ledger['manuscripts'] == [MANUSCRIPT] and ledger['manifestAdditions'] == [ENTRY]
    assert ledger['newSourceSHA256'] == {MANUSCRIPT: sha(source_path().read_bytes())}
    assert ledger['reviewSHA256'] == {name: sha((ROOT / name).read_bytes()) for name in [REVIEW, REFERENCES]}
    review = json.loads((ROOT / REVIEW).read_text())
    assert ledger['previousAuthoringIndexSHA256'] == review['previousAuthoringIndexSHA256']
    assert ledger['newIDs'] == {key: [v['id'] for v in batch.get(key, [])] for key in COLLECTIONS}
    assert json.loads((ROOT / 'content/batches' / ENTRY['batch']).read_text()) == batch
    return dict(baselineCommit=BASELINE, oldSourcesChecked=116, newReadings=3,
                changedOldAssociations=0, allOldCollectionsPreserved=True, versionUnchanged=True,
                subsequentArgumentBridgeVerified=bool(later))


if __name__ == '__main__':
    result = dict(source=check_sources())
    if result['source']['registered']:
        result['compatibility'] = check_prior_changes()
    print(json.dumps(result, ensure_ascii=False))
