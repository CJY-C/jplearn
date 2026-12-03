#!/usr/bin/env python3
"""Reconstruct restriction/exception functions, word senses and heldout readings.

Checks explicit authored evidence, lexical bindings and unchanged history. This
is not exhaustive segmentation, independent Japanese review or native iOS QA.
"""
import argparse
from collections import Counter
import copy
from functools import lru_cache
import gzip
import hashlib
import io
import json
import re
import subprocess
import tarfile
import xml.etree.ElementTree as ET

from build_content import ROOT, validate
from compile_words import compile_manuscript as compile_words
from compile_grammar import RUBY, compile_manuscript as compile_grammar
from compile_readings import compile_manuscript as compile_readings
from word_links import kana, lexical_words, resolve_word, word_lookup

BASELINE = '862fa238d4a1b704ca8c0f3980c5fdb2d1150974'
BASELINE_SHA256 = '514d78eb6dd32a7dcb633926cad9a15f3961324f9b4694e55a9ce32f205826e2'
RESOURCE = 'Sources/LearningCore/Resources/foundation.json'
FILES = ['n2-restriction-reading-words.tsv', 'n2-restriction-and-exceptions.tsv',
         'n2-restriction-and-exceptions-readings.tsv']
ENTRIES = [dict(kind=kind, source=name, batch=f'{122+n:03}-' + name.removesuffix('.tsv') + '.json')
           for n, (kind, name) in enumerate(zip(['word', 'grammar', 'reading'], FILES))]
REVIEW = 'content/staging/n2-restriction-review.json'
WORD_REVIEW = 'content/staging/n2-restriction-word-review.json'
REFERENCES = 'content/staging/n2-restriction-references.json'
LEDGER = ROOT / 'content/source-checks/n2-restriction-chapter.json'
IDS = [f'rn26{n:02}' for n in range(1, 11)]
GIDS = [f'gn2g{n:03}' for n in range(1, 13)]
COLLECTIONS = ['items', 'sentences', 'exercises', 'lessons', 'readings', 'introModules', 'learningRules']


def sha(value):
    return hashlib.sha256(value).hexdigest()


@lru_cache(maxsize=None)
def previous(path):
    return subprocess.check_output(['git', 'show', BASELINE + ':' + path], cwd=ROOT)


@lru_cache(maxsize=1)
def handoff_checkpoint():
    path = ROOT / 'content/source-checks/n2-nature-vocabulary.json'
    if not path.exists():
        return None
    from check_n2_nature import check_prior_changes as check_nature
    ledger = json.loads(path.read_text())
    assert (ledger['baselineCommit'], ledger['baselineRuntimeSHA256']) == (
        '94fc28967dd75597ae67ceadcbddc9da52a528a5',
        '2d79d7d82d9d4048e9d72e4a43c7f3d0c3df1c0fc86b5cdf1faf8e711178bda5')
    check_nature()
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
    return {value[i:i+20] for i in range(len(value)-19)}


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
                senses=[dict(ordinal=i+1, pos=[x.text for x in s.findall('pos')],
                             spellings=[x.text for x in s.findall('stagk')], readings=[x.text for x in s.findall('stagr')],
                             notes=[x.text for x in s.findall('s_inf')],
                             glosses=[g.text for g in s.findall('gloss')
                                      if g.get('{http://www.w3.org/XML/1998/namespace}lang', 'eng') == 'eng'])
                        for i, s in enumerate(entry.findall('sense'))])
        entry.clear()
    for fact in review['wordEntries']:
        source = found[fact['entryID']]
        assert (source['spellings'], source['readings']) == (fact['spellings'], fact['readingFacts'])
        assert [s for s in source['senses'] if s['ordinal'] in fact['senseOrdinals']] == fact['selectedSenseFacts']
    return dict(dictionaryEntriesChecked=len(wanted), gzipSHA256=review['dictionary']['gzipSHA256'])


