#!/usr/bin/env python3
"""Reconstruct the N2 argument bridge and47 prerequisite roots from authored sources.

Checks explicit lexical bindings, selected dictionary senses, question evidence,
heldout isolation and byte-preserved history. This is not independent language
review or exhaustive NLP segmentation. --jmdict verifies the optional local pin.
"""
import argparse
from collections import Counter
from functools import lru_cache
import copy
import gzip
import hashlib
import io
import json
import re
import subprocess
import tarfile
import xml.etree.ElementTree as ET

from build_content import ROOT, validate
from compile_grammar import RUBY
from compile_readings import compile_manuscript as readings
from compile_words import compile_manuscript as words
from word_links import kana, lexical_words, resolve_word, word_lookup

BASELINE = '1191d28c7b20ebb852704ccb2e357f97a87547fe'
BASELINE_SHA256 = '0ec19e9e0a9d4c0fc0a09dc464176c3ea174569fcdd203f321ac92811286a4b5'
RESOURCE = 'Sources/LearningCore/Resources/foundation.json'
FILES = ['n2-argument-foundation-words.tsv', 'n2-argument-stance-readings.tsv']
ENTRIES = [dict(kind=kind, source=name, batch=f'{119 + i:03}-' + name.removesuffix('.tsv') + '.json')
           for i, (kind, name) in enumerate(zip(['word', 'reading'], FILES))]
REVIEW = 'content/staging/n2-argument-review.json'
WORD_REVIEW = 'content/staging/n2-argument-word-review.json'
REFERENCES = 'content/staging/n2-argument-references.json'
LEDGER = ROOT / 'content/source-checks/n2-argument-bridge.json'
IDS = ['rnba001', 'rnba002', 'rnba003']
COLLECTIONS = ['items', 'sentences', 'exercises', 'lessons', 'readings', 'introModules', 'learningRules']
SNAPSHOT = dict(throughSource='n2-honorific-relations-readings.tsv', wordSourcesThrough='n2-time-reading-words.tsv')


def sha(data):
    return hashlib.sha256(data).hexdigest()


@lru_cache(maxsize=None)
def previous(path):
    return subprocess.check_output(['git', 'show', BASELINE + ':' + path], cwd=ROOT)



@lru_cache(maxsize=1)
def handoff_checkpoint():
    path = ROOT / 'content/source-checks/n2-integration-bridge.json'
    if not path.exists():
        return None
    from check_integration_bridge import check_prior_changes as check_integration
    ledger = json.loads(path.read_text())
    assert (ledger['baselineCommit'], ledger['baselineRuntimeSHA256']) == (
        '526964b31118cc58e8961ab4aa82efa8f42b4a1b',
        '24e8cb7b554674e1dc257234e20f229b0db4872418970e1c11a1995a3aaeb53e')
    # Verify the live successor before checking this earlier source stage.
    check_integration()
    return ledger['baselineCommit']


def handoff_data(path):
    checkpoint = handoff_checkpoint()
    if checkpoint is None:
        return (ROOT / path).read_bytes()
    return subprocess.check_output(['git', 'show', checkpoint + ':' + path], cwd=ROOT)


def source_path(name):
    authored, staged = ROOT / 'content/authoring' / name, ROOT / 'content/staging' / name
    assert authored.exists() != staged.exists(), ('Keep exactly one manuscript', name)
    return authored if authored.exists() else staged


def text(sentence):
    return ''.join(s['text'] for s in sentence['segments'])


def fragments(value):
    return {value[i:i + 20] for i in range(len(value) - 19)}


