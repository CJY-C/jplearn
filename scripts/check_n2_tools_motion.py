#!/usr/bin/env python3
"""Audit scoped word meanings and reconstruct the tools/motion vocabulary batch.

Counts cover authored annotations. They do not imply exhaustive tokenization,
independent Japanese review, learner mastery or native iOS validation.
"""
import argparse
from collections import Counter
import copy
from functools import lru_cache
import gzip
import hashlib
import io
import json
from pathlib import Path
import subprocess
from release_runtime import course_source
import tarfile
import xml.etree.ElementTree as ET

from build_content import ROOT, COLLECTIONS, validate
from check_n2_body import primary_entry
import check_n2_contrast as contrast
from compile_grammar import RUBY
from compile_readings import markup_sentence
from compile_words import compile_manuscript
from word_links import kana, lexical_words, word_lookup

BASELINE = 'e542d32324293580d9394572a1de45ccb3835f5e'
RESOURCE = 'Sources/LearningCore/Resources/foundation.json'
RESOURCE_SHA256 = 'a8581e16a3343e6ec24776d01525e5ec5b41e751661c574ef586df6711494171'
SOURCE = 'n2-tools-motion-and-description.tsv'
REVIEW = 'content/staging/n2-tools-motion-review.json'
REFERENCES = 'content/staging/n2-tools-motion-references.json'
LEDGER = 'content/source-checks/n2-tools-motion-vocabulary.json'
LEGACY = 'content/staging/n2-context-and-mediation-review.json'
ENTRY = dict(kind='word', source=SOURCE, batch='141-n2-tools-motion-and-description.json')
SNAPSHOT = dict(throughSource='n2-basis-response-readings.tsv',
                wordSourcesThrough='n3-basis-response-prerequisites.tsv')
IDS = [f'vn2s{i:03}' for i in range(1, 77)]
GIKUN = 'gikun (meaning as reading) or jukujikun (special kanji reading)'


def sha(data):
    return hashlib.sha256(data).hexdigest()


@lru_cache(maxsize=None)
def previous(path):
    return subprocess.check_output(['git', 'show', BASELINE + ':' + path], cwd=ROOT)


@lru_cache(maxsize=1)
def old_content():
    data = subprocess.check_output(['git', 'archive', BASELINE, 'content'], cwd=ROOT)
    with tarfile.open(fileobj=io.BytesIO(data)) as archive:
        return {m.name: archive.extractfile(m).read() for m in archive.getmembers() if m.isfile()}


@lru_cache(maxsize=1)
def production_paths():
    paths = subprocess.check_output(['git', 'ls-tree', '-r', '--name-only', BASELINE,
                                     'App', 'Sources', 'project.yml', 'Version.xcconfig', 'Package.swift'],
                                    cwd=ROOT, text=True).splitlines()
    return {p for p in paths if p.endswith('.swift') or p in ['project.yml', 'Version.xcconfig', 'Package.swift']}


def source_path():
    paths = [ROOT / 'content' / folder / SOURCE for folder in ['staging', 'authoring']]
    assert sum(p.exists() for p in paths) == 1, 'Keep exactly one word manuscript'
    return next(p for p in paths if p.exists())


def read_review():
    return json.loads((ROOT / REVIEW).read_text())


def plain(sentence):
    return ''.join(s['text'] for s in sentence['segments'])


def fragments(text):
    return {text[i:i + 20] for i in range(len(text) - 19)}


def expected_manifest():
    manifest = json.loads(previous('content/manuscripts.json'))
    manifest['entries'].append(ENTRY)
    manifest['vocabularySnapshots'].append(SNAPSHOT)
    return manifest


def expected_workflow():
    workflow = previous('.github/workflows/build.yml')
    marker = b'          python3 scripts/check_n2_basis_response.py\n'
    assert workflow.count(marker) == 1
    return workflow.replace(marker, b'          python3 scripts/check_n2_tools_motion.py\n' + marker)