@lru_cache(maxsize=1)
def source_review():
    review = json.loads((ROOT / REVIEW).read_text())
    wr = json.loads((ROOT / WORD_REVIEW).read_text())
    registered = review['registered']
    assert isinstance(registered, bool) and wr['registered'] == registered
    for meta in [review, wr]:
        assert (meta['baselineCommit'], meta['baselineResourceSHA256']) == (BASELINE, BASELINE_SHA256)
        assert (meta['independentLanguageReviews'], meta['nativeIOSCompiled']) == (0, False)
    assert sha(previous(RESOURCE)) == BASELINE_SHA256
    before = json.loads(previous(RESOURCE))
    old_sources = {}
    with tarfile.open(fileobj=io.BytesIO(subprocess.check_output(['git', 'archive', BASELINE, 'content/authoring'], cwd=ROOT))) as stream:
        for member in stream.getmembers():
            if member.isfile():
                content = stream.extractfile(member).read()
                assert (ROOT / member.name).read_bytes() == content, ('Historical manuscript changed', member.name)
                old_sources[member.name] = sha(content)
    assert len(old_sources) == review['previousAuthoringFilesChecked'] == 120
    assert sha(json.dumps(old_sources, sort_keys=True).encode()) == review['previousAuthoringIndexSHA256']
    assert {name: sha(source_path(name).read_bytes()) for name in FILES} == review['manuscriptsSHA256']
    assert all(source_path(name).parent == ROOT / ('content/authoring' if registered else 'content/staging') for name in FILES)
    assert sha(source_path(FILES[0]).read_bytes()) == wr['manuscriptSHA256']
    assert sha((ROOT / WORD_REVIEW).read_bytes()) == review['wordReviewSHA256']
    assert sha((ROOT / REFERENCES).read_bytes()) == review['referencesSHA256']
    refs = json.loads((ROOT / REFERENCES).read_text())
    assert refs['bundledFullTexts'] is False and refs['copiedSourceExamples'] is False
    assert refs['independentLanguageReviews'] == 0
    assert [r['id'] for r in refs['references']] == ['ninjalrestriction2001', 'jpflimitation', 'jpfregardless',
        'jpfquestionless', 'bunproexclude', 'bunproinclusion', 'bunproaside', 'bunproputaside']
    assert all(r['checkedScope'] == r['attribution'] and r['url'].startswith('https://') for r in refs['references'])
    assert (refs['sourceScope'][-1]['providerLevel'], refs['sourceScope'][-1]['projectReferenceLevel']) == ('N1', 'N2')
    assert not {r['id'] for r in before['references']} & {r['id'] for r in refs['references']}
    index = copy.deepcopy(before)
    index['references'] += refs['references']
    wb = compile_words(source_path(FILES[0]), index)
    for key, values in wb.items():
        index[key] += values
    gb, coverage = compile_grammar(source_path(FILES[1]), index)
    for key, values in gb.items():
        index[key] += values
    rb = compile_readings(source_path(FILES[2]), index)
    for key, values in rb.items():
        index[key] += values
    assert [w['id'] for w in wb['items']] == [f'vn2m{n:03}' for n in range(1, 5)]
    assert [g['id'] for g in gb['items']] == GIDS
    assert [r['id'] for r in rb['readings']] == IDS
    assert (len(wb['sentences']), len(wb['exercises']), len(wb['lessons'])) == (8, 4, 1)
    assert (len(gb['sentences']), len(gb['exercises']), len(gb['lessons'])) == (72, 72, 12)
    assert coverage['ni-kagitte'] == ['gn2g002', 'gn2g003']
    assert coverage['ni-kagiri'] == ['gn2g001'] and coverage['ni-kagiru'] == ['gn2g004']
    assert coverage['ni-kakawarazu'] == coverage['o-towazu'] == ['gn2g007']
    assert coverage['wa-tomokaku'] == coverage['wa-sateoki'] == ['gn2g012']
    assert len(coverage) == 13
    items, sentences = {i['id']: i for i in index['items']}, {s['id']: s for s in index['sentences']}
    facts = {f['itemID']: f for f in wr['wordEntries']}
    assert facts.keys() == {w['id'] for w in wb['items']}
    assert wr['dictionary']['distributionDate'] == '2026-11-16'
    assert wr['dictionary']['gzipSHA256'] == '96baa24218c052fef29de6d0f6fdb1aa35070ca5215f71580b62e8d03b671d36'
    assert wr['levelReference']['commit'] == '0d1d3410bec90bd4098a7c72de820543cb4f707c'
    for word in wb['items']:
        fact = facts[word['id']]
        assert (word['text'], word['reading'], word['meaning'], word['partOfSpeech'], word['level'], word['jmdictEntryID']) == (
            fact['text'], fact['primaryReading'], fact['authoredMeaning'], fact['authoredPartOfSpeech'], fact['level'], fact['entryID'])
        assert word['text'] in fact['spellings'] and len(fact['readingFacts']) == 1
        assert kana(fact['readingFacts'][0]['reading']) == word['reading']
        assert not fact['readingFacts'][0]['restrictions'] and not fact['readingFacts'][0]['information']
        assert {s['ordinal'] for s in fact['selectedSenseFacts']} == set(fact['senseOrdinals'])
        owners = [w['id'] for w in lexical_words(before['items'])
                  if w.get('jmdictEntryID') == fact['entryID'] or w['text'] == fact['text']]
        assert owners == fact['existingRootIDs'] == [] and fact['newRootCredit'] is True
        if word['text'] == '昼夜':
            assert fact['referenceFacts'] == [] and fact['levelDecision'] == 'Unlisted: project reading prerequisite'
        else:
            assert any(r['level'] == 'N2' and r['jmdict_id'] == fact['entryID'] for r in fact['referenceFacts'])
        choices = next(e for e in wb['exercises'] if e['targetID'] == word['id'])['choices']
        assert Counter(choices) == Counter([word['meaning']] + fact['authoredDistractors'])
    assert facts['vn2m003']['senseOrdinals'] == [2], 'Academic year must not substitute for school grade'
    assert facts['vn2m002']['primaryReading'] == 'ちゅうや'
    assert all(not word.get('lexemeID') and not word.get('acceptedReadings') for word in wb['items'])
    lookup = word_lookup(index['items'])
    annotations, bound = [], []
    for name in FILES:
        for line in source_path(name).read_text().splitlines():
            row = line.split('\t')
            if row[0] not in ['E', 'C', 'S']:
                continue
            markup = row[4] if row[0] == 'S' else row[3]
            assert not re.search(r'[ァ-ヺ]', RUBY.sub('', markup)), 'Unannotated loanword bypasses readiness'
            for n, (surface, reading, lemma) in enumerate(RUBY.findall(markup)):
                if lemma == '-':
                    matches = [f for f in review['boundGrammarAnnotations'] if [f[k] for k in
                               ['source', 'targetID', 'key', 'surface', 'reading', 'annotationIndex']] == [name, row[1], row[2], surface, reading, n]]
                    assert len(matches) == 1 and items[matches[0]['grammarID']]['kind'] == 'grammar'
                    if row[0] == 'S':
                        assert matches[0]['grammarID'] in next(r for r in rb['readings'] if r['id'] == row[1])['grammarIDs']
                    bound += matches
                else:
                    owner = resolve_word(lookup, surface, reading, lemma or None)
                    assert owner and lemma != '?', (row[:3], surface, reading)
                    annotations.append([row[1], row[2], n, owner['id']])
    assert bound == review['boundGrammarAnnotations'] and len(bound) == 84
    assert sha(json.dumps(annotations, ensure_ascii=False).encode()) == review['lexicalAnnotationsSHA256']
    assert review['unknownAnnotations'] == []
    contrast = [f for f in bound if (f['targetID'], f['key']) == ('gn2g004', 'f')]
    assert [(f['annotationIndex'], f['grammarID']) for f in contrast] == [(4, 'gn2g004'), (11, 'gn2g001')]
    assert not any(f['targetID'] == 'rn2605' and f['key'] == 'b' and f['surface'] == '除' for f in bound)
    for binding in review['semanticBindings']:
        assert binding['reason'] and all(items[i]['kind'] == 'word' for i in [binding['itemID']] + binding['notItemIDs'])
        targets = [s for s in sentences[binding['sentenceID']]['segments'] if s['text'] == binding['surface']]
        assert targets and all(s['itemID'] == binding['itemID'] for s in targets)
    assert Counter(e['targetID'] for e in gb['exercises']) == Counter({gid: 6 for gid in GIDS})
    assert '判断しないに限る' in text(sentences['sgn2g004d'])
    assert 'に過ぎず' in text(sentences['sgn2g009f'])
    # The variants are exercised, not merely mentioned in an explanation.
    for gid, forms in {'gn2g006': ['を除いて', 'を除き', 'を除く'], 'gn2g007': ['にかかわらず', 'にかかわりなく', 'を問わず', 'は問わず'],
                       'gn2g011': ['はもちろん', 'はもとより'], 'gn2g012': ['はともかく', 'はともかくとして', 'はさておき', 'はさておいて']}.items():
        contexts = [text(sentences[sid]) for sid in items[gid]['exampleSentenceIDs']]
        assert all(any(form in t for t in contexts) for form in forms), gid
    checks, ordinary_grammar = [], set()
    for passage in rb['readings']:
        rid = passage['id']
        assert passage['purpose'] == ('practice' if rid in IDS[:8] else 'assessment')
        assert passage['level'] == 'N2' and not passage.get('properNames')
        assert (len(passage['sentenceIDs']), len(passage['paragraphs']), len(passage['questions'])) == (6, 2, 2)
        assert all(len(p['sentenceIDs']) == 3 for p in passage['paragraphs'])
        assert all(v.get('itemID') and not v.get('properName') for v in passage['vocabulary'])
        witnesses = review['grammarWitnesses'][rid]
        assert witnesses.keys() == set(passage['grammarIDs'])
        for gid, witness in witnesses.items():
            assert witness['interpretation'] and items[gid]['kind'] == 'grammar'
            assert witness['sentenceID'] in passage['sentenceIDs'] and witness['text'] in text(sentences[witness['sentenceID']])
        if passage['purpose'] == 'practice':
            ordinary_grammar.update(witnesses)
        for question in passage['questions']:
            fact = review['questionEvidence'][question['id']]
            assert fact['answer'] == question['choices'][question['answerIndex']]
            assert fact['reasoning'] == question['explanation'] and fact['ability'] == question['ability']
            assert fact['evidenceSentenceIDs'] == question['evidenceSentenceIDs']
            assert Counter(fact['rejectedInferences']) == Counter(c for n, c in enumerate(question['choices']) if n != question['answerIndex'])
            assert len(fact['anchors']) >= 2 and len({f['sentenceID'] for f in fact['anchors']}) >= 2
            assert max(map(len, question['choices'])) <= 42, 'Keep SE3 choices concise'
            for anchor in fact['anchors']:
                assert anchor['sentenceID'] in question['evidenceSentenceIDs'] and anchor['text'] in text(sentences[anchor['sentenceID']])
        body = ''.join(text(sentences[sid]) for sid in passage['sentenceIDs'])
        count = len(re.findall(r'[一-龯ぁ-ゖァ-ヺ]', body))
        assert 500 <= count <= 750
        checks.append(dict(id=rid, purpose=passage['purpose'], japaneseCharacters=count, blocks=6, paragraphs=2, questions=2,
                           occurrences=len(passage['vocabulary']), unknownOccurrences=0))
    assert checks == review['passageChecks'] and set(GIDS) <= ordinary_grammar
    assert len(review['questionEvidence']) == 20 and sum(map(len, review['grammarWitnesses'].values())) == 53
    old_sentences = {s['id']: s for s in before['sentences']}
    def bodies(passages, by_id):
        return [''.join(text(by_id[sid]) for sid in r['sentenceIDs']) for r in passages]
    old_heldout = [r for r in before['readings'] if r.get('purpose') == 'assessment']
    assert len(old_heldout) == 81
    protected = set().union(*(fragments(t) for t in bodies(old_heldout, old_sentences)))
    new_texts = [text(s) for batch in [wb, gb] for s in batch['sentences']] + bodies(rb['readings'], sentences)
    assert all(not fragments(t) & protected for t in new_texts), 'Old assessment exposed in new training or assessment'
    training = [text(s) for s in before['sentences']] + bodies(before['readings'], old_sentences) + new_texts[:-2]
    for passage in rb['readings'][-2:]:
        others = training + bodies([r for r in rb['readings'][-2:] if r['id'] != passage['id']], sentences)
        assert not fragments(bodies([passage], sentences)[0]) & set().union(*(fragments(t) for t in others)), 'New assessment repeats training'
    heldout = {sid for r in rb['readings'][-2:] for sid in r['sentenceIDs']}
    assert all(not heldout.intersection(i.get('exampleSentenceIDs', [])) for i in index['items'])
    assert all(e['sentenceID'] not in heldout for e in index['exercises'])
    assert all(l.get('readingID') not in IDS[-2:] and not heldout.intersection(l['sentenceIDs']) for l in index['lessons'])
    assert {l['readingID'] for l in gb['lessons']} == set(IDS[:8])
    validate(index)
    catalog = json.loads(previous('content/catalog.json'))
    catalog['references'] += refs['references']
    syllabus = json.loads(previous('content/syllabus.json'))
    for pattern, gids in coverage.items():
        assert 'N2:' + pattern not in syllabus['grammarCoverage']
        syllabus['grammarCoverage']['N2:' + pattern] = dict(itemIDs=gids, note='限定、例外与范围：六个原创语境及普通阅读中的明确用例；近义形式合组，多义分练。')
    manifest = json.loads(previous('content/manuscripts.json'))
    assert len(manifest['entries']) == 120
    manifest['entries'] += ENTRIES
    for name, meta in [('catalog.json', catalog), ('syllabus.json', syllabus), ('manuscripts.json', manifest)]:
        actual = handoff_data('content/' + name)
        assert (json.loads(actual) == meta if registered else actual == previous('content/' + name)), (name, 'Unexpected metadata change')
    for name in ['Version.xcconfig', 'content/manifest.json']:
        assert handoff_data(name) == previous(name)
    workflow = previous('.github/workflows/build.yml')
    marker = b'          python3 scripts/check_integration_bridge.py\n'
    assert workflow.count(marker) == 1
    updated = workflow.replace(marker, b'          python3 scripts/check_n2_restriction.py\n' + marker)
    assert handoff_data('.github/workflows/build.yml') == (updated if registered else workflow)
    actual = handoff_data(RESOURCE)
    assert (json.loads(actual) == index if registered else actual == previous(RESOURCE)), 'Runtime differs from exact reconstruction'
    combined = {k: [v for b in [wb, gb, rb] for v in b.get(k, [])] for k in COLLECTIONS}
    summary = dict(registered=registered, newRoots=4, newGrammarCards=12, grammarPatterns=13, grammarContexts=72,
                   newWordContexts=8, readings=10, practiceReadings=8, assessments=2, questions=20, lessons=13,
                   grammarWitnesses=53, annotatedOccurrences=sum(len(r['vocabulary']) for r in rb['readings']),
                   unknownOccurrences=0, boundAnnotations=84, oldSourcesChecked=120, oldHeldoutReadingsChecked=81,
                   oldHeldoutLeaks=0, fragmentCharacters=20, acrossBlockBoundaries=True, passageChecks=checks,
                   independentLanguageReviews=0, nativeIOSCompiled=False)
    return index, [wb, gb, rb], combined, summary