def check_primary(path):
    review = json.loads((ROOT / WORD_REVIEW).read_text())
    assert sha(path.read_bytes()) == review['dictionary']['gzipSHA256']
    wanted = {w['entryID'] for w in review['wordEntries']}
    found = {}
    for _, entry in ET.iterparse(gzip.open(path, 'rb'), events=['end']):
        if entry.tag != 'entry':
            continue
        seq = int(entry.findtext('ent_seq'))
        if seq in wanted:
            found[seq] = dict(
                spellings=[x.text for x in entry.findall('k_ele/keb')],
                readings=[dict(reading=r.findtext('reb'), restrictions=[x.text for x in r.findall('re_restr')],
                               information=[x.text for x in r.findall('re_inf')]) for r in entry.findall('r_ele')],
                senses=[dict(ordinal=i + 1, pos=[x.text for x in s.findall('pos')],
                             spellings=[x.text for x in s.findall('stagk')], readings=[x.text for x in s.findall('stagr')],
                             notes=[x.text for x in s.findall('s_inf')],
                             glosses=[g.text for g in s.findall('gloss') if g.get('{http://www.w3.org/XML/1998/namespace}lang', 'eng') == 'eng'])
                        for i, s in enumerate(entry.findall('sense'))])
        entry.clear()
    for fact in review['wordEntries']:
        source = found[fact['entryID']]
        assert source['spellings'] == fact['spellings']
        assert source['readings'] == fact['readingFacts']
        assert [s for s in source['senses'] if s['ordinal'] in fact['senseOrdinals']] == fact['selectedSenseFacts']
    return dict(dictionaryEntriesChecked=len(wanted), gzipSHA256=review['dictionary']['gzipSHA256'])


