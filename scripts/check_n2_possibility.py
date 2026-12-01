#!/usr/bin/env python3
"""Reconstruct the possibility/constraint chapter without inferring mastery.

Verifies selected source facts, authored annotations, question evidence and
heldout isolation. It does not certify independent Japanese review, full-text
segmentation, learning effectiveness or a native iOS build.
"""
from collections import Counter
from functools import lru_cache
import copy
import hashlib
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1 if Path(__file__).parent.name == 'scripts' else 2]
sys.path[:0] = [str(ROOT / 'scripts')]
from build_content import validate
from compile_grammar import RUBY, compile_manuscript as compile_grammar
from compile_words import compile_manuscript as compile_words
from compile_readings import compile_manuscript as compile_readings
from word_links import kana, lexical_words, resolve_word, word_lookup

BASELINE = '3afbf361de500095ca528ff9055a8ad057220525'
BASELINE_SHA256 = '9371721cb7234c84deb0085b36c326b8fe9555adcab1da56af7592ba41a794c6'
RESOURCE = 'Sources/LearningCore/Resources/foundation.json'
STAGING = ROOT / 'content/staging'
WORD_FILES = ['n3-possibility-foundation-words.tsv', 'n2-possibility-reading-words.tsv']
SOURCE = 'n2-possibility-and-constraints.tsv'
READINGS = 'n2-possibility-readings.tsv'
REFERENCES = 'n2-possibility-references.json'
FILES = WORD_FILES + [SOURCE, READINGS]
REVIEW_FILES = ['n2-possibility-review.json', 'n2-possibility-word-review.json', 'n2-possibility-reading-review.json']
IDS = [f'gn2e{n:03}' for n in range(1, 13)]
READING_IDS = [f'rn24{n:02}' for n in range(1, 11)]


def sha(data):
    return hashlib.sha256(data).hexdigest()


@lru_cache(maxsize=None)
def previous(path):
    return subprocess.check_output(['git', 'show', BASELINE + ':' + path], cwd=ROOT)


@lru_cache(maxsize=1)
def handoff_checkpoint():
    path = ROOT / 'content/source-checks/n2-narration-bridge.json'
    if not path.exists():
        return None
    from check_narration_bridge import check_prior_changes as check_narration
    ledger = json.loads(path.read_text())
    assert (ledger['baselineCommit'], ledger['baselineRuntimeSHA256']) == (
        'ac04ebfda000183559a653c3d5a0f9910b65d88b',
        'b82fe46234358e527a84257a2a2dda7a255c271b7114a0ec23210eee341d0f93')
    # Verify the live successor before reading any frozen historical input.
    check_narration()
    return ledger['baselineCommit']


def handoff_data(path):
    checkpoint = handoff_checkpoint()
    if checkpoint is None:
        return (ROOT / path).read_bytes()
    return subprocess.check_output(['git', 'show', checkpoint + ':' + path], cwd=ROOT)


def source_path(name):
    authored = ROOT / 'content/authoring' / name
    return authored if authored.exists() else STAGING / name


def sentence_text(sentence):
    return ''.join(s['text'] for s in sentence['segments'])


def fragments(text):
    return {text[i:i + 20] for i in range(len(text) - 19)}


def manifest_additions():
    return [dict(kind=kind, source=name, batch=f'{107+i:03}-' + name.removesuffix('.tsv') + '.json')
            for i, (name, kind) in enumerate(zip(FILES, ['word', 'word', 'grammar', 'reading']))]


def identity(record):
    return (record['source'], record['tag'], tuple(record['key']), record['surface'],
            record['reading'], record['lemma'], record['old'], record['new'])


