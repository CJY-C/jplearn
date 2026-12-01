#!/usr/bin/env python3
"""Reconstruct the reviewed time/results chapter and protect earlier content.

The optional --dictionary points to the pinned upstream gzip for a fresh check
of the selected lexical facts. It is never downloaded or bundled by this tool.
These checks do not constitute independent Japanese language review.
"""
import argparse
from collections import Counter
from functools import lru_cache
import copy
import gzip
import hashlib
import io
import json
from pathlib import Path
import subprocess
import tarfile
import xml.etree.ElementTree as ET

from compile_grammar import RUBY, compile_manuscript as grammar
from compile_readings import compile_manuscript as readings
from compile_words import compile_manuscript as words
from build_content import validate
from word_links import kana, lexical_words, resolve_word, word_lookup

ROOT = Path(__file__).resolve().parent.parent
STAGING = ROOT / 'content/staging'
BASE = '6ff383954f72d4af84aba0a47aa5bea0784a1182'
BASE_SHA256 = 'e71c808cf22c9c187711c54fead24a9204954f093404052ca2fe348ebc64353b'
RESOURCE = 'Sources/LearningCore/Resources/foundation.json'
WORD_NAMES = ['n4-time-foundation-words.tsv', 'n3-time-foundation-words.tsv',
              'n2-time-reading-words.tsv']
GRAMMAR = 'n2-time-and-results.tsv'
READINGS = 'n2-time-and-results-readings.tsv'
FILES = WORD_NAMES + [GRAMMAR, READINGS]
REVIEW = 'n2-time-and-results-review.json'
WORD_REVIEW = 'n2-time-word-review.json'
REFERENCES = 'n2-time-and-results-references.json'
LEDGER = ROOT / 'content/source-checks/n2-time-chapter.json'
COLLECTIONS = ['items', 'sentences', 'exercises', 'lessons', 'readings', 'introModules', 'learningRules']
SNAPSHOT = dict(throughSource='n2-narrative-perspective-readings.tsv',
                wordSourcesThrough='n2-possibility-reading-words.tsv')
IDS = [f'gn2f{i:03}' for i in range(1, 13)]
READING_IDS = [f'rn25{i:02}' for i in range(1, 11)]


def sha(data):
    return hashlib.sha256(data).hexdigest()


@lru_cache(maxsize=None)
def baseline(path):
    return subprocess.check_output(['git', 'show', BASE + ':' + path], cwd=ROOT)


@lru_cache(maxsize=1)
def handoff_checkpoint():
    path = ROOT / 'content/source-checks/n2-description-bridge.json'
    if not path.exists():
        return None
    from check_description_bridge import check_prior_changes as check_description
    ledger = json.loads(path.read_text())
    assert (ledger['baselineCommit'], ledger['baselineRuntimeSHA256']) == (
        'c13a420041259ccc29821a4f7befe9522fa4f3cb',
        'e86785c8e9f64cd74b755cb3222f3d1b4e999fcb4c51f9a628748c6faddf331d')
    # Verify the live successor before interpreting this chapter historically.
    check_description()
    return ledger['baselineCommit']


def handoff_data(path):
    checkpoint = handoff_checkpoint()
    if checkpoint is None:
        return (ROOT / path).read_bytes()
    return subprocess.check_output(['git', 'show', checkpoint + ':' + path], cwd=ROOT)


def text(sentence):
    return ''.join(s['text'] for s in sentence['segments'])


def fragments(value):
    return {value[i:i + 20] for i in range(len(value) - 19)}


def source_path(name):
    if name not in FILES:
        return STAGING / name
    authored, staged = ROOT / 'content/authoring' / name, STAGING / name
    assert authored.exists() != staged.exists(), ('Keep exactly one manuscript', name)
    return authored if authored.exists() else staged


def manifest_additions():
    return [dict(kind=kind, source=name, batch=f'{112 + i:03}-' + name.removesuffix('.tsv') + '.json')
            for i, (kind, name) in enumerate(zip(['word', 'word', 'word', 'grammar', 'reading'], FILES))]