@lru_cache(maxsize=1)
def source_review():
    review = json.loads((ROOT / REVIEW).read_text())
    wr = json.loads((ROOT / WORD_REVIEW).read_text())
    registered = review['registered']
    assert isinstance(registered, bool) and wr['registered'] == registered
    assert review['baselineCommit'] == wr['baselineCommit'] == BASELINE
    assert review['baselineResourceSHA256'] == wr['baselineResourceSHA256'] == BASELINE_SHA256
    assert sha(previous(RESOURCE)) == BASELINE_SHA256
    assert all(r['independentLanguageReviews'] == 0 and r['nativeIOSCompiled'] is False for r in [review, wr])
    old = json.loads(previous(RESOURCE))
    old_sources = {}
    archive = subprocess.check_output(['git', 'archive', BASELINE, 'content/authoring'], cwd=ROOT)
    with tarfile.open(fileobj=io.BytesIO(archive)) as stream:
        for member in stream.getmembers():
            if member.isfile():
                data = stream.extractfile(member).read()
                assert (ROOT / member.name).read_bytes() == data, ('Historical source changed', member.name)
                old_sources[member.name] = sha(data)
    assert len(old_sources) == review['previousAuthoringFilesChecked'] == 117
    assert sha(json.dumps(old_sources, sort_keys=True).encode()) == review['previousAuthoringIndexSHA256']
    for name in FILES:
        path = source_path(name)
        assert path.parent == ROOT / ('content/authoring' if registered else 'content/staging')
        assert sha(path.read_bytes()) == review['manuscriptSHA256'][name]
    assert sha(source_path(FILES[0]).read_bytes()) == wr['manuscriptSHA256']
    assert sha((ROOT / WORD_REVIEW).read_bytes()) == review['wordReviewSHA256']
    assert sha((ROOT / REFERENCES).read_bytes()) == review['referencesSHA256']
    refs = json.loads((ROOT / REFERENCES).read_text())
    assert [r['id'] for r in refs['references']] == ['tanaka2025citation', 'kuwahara2025subject']
    assert not {r['id'] for r in refs['references']} & {r['id'] for r in old['references']}
    assert all(r['url'].startswith('https://www.jstage.jst.go.jp/') and r['attribution'] == r['checkedScope'] for r in refs['references'])
    assert refs['bundledFullTexts'] is False and refs['copiedSourceExamples'] is False and refs['independentLanguageReviews'] == 0
    assert [(r['publicationDate'], r['webPublicationDate']) for r in refs['sourceScope']] == [
        ('2025-09-30', '2025-09-30'), ('2025-12-31', '2026-02-18')]
    expected = copy.deepcopy(old)
    expected['references'] += refs['references']
    wb = words(source_path(FILES[0]), expected)
    new_words = wb['items']
    assert len(new_words) == len(lexical_words(new_words)) == 47
    assert len(wb['sentences']) == 94 and len(wb['exercises']) == 47 and len(wb['lessons']) == 6
    assert {w['level'] for w in new_words} == {'N2'}
    assert wr['dictionary']['gzipSHA256'] == '96baa24218c052fef29de6d0f6fdb1aa35070ca5215f71580b62e8d03b671d36'
    assert wr['levelReference']['commit'] == '0d1d3410bec90bd4098a7c72de820543cb4f707c'
    facts = {w['itemID']: w for w in wr['wordEntries']}
    assert facts.keys() == {w['id'] for w in new_words}
    for word in new_words:
        f = facts[word['id']]
        assert (word['text'], word['reading'], word['meaning'], word['partOfSpeech'], word['level'], word['jmdictEntryID']) == (
            f['text'], f['primaryReading'], f['authoredMeaning'], f['authoredPartOfSpeech'], f['level'], f['entryID'])
        assert len(word['exampleSentenceIDs']) == 2 and not word.get('lexemeID') and not word.get('acceptedReadings')
        exercise = next(e for e in wb['exercises'] if e['targetID'] == word['id'])
        assert Counter(c for n, c in enumerate(exercise['choices']) if n != exercise['answerIndex']) == Counter(f['authoredDistractors'])
        assert word['text'] in f['spellings'] + [r['reading'] for r in f['readingFacts']]
        allowed = [r for r in f['readingFacts'] if kana(r['reading']) == word['reading'] and
                   (not r['restrictions'] or word['text'] in r['restrictions'])]
        assert allowed and all(not any(flag in info for flag in ['obsolete', 'out-dated', 'search-only', 'irregular'])
                               for r in allowed for info in r['information'])
        assert {s['ordinal'] for s in f['selectedSenseFacts']} == set(f['senseOrdinals'])
        for s in f['selectedSenseFacts']:
            assert not s['spellings'] or word['text'] in s['spellings']
            assert not s['readings'] or word['reading'] in s['readings']
        owners = [w['id'] for w in lexical_words(old['items']) if w.get('jmdictEntryID') == f['entryID'] or
                  (w['text'] in f['spellings'] + [r['reading'] for r in f['readingFacts']] and
                   kana(w['reading']) in {kana(r['reading']) for r in f['readingFacts']})]
        assert owners == f['existingRootIDs'] == [] and f['newRootCredit'] is True
        assert any(r['level'] == 'N2' and r['jmdict_id'] == f['entryID'] for r in f['referenceFacts'])
    assert {f['text']: f['senseOrdinals'] for f in facts.values() if f['text'] in ['単数', '小数', '並行']} == {
        '単数': [2], '小数': [2], '並行': [2]}
    assert [(x['text'], x['existingRootIDs']) for x in wr['excludedCandidates']] == [
        ('リポート', ['vn4i079']), ('規準', ['vn3b045']), ('交替', ['vn3i067']), ('狙い', ['vn3b065'])]
    for key, values in wb.items():
        expected[key] += values
    rb = readings(source_path(FILES[1]), expected)
    assert [r['id'] for r in rb['readings']] == IDS
    assert [r['purpose'] for r in rb['readings']] == ['practice', 'practice', 'assessment']
    assert len(rb['sentences']) == 18
    items = {i['id']: i for i in expected['items']}
    lookup = word_lookup(expected['items'])
    bound, unknown = [], []
    for name, column in [(FILES[0], 3), (FILES[1], 4)]:
        for line in source_path(name).read_text().splitlines():
            row = line.split('\t')
            if row[0] not in ['E', 'S']:
                continue
            for annotation_index, (surface, reading, lemma) in enumerate(RUBY.findall(row[column])):
                key = (name, row[1], row[2], surface, reading, annotation_index)
                if lemma == '?':
                    unknown.append(key)
                elif lemma == '-':
                    fact = [b for b in review['boundGrammarAnnotations'] if tuple(b[k] for k in
                            ['source', 'targetID', 'key', 'surface', 'reading', 'annotationIndex']) == key]
                    assert len(fact) == 1 and items[fact[0]['grammarID']]['kind'] == 'grammar'
                    if row[0] == 'S':
                        assert fact[0]['grammarID'] in next(r for r in rb['readings'] if r['id'] == row[1])['grammarIDs']
                    bound.append(fact[0])
                else:
                    assert resolve_word(lookup, surface, reading, lemma or None), (key, 'Unresolved lexical annotation')
    assert unknown == review['unknownAnnotations'] == [] and bound == review['boundGrammarAnnotations']
    assert len(bound) == 22
    sentences = {s['id']: s for s in rb['sentences']}
    questions = {q['id']: q for r in rb['readings'] for q in r['questions']}
    assert len(questions) == 9 and questions.keys() == review['questionEvidence'].keys()
    for qid, question in questions.items():
        fact = review['questionEvidence'][qid]
        assert fact['answer'] == question['choices'][question['answerIndex']]
        assert fact['ability'] == question['ability'] and fact['reasoning'] == question['explanation']
        assert fact['evidenceSentenceIDs'] == question['evidenceSentenceIDs']
        assert Counter(fact['rejectedInferences']) == Counter(c for i, c in enumerate(question['choices']) if i != question['answerIndex'])
        assert fact['anchors']
        for anchor in fact['anchors']:
            assert anchor['sentenceID'] in question['evidenceSentenceIDs']
            assert anchor['text'] in text(sentences[anchor['sentenceID']])
    checks = []
    for passage in rb['readings']:
        assert passage['level'] == 'N2' and not passage.get('properNames')
        assert (len(passage['sentenceIDs']), len(passage['paragraphs']), len(passage['questions'])) == (6, 2, 3)
        assert all(v['itemID'] and not v.get('properName') for v in passage['vocabulary'])
        witnesses = review['grammarWitnesses'][passage['id']]
        assert witnesses.keys() == set(passage['grammarIDs'])
        for gid, witness in witnesses.items():
            assert items[gid]['kind'] == 'grammar' and witness['sentenceID'] in passage['sentenceIDs']
            assert witness['text'] in text(sentences[witness['sentenceID']])
        body = ''.join(text(sentences[sid]) for sid in passage['sentenceIDs'])
        checks.append(dict(id=passage['id'], purpose=passage['purpose'], japaneseCharacters=len(re.findall(r'[一-龯ぁ-ゖァ-ヺ]', body)),
                           blocks=6, paragraphs=2, questions=3, occurrences=len(passage['vocabulary']), unknownOccurrences=0))
    assert checks == review['passageChecks']
    assert [c['japaneseCharacters'] for c in checks] == [500, 520, 526]
    assert sum(map(len, review['grammarWitnesses'].values())) == 25
    old_sentences = {s['id']: s for s in old['sentences']}
    def bodies(passages, index):
        return [''.join(text(index[sid]) for sid in r['sentenceIDs']) for r in passages]
    old_assessments = [r for r in old['readings'] if r.get('purpose') == 'assessment']
    assert len(old_assessments) == 79
    protected = set().union(*(fragments(t) for t in bodies(old_assessments, old_sentences)))
    new_texts = [text(s) for s in wb['sentences']] + bodies(rb['readings'], sentences)
    assert all(not fragments(t) & protected for t in new_texts), 'Old heldout text exposed'
    training = [text(s) for s in old['sentences'] + wb['sentences']] + bodies(old['readings'], old_sentences) + bodies(rb['readings'][:2], sentences)
    assert not fragments(bodies(rb['readings'][-1:], sentences)[0]) & set().union(*(fragments(t) for t in training)), 'New assessment repeats training'
    heldout = set(rb['readings'][-1]['sentenceIDs'])
    assert not any(heldout.intersection(i.get('exampleSentenceIDs', [])) for i in expected['items'])
    assert all(e['sentenceID'] not in heldout for e in expected['exercises'])
    assert all(l.get('readingID') not in IDS and not heldout.intersection(l['sentenceIDs']) for l in expected['lessons'])
    for key, values in rb.items():
        expected[key] += values
    validate(expected)
    catalog = json.loads(previous('content/catalog.json'))
    catalog['references'] += refs['references']
    syllabus = json.loads(previous('content/syllabus.json'))
    bridge = next(b for b in syllabus['readingBridges'] if b['id'] == 'argument')
    assert bridge['readingIDs'] == [] and bridge['minimumReadings'] == 3
    bridge['readingIDs'] = IDS
    manifest = json.loads(previous('content/manuscripts.json'))
    assert len(manifest['entries']) == 117
    manifest['entries'] += ENTRIES
    manifest['vocabularySnapshots'].append(SNAPSHOT)
    for name, meta in [('catalog.json', catalog), ('syllabus.json', syllabus), ('manuscripts.json', manifest)]:
        actual = handoff_data('content/' + name)
        assert (json.loads(actual) == meta if registered else actual == previous('content/' + name)), (name, 'Unexpected metadata change')
    for name in ['Version.xcconfig', 'content/manifest.json']:
        assert handoff_data(name) == previous(name)
    workflow = previous('.github/workflows/build.yml')
    marker = b'          python3 scripts/check_honorific_bridge.py\n'
    assert workflow.count(marker) == 1
    updated = workflow.replace(marker, b'          python3 scripts/check_argument_bridge.py\n' + marker)
    assert handoff_data('.github/workflows/build.yml') == (updated if registered else workflow)
    actual = handoff_data(RESOURCE)
    assert (json.loads(actual) == expected if registered else actual == previous(RESOURCE)), 'Course differs from reconstruction'
    combined = {key: wb.get(key, []) + rb.get(key, []) for key in COLLECTIONS}
    summary = dict(registered=registered, newRoots=47, newGrammarCards=0, newWordContexts=94, lessons=6,
                   readings=3, assessments=1, questions=9, grammarWitnesses=25, oldSourcesChecked=117,
                   annotatedOccurrences=sum(len(r['vocabulary']) for r in rb['readings']), unknownOccurrences=0,
                   oldHeldoutReadingsChecked=79, oldHeldoutLeaks=0, fragmentCharacters=20, acrossBlockBoundaries=True,
                   independentLanguageReviews=0, nativeIOSCompiled=False, passageChecks=checks)
    return expected, [wb, rb], combined, summary