def check_selected_dictionary(review, batch, before):
    facts = review['wordEntries']
    assert [f['itemID'] for f in facts] == IDS
    assert len(review['dictionaryEntries']) == 75
    words = {w['id']: w for w in batch['items']}
    old_words = lexical_words(before['items'])
    for fact in facts:
        word = words[fact['itemID']]
        entry = review['dictionaryEntries'][str(fact['entryID'])]
        assert entry['entryID'] == fact['entryID'] == word['jmdictEntryID']
        assert (word['text'], word['reading'], word['meaning'], word['partOfSpeech'], word['level']) == (
            fact['text'], fact['primaryReading'], fact['authoredMeaning'], fact['authoredPartOfSpeech'], 'N2')
        assert word.get('acceptedReadings', []) == fact['acceptedReadings']
        assert word.get('lexemeID') == fact['lexemeID']
        assert word.get('readingOwnerID') == fact['readingOwnerID']
        assert fact['newRootCredit'] == (fact['lexemeID'] is None)
        spellings = [s for s in entry['spellings'] if s['text'] == word['text']]
        assert spellings or any(kana(r['reading']) == kana(word['text']) for r in entry['readings'])
        assert all(not s['information'] for s in spellings), ('Unreviewed spelling', word['id'])
        selected = [s for s in entry['senses'] if s['ordinal'] in fact['senseOrdinals']]
        assert selected == fact['selectedSenseFacts'] and len(selected) == len(fact['senseOrdinals'])
        assert all(not s['spellings'] or word['text'] in s['spellings'] for s in selected)
        assert all(set(s['misc']) <= {'abbreviation', 'word usually written using kana alone'}
                   and not s['dialect'] for s in selected)
        assert [r['reading'] for r in fact['readingSources']] == [word['reading']] + fact['acceptedReadings']
        for source in fact['readingSources']:
            permitted = {GIKUN} if word['id'] == 'vn2s071' else set()
            # A search-only spelling can normalize to the same sound as the
            # ordinary form. Select attested reading records without treating
            # that orthographic flag as a ban on typing the same sound.
            readings = [r for r in entry['readings'] if kana(r['reading']) == source['reading']
                        and (not r['restrictions'] or word['text'] in r['restrictions'])
                        and set(r['information']) <= permitted]
            assert readings == source['readingFacts'] and readings
            assert source['entryID'] == entry['entryID'] and source['senseOrdinals'] == fact['senseOrdinals']
            assert all(set(r['information']) <= permitted for r in readings), ('Flagged reading', word['id'])
            assert all(not s['readings'] or any(r['reading'] in s['readings'] for r in readings) for s in selected)
        assert fact['referenceFacts'] and all(r['level'] == 'N2' and r['jmdict_id'] == entry['entryID']
                                            for r in fact['referenceFacts'])
        assert any(kana(r['reading']) == word['reading'] for r in fact['referenceFacts'])
        if word.get('lexemeID'):
            assert (word['id'], word['lexemeID'], word['readingOwnerID']) == ('vn2s076', 'vn2s010', 'vn2s010')
            assert fact['senseOrdinals'] == [2]
        else:
            forms = {kana(s['text']) for s in entry['spellings']} | {kana(r['reading']) for r in entry['readings']}
            aliases = forms | {v + 'する' for v in forms} | {p + v for p in ['お', 'ご', '御'] for v in forms}
            assert not any(old.get('jmdictEntryID') == entry['entryID'] or kana(old['text']) in aliases
                           for old in old_words), ('Existing family duplicated', word['id'])
        assert len(word['exampleSentenceIDs']) == 2 and word['exampleSentenceIDs'] == fact['exampleSentenceIDs']
        assert fact['usageNote'] in word['explanation']
        assert not word.get('readingCue') or word['reading'] not in kana(word['readingCue']), 'Pre-answer cue gives reading'
        pos = {p for s in selected for p in s['pos']}
        if '自动词' in word['partOfSpeech']:
            assert 'intransitive verb' in pos
        if '他动词' in word['partOfSpeech']:
            assert 'transitive verb' in pos
    assert sum(f['newRootCredit'] for f in facts) == 75
    assert next(f for f in facts if f['itemID'] == 'vn2s010')['senseOrdinals'] == [1]
    assert next(f for f in facts if f['itemID'] == 'vn2s043')['acceptedReadings'] == ['しょう']
    assert next(f for f in facts if f['itemID'] == 'vn2s071')['primaryReading'] == 'さすが'
    assert next(f for f in facts if f['itemID'] == 'vn2s075')['senseOrdinals'] == [1]
    return 75