@lru_cache(maxsize=1)
def source_batches():
    review = json.loads((STAGING / REVIEW_FILES[0]).read_text())
    words_review = json.loads((STAGING / REVIEW_FILES[1]).read_text())
    reading_review = json.loads((STAGING / REVIEW_FILES[2]).read_text())
    registered = review['registered']
    assert isinstance(registered, bool)
    for r in [review, words_review, reading_review]:
        assert r['registered'] == registered and r['baselineCommit'] == BASELINE
        assert r['independentLanguageReviews'] == 0 and r['nativeIOSCompiled'] is False
    assert words_review['runtimeAssociationsApplied'] == registered
    before = previous(RESOURCE)
    assert sha(before) == review['baselineResourceSHA256'] == BASELINE_SHA256
    base = json.loads(before)
    before_manifest = json.loads(previous('content/manuscripts.json'))
    assert len(before_manifest['entries']) == 105
    assert not set(FILES) & {r['source'] for r in before_manifest['entries']}
    assert review['oldSourceSHA256'].keys() == {r['source'] for r in before_manifest['entries']}
    for record in before_manifest['entries']:
        path = 'content/authoring/' + record['source']
        data = previous(path)
        assert sha(data) == review['oldSourceSHA256'][record['source']]
        assert (ROOT / path).read_bytes() == data, (path, 'unreviewed old source change')
    expected_inputs = set(FILES + [REFERENCES] + REVIEW_FILES[1:])
    assert review['sourceSHA256'].keys() == expected_inputs
    for name, digest in review['sourceSHA256'].items():
        assert sha(source_path(name).read_bytes()) == digest, (name, 'stale review')
    for name in FILES:
        assert source_path(name).parent == ROOT / ('content/authoring' if registered else 'content/staging')

    refs_doc = json.loads((STAGING / REFERENCES).read_text())
    refs = refs_doc['references']
    assert len(refs) == len({r['id'] for r in refs}) == 15
    assert not {r['id'] for r in refs} & {r['id'] for r in base['references']}
    assert all(r['url'].startswith('https://') and r['checkedScope'] for r in refs)
    assert refs_doc['localPrimaryPDF']['publicationYear'] == 2016
    assert refs_doc['localPrimaryPDF']['bundled'] is False
    index = copy.deepcopy(base)
    index['references'] += refs
    word_batches = [compile_words(source_path(name), index) for name in WORD_FILES]
    index['items'] += [w for batch in word_batches for w in batch['items']]
    word_batches = [compile_words(source_path(name), index) for name in WORD_FILES]
    new_words = [w for batch in word_batches for w in batch['items']]
    assert len(new_words) == len(lexical_words(new_words)) == len({w['jmdictEntryID'] for w in new_words}) == 15
    assert Counter(w['level'] for w in new_words) == {'N3': 2, 'N2': 13}
    assert words_review['wordRoots'] == 15 and words_review['originalContexts'] == 30
    assert words_review['dictionarySHA256'] == '96baa24218c052fef29de6d0f6fdb1aa35070ca5215f71580b62e8d03b671d36'
    assert words_review['communityReferenceCommit'] == '0d1d3410bec90bd4098a7c72de820543cb4f707c'
    assert words_review['communitySnapshotVerification']['commit'] == words_review['communityReferenceCommit']
    assert len(words_review['communitySnapshotVerification']['files']) == 5
    facts = {r['itemID']: r for r in words_review['wordEntries']}
    assert facts.keys() == {w['id'] for w in new_words}
    for name, digest in words_review['sourceSHA256'].items():
        assert sha(source_path(name).read_bytes()) == digest
    old_roots = lexical_words(base['items'])
    for word in new_words:
        f = facts[word['id']]
        assert (word['text'], word['reading'], word['meaning'], word['partOfSpeech'], word['level'], word['jmdictEntryID']) == (
            f['text'], f['primaryReading'], f['authoredMeaning'], f['authoredPartOfSpeech'], f['level'], f['entryID'])
        assert word.get('acceptedReadings', []) == f['acceptedReadings']
        assert not any(w.get('jmdictEntryID') == word['jmdictEntryID'] or w['text'] in f['spellings'] for w in old_roots)
        assert word['text'] in f['spellings']
        assert {s['ordinal'] for s in f['selectedSenseFacts']} == set(f['senseOrdinals'])
        for value in [word['reading']] + word.get('acceptedReadings', []):
            options = [r for r in f['readingFacts'] if kana(r['reading']) == kana(value)
                       and (not r['restrictions'] or word['text'] in r['restrictions'])
                       and not any(flag in info for info in r['information'] for flag in ['obsolete', 'out-dated', 'search-only'])]
            assert options, (word['id'], value)
            for sense in f['selectedSenseFacts']:
                assert not sense['spellings'] or word['text'] in sense['spellings']
                assert not sense['readings'] or any(r['reading'] in sense['readings'] for r in options)

    grammar, coverage = compile_grammar(source_path(SOURCE), index)
    assert [g['id'] for g in grammar['items']] == IDS
    assert review['groupSources'].keys() == set(IDS)
    assert {r for ids in review['groupSources'].values() for r in ids} == {r['id'] for r in refs}
    for g in grammar['items']:
        assert g['kind'] == 'grammar' and g['level'] == 'N2'
        assert [r for r in g['sourceIDs'] if r not in {'openjlpt', 'projectopen'}] == review['groupSources'][g['id']]
    assert (len(grammar['sentences']), len(grammar['exercises']), len(grammar['lessons'])) == (72, 72, 12)
    assert coverage == review['referencePatterns'] and len(coverage) == 13
    assert coverage['mai'] == ['gn2e010', 'gn2e011']
    reference = json.loads(previous('content/reference/openjlpt-grammar.json'))
    assert (ROOT / 'content/reference/openjlpt-grammar.json').read_bytes() == previous('content/reference/openjlpt-grammar.json')
    assert coverage.keys() <= {p['id'] for p in reference['patterns'] if p['level'] == 'N2'}
    before_syllabus = json.loads(previous('content/syllabus.json'))
    assert not {'N2:' + p for p in coverage} & before_syllabus['grammarCoverage'].keys()
    assert review['newGrammarCoverage'].keys() == {'N2:' + p for p in coverage}
    for key, mapped in review['newGrammarCoverage'].items():
        assert mapped['itemIDs'] == coverage[key.removeprefix('N2:')] and mapped['note']
    index['items'] += grammar['items']
    reading_batch = compile_readings(source_path(READINGS), index)
    assert [r['id'] for r in reading_batch['readings']] == READING_IDS
    assert Counter(r['purpose'] for r in reading_batch['readings']) == {'practice': 8, 'assessment': 2}
    assert sha(source_path(READINGS).read_bytes()) == reading_review['manuscriptSHA256']
    assert len(reading_batch['sentences']) == 60
    batches = word_batches + [grammar, reading_batch]
    sentences = {s['id']: s for batch in batches for s in batch['sentences']}
    assert len(sentences) == 162
    lookup = word_lookup(index['items'])
    bound_grammar, bound_reading, rows = [], [], {}
    for name in FILES:
        for line in source_path(name).read_text().splitlines():
            row = line.split('\t')
            if row[0] not in {'E', 'C', 'S'}:
                continue
            if row[0] == 'C':
                rows[(row[1], row[2])] = row
            for surface, reading, lemma in RUBY.findall(row[4 if row[0] == 'S' else 3]):
                if lemma == '-':
                    if row[0] == 'C':
                        assert surface in {'得', '済', '恐れ'}
                        bound_grammar.append(dict(targetID=row[1], key=row[2], surface=surface, reading=reading))
                    elif row[0] == 'S':
                        assert surface in {'得', '済', '恐れ', '年', '通', '直', '方', '時', '一冊', '限', 'まい'}
                        bound_reading.append(dict(readingID=row[1], key=row[2], surface=surface, reading=reading))
                    else:
                        raise AssertionError(('Unreviewed word-example exclusion', row[:3], surface))
                else:
                    assert lemma != '?' and resolve_word(lookup, surface, reading, lemma or None), (name, row[:3], surface)
    assert bound_grammar == review['boundConstructionAnnotations']
    assert bound_reading == reading_review['boundConstructionAnnotations']
    assert Counter(g for g, key in rows) == {g: 6 for g in IDS}
    all_items = {w['id']: w for w in index['items']}
    levels = {v: i for i, v in enumerate(['N5', 'N4', 'N3', 'N2'])}
    for word in new_words:
        assert len(word['exampleSentenceIDs']) == 2
        for sid in word['exampleSentenceIDs']:
            assert word['id'] in [s['itemID'] for s in sentences[sid]['segments']]
            for segment in sentences[sid]['segments']:
                if wid := segment.get('itemID'):
                    assert levels[all_items[wid]['level']] <= levels[word['level']], (word['id'], wid, 'later-stage prerequisite')
    for d in review['lexicalDecisions']:
        matching = [s for s in sentences[d['sentenceID']]['segments'] if (s['text'], s['reading']) == (d['surface'], d['reading'])]
        assert len(matching) == 1 and matching[0]['itemID'] == d['chosen'], d
    for d in reading_review['lexicalDecisions']:
        assert any((s['text'], s['reading'], s['itemID']) == (d['surface'], d['reading'], d['itemID']) for s in sentences[d['sentenceID']]['segments']), d
    for d in review['criticalContextChecks']:
        assert d['anchor'] in sentence_text(sentences[d['sentenceID']])
        assert rows[(d['targetID'], d['key'])][6] == d['correctAnswer'] and d['decision']
    assert '[得|え|-]ます' in rows[('gn2e003', 'd')][3]
    assert '[得|え|-]た' in rows[('gn2e003', 'f')][3]
    assert '[得|え|-]ない' in rows[('gn2e003', 'c')][3]
    assert 'せざるを[得|え|-]' in rows[('gn2e007', 'a')][3]
    assert '[来|こ|来る]ざるを[得|え|-]' in rows[('gn2e007', 'c')][3]
    assert '心配|しんぱい]せずには' in rows[('gn2e008', 'c')][3]

    questions = {q['id']: q for r in reading_batch['readings'] for q in r['questions']}
    assert len(questions) == 20 and questions.keys() == reading_review['questionEvidence'].keys()
    passage_checks = []
    for passage in reading_batch['readings']:
        assert passage['level'] == 'N2'
        assert len(passage['paragraphs']) == 2 and len(passage['sentenceIDs']) == 6 and len(passage['questions']) == 2
        assert all(v['itemID'] in all_items for v in passage['vocabulary'])
        witnesses = reading_review['grammarWitnesses'][passage['id']]
        assert witnesses.keys() == set(passage['grammarIDs'])
        for gid, uses in witnesses.items():
            assert all_items[gid]['kind'] == 'grammar' and uses
            for witness in uses:
                assert witness['sentenceID'] in passage['sentenceIDs']
                assert witness['text'] in sentence_text(sentences[witness['sentenceID']])
        for question in passage['questions']:
            fact = reading_review['questionEvidence'][question['id']]
            assert fact['answer'] == question['choices'][question['answerIndex']]
            assert fact['ability'] == question['ability'] and fact['evidenceSentenceIDs'] == question['evidenceSentenceIDs']
            assert fact['reasoning'] and len(fact['rejectedInferences']) == 2
            assert set(fact['rejectedInferences']) == set(question['choices']) - {fact['answer']}
            for anchor in fact['anchors']:
                assert anchor['sentenceID'] in question['evidenceSentenceIDs']
                assert anchor['text'] in sentence_text(sentences[anchor['sentenceID']])
        characters = sum(sum('\u4e00' <= ch <= '\u9faf' or '\u3041' <= ch <= '\u3096' or '\u30a1' <= ch <= '\u30fa' for ch in sentence_text(sentences[sid])) for sid in passage['sentenceIDs'])
        assert characters >= 350
        passage_checks.append(dict(id=passage['id'], purpose=passage['purpose'], japaneseCharacters=characters,
                                   annotatedOccurrences=len(passage['vocabulary']), unlinkedOccurrences=0, questions=2))
    assert passage_checks == reading_review['passageChecks']
    assert reading_review['ordinaryNewFunctionWitnesses'].keys() == set(IDS)
    practice_sids = {sid for r in reading_batch['readings'] if r['purpose'] == 'practice' for sid in r['sentenceIDs']}
    for uses in reading_review['ordinaryNewFunctionWitnesses'].values():
        assert uses
        for witness in uses:
            assert witness['sentenceID'] in practice_sids and witness['text'] in sentence_text(sentences[witness['sentenceID']])

    new_texts = [sentence_text(s) for s in sentences.values()]
    assert len(set(new_texts)) == 162
    assert not set(new_texts) & {sentence_text(s) for s in base['sentences']}
    old_held = {sid for r in base['readings'] if r.get('purpose') == 'assessment' for sid in r['sentenceIDs']}
    old_fragments = set().union(*(fragments(sentence_text(s)) for s in base['sentences'] if s['id'] in old_held))
    assert all(not fragments(t) & old_fragments for t in new_texts), 'Old heldout text exposed'
    for passage in reading_batch['readings']:
        if passage['purpose'] != 'assessment':
            continue
        own = set(passage['sentenceIDs'])
        others = set().union(*(fragments(sentence_text(s)) for s in base['sentences'] + list(sentences.values()) if s['id'] not in own))
        assert all(not fragments(sentence_text(sentences[sid])) & others for sid in own), passage['id']
        assert not any(l.get('readingID') == passage['id'] for batch in batches for l in batch.get('lessons', []))

    changes = words_review['reviewedOldAssociations']
    assert len(changes) == len({c['sentenceID'] for c in changes}) == 2
    old_lookup = word_lookup(base['items'])
    automatic = []
    for record in before_manifest['entries']:
        for line in previous('content/authoring/' + record['source']).decode().splitlines():
            row = line.split('\t')
            if row[0] not in {'C', 'E', 'S', 'X'}:
                continue
            column = 4 if row[0] == 'S' else 2 if row[0] == 'X' else 3
            for surface, reading, lemma in RUBY.findall(row[column]):
                before_word = resolve_word(old_lookup, surface, reading, lemma or None)
                after_word = resolve_word(lookup, surface, reading, lemma or None)
                old_id = before_word['id'] if before_word else None
                new_id = after_word['id'] if after_word else None
                if old_id != new_id:
                    automatic.append((record['source'], row[0], tuple(row[1:3] if row[0] != 'X' else row[1:2]), surface, reading, lemma, old_id, new_id))
    assert Counter(automatic) == Counter(identity(c) for c in changes)
    composed = copy.deepcopy(base)
    composed['references'] += refs
    for batch in batches:
        for key, values in batch.items():
            assert not {v['id'] for v in values} & {v['id'] for v in composed[key]}, key
            composed[key] += values
    composed['lessons'].sort(key=lambda l: levels[l['level']])
    composed_sentences = {s['id']: s for s in composed['sentences']}
    for change in changes:
        assert change['tag'] == 'E' and change['old'] is None
        slot = composed_sentences[change['sentenceID']]['segments'][change['segmentIndex']]
        assert (slot['text'], slot['reading'], slot['itemID']) == (change['surface'], change['reading'], None)
        slot['itemID'] = change['new']
    validate(composed)
    assert len(lexical_words(composed['items'])) == 4277
    assert sum(i['kind'] == 'word' for i in composed['items']) == 4315
    expected_catalog = json.loads(previous('content/catalog.json'))
    expected_catalog['references'] += refs
    expected_syllabus = copy.deepcopy(before_syllabus)
    expected_syllabus['grammarCoverage'].update(review['newGrammarCoverage'])
    expected_manifest = dict(before_manifest, entries=before_manifest['entries'] + manifest_additions())
    for name, expected_meta in [('catalog.json', expected_catalog), ('syllabus.json', expected_syllabus), ('manuscripts.json', expected_manifest)]:
        actual = handoff_data('content/' + name)
        if registered:
            assert json.loads(actual) == expected_meta, name
        else:
            assert actual == previous('content/' + name), (name, 'draft must not change registered metadata')
    actual_bytes = handoff_data(RESOURCE)
    if registered:
        assert json.loads(actual_bytes) == composed, 'Registered course differs from exact source reconstruction'
    else:
        assert actual_bytes == before, 'Draft must not change runtime'
    summary = dict(registered=registered, runtimeChanged=registered, wordRoots=15, n3FoundationRoots=2, n2Roots=13,
                   wordContexts=30, grammarFunctions=12, grammarContexts=72, referencePatterns=13,
                   readings=10, practiceReadings=8, assessments=2, readingQuestions=20,
                   passageChecks=passage_checks, annotatedOccurrences=sum(p['annotatedOccurrences'] for p in passage_checks),
                   reviewedOldAssociations=2, appliedOldAssociations=2 if registered else 0,
                   oldSourcesChecked=105, oldHeldoutLeaks=0,
                   independentLanguageReviews=0, nativeIOSCompiled=False)
    return composed, batches, summary