def check_sources():
    return source_review()[3]


def check_prior_changes(current=None):
    actual = current if current is not None else json.loads((ROOT / RESOURCE).read_text())
    later = None
    if (ROOT / 'content/source-checks/n2-integration-bridge.json').exists():
        from check_integration_bridge import check_prior_changes as check_integration
        later = check_integration(actual)
        actual = json.loads(handoff_data(RESOURCE))
    expected, batches, combined, summary = source_review()
    assert summary['registered'] is True
    assert actual == expected, 'Argument bridge or historical course differs from reconstruction'
    ledger = json.loads(LEDGER.read_text())
    assert (ledger['baselineCommit'], ledger['baselineRuntimeSHA256']) == (BASELINE, BASELINE_SHA256)
    assert sha(handoff_data(RESOURCE)) == ledger['runtimeSHA256']
    assert ledger['manuscripts'] == FILES and ledger['manifestAdditions'] == ENTRIES
    assert ledger['newSourceSHA256'] == {name: sha(source_path(name).read_bytes()) for name in FILES}
    assert ledger['reviewSHA256'] == {name: sha((ROOT / name).read_bytes()) for name in [REVIEW, WORD_REVIEW, REFERENCES]}
    assert ledger['previousAuthoringIndexSHA256'] == json.loads((ROOT / REVIEW).read_text())['previousAuthoringIndexSHA256']
    assert ledger['newIDs'] == {key: [v['id'] for v in values] for key, values in combined.items()}
    for entry, batch in zip(ENTRIES, batches):
        assert json.loads((ROOT / 'content/batches' / entry['batch']).read_text()) == batch
    return dict(baselineCommit=BASELINE, oldSourcesChecked=117, newReadings=3, newRoots=47,
                changedOldAssociations=0, allOldCollectionsPreserved=True, versionUnchanged=True,
                subsequentIntegrationBridgeVerified=bool(later))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--jmdict', type=lambda x: ROOT / x)
    args = parser.parse_args()
    result = dict(source=check_sources())
    if result['source']['registered']:
        result['compatibility'] = check_prior_changes()
    if args.jmdict:
        result['primary'] = check_primary(args.jmdict)
    print(json.dumps(result, ensure_ascii=False))