def check_context_isolation(before, sentences):
    old_sentences = {s['id']: s for s in before['sentences']}
    heldout = [r for r in before['readings'] if r.get('purpose') == 'assessment']
    protected = set().union(*(fragments(''.join(plain(old_sentences[s]) for s in r['sentenceIDs'])) for r in heldout))
    for sentence in sentences:
        assert not fragments(plain(sentence)) & protected, ('Heldout fragment reused', sentence['id'])
    texts = [plain(s) for s in sentences]
    assert len(texts) == len(set(texts)), 'Repeated new context'
    assert not set(texts) & {plain(s) for s in before['sentences']}, 'Old context reused'
    return len(heldout)


def inspect_batch(before, batch, review):
    assert [w['id'] for w in batch['items']] == IDS
    assert (len(batch['sentences']), len(batch['exercises']), len(batch['lessons'])) == (152, 76, 15)
    roots = check_selected_dictionary(review, batch, before)
    protected_count = check_context_isolation(before, batch['sentences'])
    seed = copy.deepcopy(before)
    for key in COLLECTIONS:
        seed[key] += batch.get(key, [])
    lookup = word_lookup(seed['items'])
    sentences = {s['id']: s for s in batch['sentences']}
    bindings, exclusions, occurrences = [], [], 0
    teachers = {v['id'] for v in before['items']} | {r['id'] for r in before['learningRules']}
    for line in source_path().read_text().splitlines():
        row = line.split('\t')
        if row[0] != 'E':
            continue
        sid = 's' + row[1] + row[2]
        segments, words = markup_sentence(row[3], lookup)
        assert all(w['itemID'] for w in words), ('Untaught lexical occurrence', sid)
        assert segments == sentences[sid]['segments'], ('Incorrect semantic binding', sid)
        assert sentences[sid]['translation'] == row[4], ('Changed translation', sid)
        occurrences += len(words)
        bindings += [dict(sentenceID=sid, surface=s['text'], reading=s['reading'], itemID=s['itemID'])
                     for s in segments if s['itemID']]
        exclusions += [dict(sentenceID=sid, text=t, reading=r) for t, r, lemma in RUBY.findall(row[3]) if lemma == '-']
    assert bindings == review['approvedLexicalBindings'], 'Unreviewed lexical bindings'
    assert occurrences == review['annotatedOccurrences']
    assert exclusions == [{k: e[k] for k in ['sentenceID', 'text', 'reading']} for e in review['nonlexicalAnnotations']]
    assert all(e['taughtBy'] in teachers and e['reason'] for e in review['nonlexicalAnnotations'])
    assert len(exclusions) == 9 and Counter(e['taughtBy'] for e in review['nonlexicalAnnotations']) == {'rulenum': 8, 'gn419': 1}
    for fact in review['semanticBindings']:
        parts = [s for s in sentences[fact['sentenceID']]['segments'] if s['text'] == fact['surface']]
        assert any(s['itemID'] == fact['itemID'] for s in parts), ('Incorrect semantic binding', fact)
        assert not any(s['itemID'] in fact['forbiddenItemIDs'] for s in parts), fact
    assert len(review['semanticBindings']) >= 30
    facts = {f['itemID']: f for f in review['wordEntries']}
    for q in batch['exercises']:
        f = facts[q['targetID']]
        assert q['skill'] == 'meaning' and q['sentenceID'] == f['exampleSentenceIDs'][1]
        assert len(q['choices']) == len(set(q['choices'])) == 3
        assert set(q['choices']) == {f['authoredMeaning'], *f['authoredDistractors']}
        assert q['choices'][q['answerIndex']] == f['authoredMeaning'], 'Incorrect word answer'
    return dict(registered=review['registered'], newN2Roots=roots, newMeaningTargets=76, additionalSenses=1,
                contexts=152, exercises=76, lessons=15, newReadings=0, annotatedOccurrences=occurrences,
                nonlexicalAnnotations=len(exclusions), unknownOccurrences=0, semanticBindings=len(review['semanticBindings']),
                oldHeldoutReadingsProtected=protected_count, oldHeldoutLeaks=0,
                independentLanguageReviews=0, nativeIOSCompiled=False)