def check_sources():
    return source_batches()[2]


def check_prior_changes(current=None):
    actual = current if current is not None else json.loads((ROOT / RESOURCE).read_text())
    later = None
    if (ROOT / 'content/source-checks/n2-narration-bridge.json').exists():
        from check_narration_bridge import check_prior_changes as check_narration
        later = check_narration(actual)
        actual = json.loads(handoff_data(RESOURCE))
    ledger = json.loads((ROOT / 'content/source-checks/n2-possibility-chapter.json').read_text())
    expected, batches, summary = source_batches()
    assert summary['registered'] is True
    assert (ledger['baselineCommit'], ledger['baselineRuntimeSHA256']) == (BASELINE, BASELINE_SHA256)
    assert actual == expected, 'Possibility chapter or historical content differs from reconstruction'
    assert sha(handoff_data(RESOURCE)) == ledger['runtimeSHA256']
    assert ledger['manuscripts'] == FILES and ledger['manifestAdditions'] == manifest_additions()
    for name in FILES:
        assert sha(source_path(name).read_bytes()) == ledger['newSourceSHA256'][name]
    assert set(ledger['reviewSHA256']) == {'content/staging/' + name for name in REVIEW_FILES + [REFERENCES]}
    for name, digest in ledger['reviewSHA256'].items():
        assert sha((ROOT / name).read_bytes()) == digest
    for record, batch in zip(manifest_additions(), batches):
        assert json.loads((ROOT / 'content/batches' / record['batch']).read_text()) == batch
    review = json.loads((STAGING / REVIEW_FILES[0]).read_text())
    assert ledger['oldSourceInputSHA256'] == review['oldSourceSHA256']
    words_review = json.loads((STAGING / REVIEW_FILES[1]).read_text())
    assert ledger['reviewedOldSentenceIDs'] == [c['sentenceID'] for c in words_review['reviewedOldAssociations']]
    keys = ['items', 'sentences', 'exercises', 'lessons', 'readings', 'introModules', 'learningRules']
    assert ledger['newIDs'] == {key: [v['id'] for b in batches for v in b.get(key, [])] for key in keys}
    return dict(baselineCommit=BASELINE, oldSourcesChecked=105, changedAssociations=2,
                newRoots=15, n2Roots=13, newGrammar=12, newReadings=10,
                oldCollectionsPreservedExceptReviewedLinks=True,
                subsequentNarrationVerified=later is not None)


if __name__ == '__main__':
    result = dict(source=check_sources())
    if result['source']['registered']:
        result['compatibility'] = check_prior_changes()
    print(json.dumps(result, ensure_ascii=False))