def check_sources():
    return source_review()[3]


def check_prior_changes(current=None):
    actual = current if current is not None else json.loads((ROOT / RESOURCE).read_text())
    later = None
    if (ROOT / 'content/source-checks/n2-nature-vocabulary.json').exists():
        from check_n2_nature import check_prior_changes as check_nature
        later = check_nature(actual)
        actual = json.loads(handoff_data(RESOURCE))
    expected, batches, combined, summary = source_review()
    assert summary['registered'] is True
    assert actual == expected, 'Restriction chapter or historical course differs from reconstruction'
    ledger = json.loads(LEDGER.read_text())
    assert (ledger['baselineCommit'], ledger['baselineRuntimeSHA256']) == (BASELINE, BASELINE_SHA256)
    assert sha(handoff_data(RESOURCE)) == ledger['runtimeSHA256']
    assert ledger['manuscripts'] == FILES and ledger['manifestAdditions'] == ENTRIES
    assert ledger['newSourceSHA256'] == {name: sha(source_path(name).read_bytes()) for name in FILES}
    assert ledger['reviewSHA256'] == {name: sha((ROOT / name).read_bytes()) for name in [REVIEW, WORD_REVIEW, REFERENCES]}
    assert ledger['previousAuthoringIndexSHA256'] == json.loads((ROOT / REVIEW).read_text())['previousAuthoringIndexSHA256']
    assert ledger['newIDs'] == {k: [v['id'] for v in combined[k]] for k in COLLECTIONS}
    for entry, batch in zip(ENTRIES, batches):
        assert json.loads((ROOT / 'content/batches' / entry['batch']).read_text()) == batch
    return dict(baselineCommit=BASELINE, oldSourcesChecked=120, newRoots=4, newReadings=10, newGrammar=12,
                changedOldAssociations=0, allOldCollectionsPreserved=True, versionUnchanged=True,
                subsequentNatureVocabularyVerified=bool(later))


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