@lru_cache(maxsize=1)
def source_review():
    review = read_review()
    assert type(review['registered']) is bool
    assert (review['baselineCommit'], review['baselineResourceSHA256']) == (BASELINE, RESOURCE_SHA256)
    assert sha(previous(RESOURCE)) == RESOURCE_SHA256
    assert (review['independentLanguageReviews'], review['nativeIOSCompiled'], review['copiedSourceExamples'],
            review['bundledFullDictionary']) == (0, False, False, False)
    assert review['dictionary']['gzipSHA256'] == '96baa24218c052fef29de6d0f6fdb1aa35070ca5215f71580b62e8d03b671d36'
    assert review['referenceCommit'] == '0d1d3410bec90bd4098a7c72de820543cb4f707c'
    assert review['sourceExampleIsolation'] == dict(referenceExamplesChecked=140, exactCopies=0,
                                                  twentyCharacterLeaks=0, sourceExamplesBundled=False)
    before = json.loads(previous(RESOURCE))
    refs = json.loads((ROOT / REFERENCES).read_text())
    assert (refs['independentLanguageReviews'], refs['copiedSourceExamples'], refs['bundledFullTexts']) == (0, False, False)
    assert {r['id'] for r in refs['references']} == {'narita1998numerals', 'minematsu2009numerals'}
    seed = copy.deepcopy(before)
    seed['references'] += refs['references']
    batch = compile_manuscript(source_path(), seed)
    summary = inspect_batch(before, batch, review)
    for key in COLLECTIONS:
        ids = {v['id'] for v in batch.get(key, [])}
        assert len(ids) == len(batch.get(key, [])) and not ids & {v['id'] for v in before[key]}
        seed[key] += batch.get(key, [])
        assert [v for v in seed[key] if v['id'] not in ids] == before[key], ('Old collection changed', key)
    validate(seed)
    assert review['numericScope']['newIntegerCards'] == 0
    assert review['numericScope']['newDerivedMasteryEvents'] is False
    return seed, batch, summary


@lru_cache(maxsize=1)
def expected_runtime():
    return (json.dumps(source_review()[0], ensure_ascii=False, indent=2) + '\n').encode()


def expected_metadata():
    catalog = json.loads(previous('content/catalog.json'))
    catalog['references'] += json.loads((ROOT / REFERENCES).read_text())['references']
    legacy = json.loads(previous(LEGACY))
    legacy['runtimeResourceSHA256'] = sha(expected_runtime())
    return {'content/manuscripts.json': expected_manifest(), 'content/catalog.json': catalog, LEGACY: legacy}


def expected_ledger():
    _, batch, summary = source_review()
    return dict(status='Registered original tools/motion vocabulary; independent language review0',
                baselineCommit=BASELINE, baselineRuntimeSHA256=RESOURCE_SHA256, runtimeSHA256=sha(expected_runtime()),
                manuscripts=[SOURCE], manifestAdditions=[ENTRY], vocabularySnapshot=SNAPSHOT,
                newSourceSHA256={SOURCE: sha(source_path().read_bytes())},
                reviewSHA256={p: sha((ROOT / p).read_bytes()) for p in [REVIEW, REFERENCES]},
                newIDs={key: [v['id'] for v in batch.get(key, [])] for key in COLLECTIONS},
                workflowSHA256=sha(expected_workflow()), summary=summary)