def check_primary(path, review):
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
                readings=[dict(reading=r.findtext('reb'),
                               restrictions=[x.text for x in r.findall('re_restr')],
                               information=[x.text for x in r.findall('re_inf')])
                          for r in entry.findall('r_ele')],
                senses=[dict(ordinal=i + 1, pos=[x.text for x in s.findall('pos')],
                             spellings=[x.text for x in s.findall('stagk')],
                             readings=[x.text for x in s.findall('stagr')],
                             notes=[x.text for x in s.findall('s_inf')])
                        for i, s in enumerate(entry.findall('sense'))])
        entry.clear()
    for fact in review['wordEntries']:
        source = found[fact['entryID']]
        assert source['spellings'] == fact['spellings']
        assert source['readings'] == fact['readingFacts']
        assert [s for s in source['senses'] if s['ordinal'] in fact['senseOrdinals']] == fact['selectedSenseFacts']


@lru_cache(maxsize=1)
def source_review():
    review = json.loads(source_path(REVIEW).read_text())
    word_review = json.loads(source_path(WORD_REVIEW).read_text())
    registered = review['registered']
    assert isinstance(registered, bool) and word_review['registered'] == registered
    assert review['baselineCommit'] == word_review['baselineCommit'] == BASE
    assert review['independentLanguageReviews'] == word_review['independentLanguageReviews'] == 0
    resource = baseline(RESOURCE)
    assert sha(resource) == BASE_SHA256 == review['baselineResourceSHA256'] == word_review['baselineResourceSHA256']
    for path in ['content/manifest.json', 'Version.xcconfig']:
        assert handoff_data(path) == baseline(path), path
    archive = subprocess.check_output(['git', 'archive', BASE, 'content/authoring'], cwd=ROOT)
    old_authoring = {}
    with tarfile.open(fileobj=io.BytesIO(archive)) as stream:
        for member in stream.getmembers():
            if member.isfile():
                data = stream.extractfile(member).read()
                assert (ROOT / member.name).read_bytes() == data, member.name
                old_authoring[member.name] = sha(data)
    assert len(old_authoring) == 110
    assert sha(json.dumps(old_authoring, sort_keys=True).encode()) == review['previousAuthoringIndexSHA256']
    for name, digest in review['sourceSHA256'].items():
        assert sha(source_path(name).read_bytes()) == digest, name
    for name, digest in word_review['sourceSHA256'].items():
        assert sha(source_path(name).read_bytes()) == digest, name
    for name in FILES:
        assert source_path(name).parent == ROOT / ('content/authoring' if registered else 'content/staging')

    pack = json.loads(resource)
    refs_doc = json.loads(source_path(REFERENCES).read_text())
    references = refs_doc['references']
    assert len(references) == 15
    assert len({r['id'] for r in references}) == len(references)
    assert not {r['id'] for r in references} & {r['id'] for r in pack['references']}
    assert refs_doc['independentLanguageReviews'] == 0
    assert refs_doc['localPrimaryPDF']['readPDFPages'] == [57, 58, 59, 97, 99, 112, 113, 114, 115]
    assert refs_doc['localPrimaryPDF']['bundled'] is False
    index = dict(pack, items=pack['items'].copy(), references=pack['references'] + references)
    word_batches = []
    for name in WORD_NAMES:
        # Refuse an ID collision before the compiler can substitute an item.
        expected_ids = {line.split('\t')[1] for line in source_path(name).read_text().splitlines()
                        if line.startswith('W\t')}
        assert not expected_ids & {w['id'] for w in index['items']}
        batch = words(source_path(name), index)
        word_batches.append(batch)
        index['items'] += batch['items']
    new_words = [w for b in word_batches for w in b['items']]
    assert len(new_words) == 21 and len(lexical_words(new_words)) == 20
    assert Counter(w['level'] for w in lexical_words(new_words)) == {'N4': 1, 'N3': 5, 'N2': 14}
    sense = next(w for w in new_words if w['id'] == 'vn2k001')
    assert sense['lexemeID'] == sense['readingOwnerID'] == 'vn3k065'
    fact_index = {f['itemID']: f for f in word_review['wordEntries']}
    assert fact_index.keys() == {w['id'] for w in new_words}
    old_roots = lexical_words(pack['items'])
    for word in new_words:
        fact = fact_index[word['id']]
        assert (word['text'], word['reading'], word['level'], word['meaning'], word['partOfSpeech'], word['jmdictEntryID']) == (
            fact['text'], fact['primaryReading'], fact['level'], fact['authoredMeaning'], fact['authoredPartOfSpeech'], fact['entryID'])
        assert fact['newRootCredit'] == (not bool(word.get('lexemeID')))
        assert len(word['exampleSentenceIDs']) == 2
        assert word['text'] in fact['spellings'] + [r['reading'] for r in fact['readingFacts']]
        options = [r for r in fact['readingFacts'] if kana(r['reading']) == kana(word['reading']) and
                   (not r['restrictions'] or word['text'] in r['restrictions'])]
        assert options
        assert all(not any(flag in info for flag in ['obsolete', 'out-dated', 'search-only'])
                   for r in options for info in r['information'])
        assert {s['ordinal'] for s in fact['selectedSenseFacts']} == set(fact['senseOrdinals'])
        for meaning in fact['selectedSenseFacts']:
            assert not meaning['spellings'] or word['text'] in meaning['spellings']
            assert not meaning['readings'] or word['reading'] in meaning['readings']
        owners = [old['id'] for old in old_roots
                  if old.get('jmdictEntryID') == fact['entryID'] or
                  (old['text'] in fact['spellings'] + [r['reading'] for r in fact['readingFacts']] and
                   kana(old['reading']) in {kana(r['reading']) for r in fact['readingFacts']})]
        assert owners == fact['existingRootIDs'] == ([word['lexemeID']] if word.get('lexemeID') else [])
    gb, coverage = grammar(source_path(GRAMMAR), index)
    gids = set(IDS)
    assert {w['id'] for w in gb['items']} == gids
    assert len(gb['sentences']) == len(gb['exercises']) == 72
    assert len(coverage) == 13 and coverage == review['grammarVerification']['referenceCoverage']
    assert not gids & {w['id'] for w in index['items']}
    index['items'] += gb['items']
    all_items = {w['id']: w for w in index['items']}
    level_order = {level: i for i, level in enumerate(['N5', 'N4', 'N3', 'N2'])}
    for batch in word_batches:
        by_sentence = {s['id']: s for s in batch['sentences']}
        for word in batch['items']:
            for sid in word['exampleSentenceIDs']:
                uses = [s['itemID'] for s in by_sentence[sid]['segments'] if s.get('itemID')]
                assert word['id'] in uses
                assert all(level_order[all_items[wid]['level']] <= level_order[word['level']] for wid in uses), (sid, 'later-stage word prerequisite')
    for item in gb['items']:
        assert all(pid in all_items for pid in item['prerequisiteIDs'])
    rb = readings(source_path(READINGS), index)
    assert [r['id'] for r in rb['readings']] == READING_IDS
    assert Counter(r['purpose'] for r in rb['readings']) == {'practice': 8, 'assessment': 2}
    assert len(rb['sentences']) == 60
    lookup = word_lookup(index['items'])
    exclusions = []
    for name in WORD_NAMES + [GRAMMAR, READINGS]:
        for line in source_path(name).read_text().splitlines():
            row = line.split('\t')
            if row[0] not in ['E', 'C', 'S']:
                continue
            for surface, ruby, lemma in RUBY.findall(row[4] if row[0] == 'S' else row[3]):
                if lemma == '-':
                    # Only manually listed syntactic material, never content words.
                    assert surface in {'方', '際', '先立', '次第', '時', '末', 'まま', 'ある', '出', '直', '合'}, ('Unreviewed content-word exclusion', surface)
                    exclusions.append(dict(manuscript=name, targetID=row[1], key=row[2], surface=surface, reading=ruby))
                else:
                    assert lemma != '?' and resolve_word(lookup, surface, ruby, lemma or None), (name, row[:3], surface)
    assert exclusions == review['boundConstructionAnnotations']
    new_sentences = [s for b in word_batches + [gb, rb] for s in b['sentences']]
    all_new_text = [text(s) for s in new_sentences]
    assert len(set(all_new_text)) == len(all_new_text) == 174
    assert not set(all_new_text) & {text(s) for s in pack['sentences']}
    old_held_ids = {sid for r in pack['readings'] if r.get('purpose') == 'assessment' for sid in r['sentenceIDs']}
    old_held_fragments = set().union(*(fragments(text(s)) for s in pack['sentences'] if s['id'] in old_held_ids))
    assert all(not fragments(t) & old_held_fragments for t in all_new_text)
    sentences = {s['id']: s for s in rb['sentences']}
    held_ids = {sid for r in rb['readings'] if r['purpose'] == 'assessment' for sid in r['sentenceIDs']}
    train = set().union(*(fragments(text(s)) for s in pack['sentences'] + new_sentences if s['id'] not in held_ids))
    for sid in held_ids:
        assert not fragments(text(sentences[sid])) & train, (sid, 'New heldout leaked from training')
    held_readings = [r for r in rb['readings'] if r['purpose'] == 'assessment']
    assert not set().union(*(fragments(text(sentences[s])) for s in held_readings[0]['sentenceIDs'])) & set().union(
        *(fragments(text(sentences[s])) for s in held_readings[1]['sentenceIDs']))
    checks = []
    new_ids = {w['id'] for w in new_words}
    item_ids = {w['id'] for w in index['items']}
    evidence = review['questionEvidence']
    assert evidence.keys() == {q['id'] for r in rb['readings'] for q in r['questions']}
    for passage in rb['readings']:
        assert all(gid in item_ids and all_items[gid]['kind'] == 'grammar' for gid in passage['grammarIDs'])
        assert len(passage['sentenceIDs']) == 6 and len(passage['paragraphs']) == 2
        assert len(passage['questions']) == (3 if passage['purpose'] == 'assessment' else 2)
        assert all(v['itemID'] in item_ids for v in passage['vocabulary'])
        chars = sum(sum('\u4e00' <= c <= '\u9faf' or '\u3041' <= c <= '\u3096' or '\u30a1' <= c <= '\u30fa'
                        for c in text(sentences[sid])) for sid in passage['sentenceIDs'])
        assert 350 <= chars <= 600
        for question in passage['questions']:
            fact = evidence[question['id']]
            assert fact['answer'] == question['choices'][question['answerIndex']], (question['id'], 'Reading answer does not match reviewed evidence')
            assert fact['ability'] == question['ability']
            assert fact['evidenceSentenceIDs'] == question['evidenceSentenceIDs']
            assert set(fact['rejectedInferences']) == set(question['choices']) - {fact['answer']}
            assert fact['reasoning'] == question['explanation'] and fact['anchors']
            for anchor in fact['anchors']:
                assert anchor['sentenceID'] in question['evidenceSentenceIDs']
                assert anchor['text'] in text(sentences[anchor['sentenceID']])
        checks.append(dict(id=passage['id'], purpose=passage['purpose'], japaneseCharacters=chars,
                           vocabularyOccurrences=len(passage['vocabulary']), unlinkedOccurrences=0,
                           newMeaningOccurrences=sum(v['itemID'] in new_ids for v in passage['vocabulary']),
                           newMeaningsByParagraph=[sum(v['itemID'] in new_ids for v in p['vocabulary']) for p in passage['paragraphs']],
                           questions=len(passage['questions'])))
    assert checks == review['readingVerification']['passageChecks']
    practice_ids = {sid for r in rb['readings'] if r['purpose'] == 'practice' for sid in r['sentenceIDs']}
    assert review['ordinaryNewFunctionWitnesses'].keys() == gids
    for gid, witnesses in review['ordinaryNewFunctionWitnesses'].items():
        assert witnesses
        for use in witnesses:
            assert use['sentenceID'] in practice_ids
            assert use['text'] in text(sentences[use['sentenceID']])
            passage = next(r for r in rb['readings'] if use['sentenceID'] in r['sentenceIDs'])
            assert gid in passage['grammarIDs']
    batches = word_batches + [gb, rb]
    expected = copy.deepcopy(pack)
    expected['references'] += references
    for batch in batches:
        for key, values in batch.items():
            assert not {v['id'] for v in values} & {v['id'] for v in expected[key]}, key
            expected[key] += values
    expected['lessons'].sort(key=lambda lesson: level_order[lesson['level']])
    for passage in rb['readings']:
        if passage['purpose'] == 'assessment':
            heldout = set(passage['sentenceIDs'])
            assert all(not heldout.intersection(i.get('exampleSentenceIDs', [])) for i in expected['items'])
            assert all(e['sentenceID'] not in heldout for e in expected['exercises'])
            assert all(l.get('readingID') != passage['id'] and not heldout.intersection(l['sentenceIDs']) for l in expected['lessons'])
    for lesson in gb['lessons']:
        gid = lesson['itemIDs'][0]
        assert lesson['readingID'] == review['lessonReadingLinks'][gid]
        passage = next(r for r in rb['readings'] if r['id'] == lesson['readingID'])
        assert passage['purpose'] == 'practice' and gid in passage['grammarIDs']
    validate(expected)
    catalog = json.loads(baseline('content/catalog.json'))
    catalog['references'] += references
    syllabus = json.loads(baseline('content/syllabus.json'))
    additions = review['newGrammarCoverage']
    assert additions.keys() == {'N2:' + pattern for pattern in coverage}
    for pattern, ids in coverage.items():
        assert additions['N2:' + pattern]['itemIDs'] == ids
        assert additions['N2:' + pattern]['note']
        assert 'N2:' + pattern not in syllabus['grammarCoverage']
    syllabus['grammarCoverage'].update(additions)
    manifest = json.loads(baseline('content/manuscripts.json'))
    assert len(manifest['entries']) == 110 and not manifest.get('vocabularySnapshots')
    manifest['entries'] += manifest_additions()
    manifest['vocabularySnapshots'] = [SNAPSHOT]
    for name, metadata in [('catalog.json', catalog), ('syllabus.json', syllabus), ('manuscripts.json', manifest)]:
        actual = handoff_data('content/' + name)
        if registered:
            assert json.loads(actual) == metadata, (name, 'Unexpected registered metadata change')
        else:
            assert actual == baseline('content/' + name), (name, 'Draft changed registered metadata')
    workflow = baseline('.github/workflows/build.yml')
    marker = b'          python3 scripts/check_narration_bridge.py\n'
    assert workflow.count(marker) == 1
    next_workflow = workflow.replace(marker, b'          python3 scripts/check_n2_time.py\n' + marker)
    assert handoff_data('.github/workflows/build.yml') == (next_workflow if registered else workflow)
    actual = handoff_data(RESOURCE)
    if registered:
        assert json.loads(actual) == expected, 'Time chapter or historical course differs from reconstruction'
    else:
        assert actual == resource, 'Draft changed registered course'
    summary = dict(registered=registered, runtimeChanged=registered, previousAuthoringFilesChecked=110,
                grammarFunctions=12, grammarContexts=72, referencePatterns=13,
                wordTargets=21, newWordRoots=20, newN2Roots=14, additionalWordSenses=1,
                wordContexts=42, readings=10, practiceReadings=8, assessments=2,
                readingQuestions=22, readingBlocks=60, oldHeldoutReadingsChecked=75,
                fragmentCharacters=20, sharedHeldoutFragments=0,
                independentLanguageReviews=0, nativeIOSCompiled=False)
    return expected, batches, summary


