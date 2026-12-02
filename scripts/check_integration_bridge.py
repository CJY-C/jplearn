#!/usr/bin/env python3
"""Reconstruct multi-genre readings with explicit cross-document evidence.

Checks reviewed lexical bindings, source roles, question evidence and heldout
isolation. Not exhaustive NLP segmentation or independent language review.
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

BASELINE = '526964b31118cc58e8961ab4aa82efa8f42b4a1b'
BASELINE_SHA256 = '24e8cb7b554674e1dc257234e20f229b0db4872418970e1c11a1995a3aaeb53e'
RESOURCE = 'Sources/LearningCore/Resources/foundation.json'
MANUSCRIPT = 'n2-multigenre-integration-readings.tsv'
ENTRY = dict(kind='reading', source=MANUSCRIPT, batch='121-n2-multigenre-integration-readings.json')
REVIEW = 'content/staging/n2-integration-review.json'
REFERENCES = 'content/staging/n2-integration-references.json'
LEDGER = ROOT / 'content/source-checks/n2-integration-bridge.json'
IDS = ['rnbi001', 'rnbi002', 'rnbi003']
COLLECTIONS = ['items', 'sentences', 'exercises', 'lessons', 'readings', 'introModules', 'learningRules']


def sha(data):
    return hashlib.sha256(data).hexdigest()


@lru_cache(maxsize=None)
def previous(path):
    return subprocess.check_output(['git', 'show', BASELINE + ':' + path], cwd=ROOT)



@lru_cache(maxsize=1)
def handoff_checkpoint():
    path = ROOT / 'content/source-checks/n2-restriction-chapter.json'
    if not path.exists():
        return None
    from check_n2_restriction import check_prior_changes as check_restriction
    ledger = json.loads(path.read_text())
    assert (ledger['baselineCommit'], ledger['baselineRuntimeSHA256']) == (
        '862fa238d4a1b704ca8c0f3980c5fdb2d1150974',
        '514d78eb6dd32a7dcb633926cad9a15f3961324f9b4694e55a9ce32f205826e2')
    # Verify the live successor before selecting this historical checkpoint.
    check_restriction()
    return ledger['baselineCommit']


def handoff_data(path):
    checkpoint = handoff_checkpoint()
    if checkpoint is None:
        return (ROOT / path).read_bytes()
    return subprocess.check_output(['git', 'show', checkpoint + ':' + path], cwd=ROOT)


def source_path():
    authored, staged = ROOT / 'content/authoring' / MANUSCRIPT, ROOT / 'content/staging' / MANUSCRIPT
    assert authored.exists() != staged.exists(), 'Keep exactly one integration manuscript'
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
    assert review['baselineCommit'] == BASELINE and review['baselineResourceSHA256'] == BASELINE_SHA256
    assert (review['independentLanguageReviews'], review['nativeIOSCompiled']) == (0, False)
    before_bytes = previous(RESOURCE)
    assert sha(before_bytes) == BASELINE_SHA256
    before = json.loads(before_bytes)
    old_sources = {}
    archive = subprocess.check_output(['git', 'archive', BASELINE, 'content/authoring'], cwd=ROOT)
    with tarfile.open(fileobj=io.BytesIO(archive)) as stream:
        for member in stream.getmembers():
            if member.isfile():
                data = stream.extractfile(member).read()
                assert (ROOT / member.name).read_bytes() == data, ('Historical source changed', member.name)
                old_sources[member.name] = sha(data)
    assert len(old_sources) == review['previousAuthoringFilesChecked'] == 119
    assert sha(json.dumps(old_sources, sort_keys=True).encode()) == review['previousAuthoringIndexSHA256']
    path = source_path()
    assert path.parent == ROOT / ('content/authoring' if registered else 'content/staging')
    assert sha(path.read_bytes()) == review['manuscriptSHA256']
    assert sha((ROOT / REFERENCES).read_bytes()) == review['referencesSHA256']
    references = json.loads((ROOT / REFERENCES).read_text())
    refs = references['references']
    assert [r['id'] for r in refs] == ['kawahashi2025multitext']
    assert not {r['id'] for r in refs} & {r['id'] for r in before['references']}
    assert refs[0]['url'].startswith('https://www.jstage.jst.go.jp/') and refs[0]['checkedScope'] == refs[0]['attribution']
    assert references['bundledFullTexts'] is False and references['copiedSourceExamples'] is False
    assert references['independentLanguageReviews'] == 0
    source = references['sourceScope'][0]
    assert source['publicationYear'] == 2025 and source['webPublicationDate'] == '2025-12-10'
    assert source['conferenceDates'] == ['2025-10-11', '2025-10-13']
    index = copy.deepcopy(before)
    index['references'] += refs
    batch = compile_manuscript(path, index)
    assert list(batch) == ['sentences', 'readings']
    assert [r['id'] for r in batch['readings']] == IDS and len(batch['sentences']) == 18
    assert [r['purpose'] for r in batch['readings']] == ['practice', 'practice', 'assessment']
    items = {i['id']: i for i in before['items']}
    lookup = word_lookup(before['items'])
    bound, unknown = [], []
    for line in path.read_text().splitlines():
        row = line.split('\t')
        if row[0] != 'S':
            continue
        assert not re.search(r'[ァ-ヺ]', RUBY.sub('', row[4])), 'Unannotated loanword bypasses readiness'
        for n, (surface, reading, lemma) in enumerate(RUBY.findall(row[4])):
            if lemma == '?':
                unknown.append([row[1], row[2], surface, reading])
            elif lemma == '-':
                facts = [f for f in review['boundGrammarAnnotations'] if tuple(f[k] for k in
                         ['targetID', 'key', 'surface', 'reading', 'annotationIndex']) == (row[1], row[2], surface, reading, n)]
                assert len(facts) == 1 and items[facts[0]['grammarID']]['kind'] == 'grammar'
                assert facts[0]['grammarID'] in next(r for r in batch['readings'] if r['id'] == row[1])['grammarIDs']
                bound += facts
            else:
                assert resolve_word(lookup, surface, reading, lemma or None), (row[:3], surface)
    assert unknown == review['unknownAnnotations'] == []
    assert bound == review['boundGrammarAnnotations'] and len(bound) == 4
    sentences = {s['id']: s for s in batch['sentences']}
    questions = {q['id']: q for r in batch['readings'] for q in r['questions']}
    assert len(questions) == 9 and questions.keys() == review['questionEvidence'].keys()
    checks, genres, cross_document = [], set(), 0
    for passage in batch['readings']:
        rid = passage['id']
        assert passage['level'] == 'N2' and not passage.get('properNames')
        assert (len(passage['sentenceIDs']), len(passage['paragraphs']), len(passage['questions'])) == (6, 3, 3)
        assert all(v['itemID'] and not v.get('properName') for v in passage['vocabulary'])
        docs = review['documents'][rid]
        assert len(docs) == 3
        owners = {}
        for n, document in enumerate(docs):
            assert document['id'] == rid + 'doc' + str(n + 1)
            assert document['sentenceIDs'] == passage['paragraphs'][n]['sentenceIDs'] == passage['sentenceIDs'][2*n:2*n+2]
            assert document['title'] in text(sentences[document['sentenceIDs'][0]])
            assert all(document.get(k) for k in ['genre', 'voice', 'time', 'interpretation'])
            genres.add(document['genre'])
            for sid in document['sentenceIDs']:
                assert sid not in owners
                owners[sid] = document['id']
        assert owners.keys() == set(passage['sentenceIDs'])
        for question in passage['questions']:
            fact = review['questionEvidence'][question['id']]
            assert fact['answer'] == question['choices'][question['answerIndex']]
            assert fact['ability'] == question['ability'] and fact['reasoning'] == question['explanation']
            assert fact['evidenceSentenceIDs'] == question['evidenceSentenceIDs']
            assert Counter(fact['rejectedInferences']) == Counter(c for n, c in enumerate(question['choices']) if n != question['answerIndex'])
            assert fact['anchors']
            required = []
            for anchor in fact['anchors']:
                assert anchor['sentenceID'] in question['evidenceSentenceIDs']
                assert anchor['text'] in text(sentences[anchor['sentenceID']])
                if owners[anchor['sentenceID']] not in required:
                    required.append(owners[anchor['sentenceID']])
            assert required == fact['requiredDocumentIDs'] and len(required) >= 2, 'Question lacks cross-document evidence'
            cross_document += 1
        witnesses = review['grammarWitnesses'][rid]
        assert witnesses.keys() == set(passage['grammarIDs'])
        for gid, witness in witnesses.items():
            assert items[gid]['kind'] == 'grammar' and witness['sentenceID'] in passage['sentenceIDs']
            assert witness['text'] in text(sentences[witness['sentenceID']])
        body = ''.join(text(sentences[sid]) for sid in passage['sentenceIDs'])
        checks.append(dict(id=rid, purpose=passage['purpose'], japaneseCharacters=len(re.findall(r'[一-龯ぁ-ゖァ-ヺ]', body)),
                           blocks=6, paragraphs=3, documents=3, questions=3, occurrences=len(passage['vocabulary']), unknownOccurrences=0))
    assert checks == review['passageChecks']
    assert [c['japaneseCharacters'] for c in checks] == [586, 569, 646]
    assert len(genres) == 9 and cross_document == 9
    assert sum(map(len, review['grammarWitnesses'].values())) == 21
    for binding in review['semanticBindings']:
        assert items[binding['itemID']]['kind'] == 'word' and binding['reason']
        assert all(items[i]['kind'] == 'word' for i in binding['notItemIDs'])
        assert any(seg.get('itemID') == binding['itemID'] for s in sentences.values() for seg in s['segments'])
    old_sentences = {s['id']: s for s in before['sentences']}
    def bodies(passages, by_id):
        return [''.join(text(by_id[sid]) for sid in r['sentenceIDs']) for r in passages]
    old_assessments = [r for r in before['readings'] if r.get('purpose') == 'assessment']
    assert len(old_assessments) == 80
    protected = set().union(*(fragments(t) for t in bodies(old_assessments, old_sentences)))
    assert all(not fragments(t) & protected for t in bodies(batch['readings'], sentences)), 'Old assessment exposed'
    training = [text(s) for s in before['sentences']] + bodies(before['readings'], old_sentences) + bodies(batch['readings'][:2], sentences)
    assert not fragments(bodies(batch['readings'][-1:], sentences)[0]) & set().union(*(fragments(t) for t in training)), 'New assessment repeats training'
    heldout = set(batch['readings'][-1]['sentenceIDs'])
    assert not any(heldout.intersection(i.get('exampleSentenceIDs', [])) for i in index['items'])
    assert all(e['sentenceID'] not in heldout for e in index['exercises'])
    assert all(l.get('readingID') not in IDS and not heldout.intersection(l['sentenceIDs']) for l in index['lessons'])
    expected = copy.deepcopy(index)
    for key, values in batch.items():
        assert not {v['id'] for v in values} & {v['id'] for v in expected[key]}
        expected[key] += values
    validate(expected)
    catalog = json.loads(previous('content/catalog.json'))
    catalog['references'] += refs
    syllabus = json.loads(previous('content/syllabus.json'))
    bridge = next(b for b in syllabus['readingBridges'] if b['id'] == 'integration')
    assert bridge['readingIDs'] == [] and bridge['minimumReadings'] == 3
    bridge['readingIDs'] = IDS
    manifest = json.loads(previous('content/manuscripts.json'))
    assert len(manifest['entries']) == 119
    manifest['entries'].append(ENTRY)
    for name, meta in [('catalog.json', catalog), ('syllabus.json', syllabus), ('manuscripts.json', manifest)]:
        actual = handoff_data('content/' + name)
        assert (json.loads(actual) == meta if registered else actual == previous('content/' + name)), ('Unexpected metadata change', name)
    for unchanged in ['Version.xcconfig', 'content/manifest.json']:
        assert handoff_data(unchanged) == previous(unchanged)
    workflow = previous('.github/workflows/build.yml')
    marker = b'          python3 scripts/check_argument_bridge.py\n'
    assert workflow.count(marker) == 1
    updated = workflow.replace(marker, b'          python3 scripts/check_integration_bridge.py\n' + marker)
    assert handoff_data('.github/workflows/build.yml') == (updated if registered else workflow)
    actual = handoff_data(RESOURCE)
    assert (json.loads(actual) == expected if registered else actual == before_bytes), 'Runtime differs from reconstruction'
    summary = dict(registered=registered, readings=3, practiceReadings=2, assessments=1, questions=9, documents=9,
                   crossDocumentQuestions=9, grammarWitnesses=21, newRoots=0, newGrammarCards=0, oldSourcesChecked=119,
                   annotatedOccurrences=496, unknownOccurrences=0, oldHeldoutReadingsChecked=80, oldHeldoutLeaks=0,
                   fragmentCharacters=20, acrossBlockBoundaries=True, passageChecks=checks,
                   independentLanguageReviews=0, nativeIOSCompiled=False)
    return expected, batch, summary


def check_sources():
    return source_review()[2]


def check_prior_changes(current=None):
    actual = current if current is not None else json.loads((ROOT / RESOURCE).read_text())
    later = None
    if (ROOT / 'content/source-checks/n2-restriction-chapter.json').exists():
        from check_n2_restriction import check_prior_changes as check_restriction
        later = check_restriction(actual)
        actual = json.loads(handoff_data(RESOURCE))
    expected, batch, summary = source_review()
    assert summary['registered'] is True
    assert actual == expected, 'Integration reading or historical course differs from reconstruction'
    ledger = json.loads(LEDGER.read_text())
    assert (ledger['baselineCommit'], ledger['baselineRuntimeSHA256']) == (BASELINE, BASELINE_SHA256)
    assert sha(handoff_data(RESOURCE)) == ledger['runtimeSHA256']
    assert ledger['manuscripts'] == [MANUSCRIPT] and ledger['manifestAdditions'] == [ENTRY]
    assert ledger['newSourceSHA256'] == {MANUSCRIPT: sha(source_path().read_bytes())}
    assert ledger['reviewSHA256'] == {p: sha((ROOT / p).read_bytes()) for p in [REVIEW, REFERENCES]}
    assert ledger['previousAuthoringIndexSHA256'] == json.loads((ROOT / REVIEW).read_text())['previousAuthoringIndexSHA256']
    assert ledger['newIDs'] == {k: [v['id'] for v in batch.get(k, [])] for k in COLLECTIONS}
    assert json.loads((ROOT / 'content/batches' / ENTRY['batch']).read_text()) == batch
    return dict(baselineCommit=BASELINE, oldSourcesChecked=119, newReadings=3, changedOldAssociations=0,
                allOldCollectionsPreserved=True, versionUnchanged=True,
                subsequentRestrictionChapterVerified=bool(later))


if __name__ == '__main__':
    result = dict(source=check_sources())
    if result['source']['registered']:
        result['compatibility'] = check_prior_changes()
    print(json.dumps(result, ensure_ascii=False))