def check_history():
    review = read_review()
    assert source_path().parent == ROOT / 'content' / ('authoring' if review['registered'] else 'staging')
    expected = expected_metadata() if review['registered'] else {}
    for path, data in old_content().items():
        # The next chapter validates the live declarations before we check
        # the four amended files at the point this vocabulary was registered.
        if path in expected or path == 'content/syllabus.json':
            actual = contrast.old_content()[path]
        else:
            actual = (ROOT / path).read_bytes()
        assert (json.loads(actual) == expected[path] if path in expected else actual == data), ('Historical content changed', path)
    assert len(old_content()) == review['oldContentFilesPreserved']
    sources = {n: sha(data) for n, data in old_content().items() if n.startswith('content/authoring/') and n.endswith('.tsv')}
    assert len(sources) == review['previousAuthoringFilesChecked'] == 139
    assert sha(json.dumps(sources, sort_keys=True).encode()) == review['previousAuthoringIndexSHA256']
    assert review['manuscriptsSHA256'] == {SOURCE: sha(source_path().read_bytes())}
    assert set(review['oldRuntimeSourcesSHA256']) == production_paths()
    for path, expected_hash in review['oldRuntimeSourcesSHA256'].items():
        assert sha(course_source(path)) == expected_hash == sha(previous(path)), ('Runtime source changed', path)
    assert len(review['oldRuntimeSourcesSHA256']) == 37
    return len(old_content())


def check_sources():
    contrast.check_prior_changes()
    summary = source_review()[-1]
    check_history()
    return summary


def check_prior_changes(resource=None, workflow=None):
    contrast.check_prior_changes(resource=resource, workflow=workflow)
    index, batch, summary = source_review()
    count = check_history()
    actual = contrast.previous(RESOURCE)
    assert actual == expected_runtime() or json.loads(actual) == index, 'Tools/motion content differs from reconstruction'
    actual_workflow = (ROOT / '.github/workflows/build.yml').read_bytes() if workflow is None else workflow
    assert actual_workflow == expected_workflow(), 'Keep the manual workflow and all previous checks'
    assert json.loads((ROOT / LEDGER).read_text()) == expected_ledger()
    assert json.loads((ROOT / 'content/batches' / ENTRY['batch']).read_text()) == batch
    return dict(baselineCommit=BASELINE, allOldCollectionsPreserved=True, oldContentFilesPreserved=count,
                versionUnchanged=True, **summary)


def check_primary(path):
    review = read_review()
    assert sha(path.read_bytes()) == review['dictionary']['gzipSHA256']
    found = {}
    for _, entry in ET.iterparse(gzip.open(path, 'rb'), events=['end']):
        if entry.tag != 'entry':
            continue
        seq = entry.findtext('ent_seq')
        if seq in review['dictionaryEntries']:
            found[seq] = primary_entry(entry)
        entry.clear()
    assert found == review['dictionaryEntries'], 'Primary dictionary facts changed'
    return dict(dictionaryEntriesChecked=len(found), gzipSHA256=review['dictionary']['gzipSHA256'])


def check_reference_archive(path):
    review = read_review()
    assert sha(path.read_bytes()) == review['referenceArchiveSHA256']
    with tarfile.open(path) as archive:
        source = json.load(archive.extractfile(review['referenceArchiveMember']))
    indexed = {r['id']: r for r in source}
    selected = set()
    for fact in review['wordEntries']:
        for reference in fact['referenceFacts']:
            assert all(indexed[reference['id']][k] == v for k, v in reference.items())
            selected.add(reference['id'])
    assert len(selected) == 75
    examples = [e['ja'] for r in source if r['id'] in selected for e in r.get('examples', [])
                if isinstance(e, dict) and 'ja' in e]
    texts = [plain(s) for s in source_review()[1]['sentences']]
    protected = set().union(*(fragments(s) for s in examples))
    assert not set(texts) & set(examples)
    assert not set().union(*(fragments(s) for s in texts)) & protected
    assert len(examples) == review['sourceExampleIsolation']['referenceExamplesChecked']
    return dict(selectedReferenceFamiliesChecked=len(selected), referenceExamplesChecked=len(examples),
                copiedExamples=0, referenceArchiveSHA256=review['referenceArchiveSHA256'])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--jmdict', type=Path)
    parser.add_argument('--reference-archive', type=Path)
    args = parser.parse_args()
    result = dict(source=check_sources())
    if (ROOT / LEDGER).exists():
        result['compatibility'] = check_prior_changes()
    if args.jmdict:
        result['primary'] = check_primary(args.jmdict)
    if args.reference_archive:
        result['reference'] = check_reference_archive(args.reference_archive)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