def check_sources():
    return source_review()[2]


def check_prior_changes(current=None):
    actual = current if current is not None else json.loads((ROOT / RESOURCE).read_text())
    later = None
    if (ROOT / 'content/source-checks/n2-description-bridge.json').exists():
        from check_description_bridge import check_prior_changes as check_description
        later = check_description(actual)
        actual = json.loads(handoff_data(RESOURCE))
    expected, batches, summary = source_review()
    assert summary['registered']
    assert actual == expected, 'Time chapter or historical content differs from reconstruction'
    ledger = json.loads(LEDGER.read_text())
    assert (ledger['baselineCommit'], ledger['baselineRuntimeSHA256']) == (BASE, BASE_SHA256)
    assert sha(handoff_data(RESOURCE)) == ledger['runtimeSHA256']
    assert ledger['manuscripts'] == FILES and ledger['manifestAdditions'] == manifest_additions()
    assert ledger['vocabularySnapshot'] == SNAPSHOT
    assert ledger['newSourceSHA256'] == {name: sha(source_path(name).read_bytes()) for name in FILES}
    assert ledger['reviewSHA256'] == {'content/staging/' + name: sha(source_path(name).read_bytes())
                                     for name in [REVIEW, WORD_REVIEW, REFERENCES]}
    assert ledger['previousAuthoringIndexSHA256'] == json.loads(source_path(REVIEW).read_text())['previousAuthoringIndexSHA256']
    assert ledger['newIDs'] == {key: [v['id'] for b in batches for v in b.get(key, [])] for key in COLLECTIONS}
    for record, batch in zip(manifest_additions(), batches):
        assert json.loads((ROOT / 'content/batches' / record['batch']).read_text()) == batch
    return dict(baselineCommit=BASE, oldSourcesChecked=110, changedOldAssociations=0,
                allOldCollectionsPreserved=True, vocabularySnapshotVerified=True,
                subsequentDescriptionBridgeVerified=bool(later))


def check(dictionary=None):
    result = dict(check_sources())
    if dictionary is not None:
        check_primary(dictionary, json.loads(source_path(WORD_REVIEW).read_text()))
    result['primaryDictionaryRechecked'] = dictionary is not None
    if result['registered']:
        result['compatibility'] = check_prior_changes()
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dictionary', type=Path)
    args = parser.parse_args()
    print(json.dumps(check(args.dictionary), ensure_ascii=False))
