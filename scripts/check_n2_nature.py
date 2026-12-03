#!/usr/bin/env python3
"""Reconstruct the nature/materials vocabulary, selected senses and protected history.

This verifies the authored scope and bindings, not independent Japanese review,
complete Japanese segmentation, iOS execution or proficiency in original works.
"""
import argparse
from collections import Counter
import copy
from functools import lru_cache
import gzip
import hashlib
import io
import json
import subprocess
import tarfile
import xml.etree.ElementTree as ET

from build_content import ROOT, validate, COLLECTIONS
from compile_grammar import RUBY
from compile_readings import markup_sentence
from compile_words import compile_manuscript
from word_links import kana, validate_lexemes, word_lookup

BASELINE = '94fc28967dd75597ae67ceadcbddc9da52a528a5'
BASELINE_SHA256 = '2d79d7d82d9d4048e9d72e4a43c7f3d0c3df1c0fc86b5cdf1faf8e711178bda5'
RESOURCE = 'Sources/LearningCore/Resources/foundation.json'
FILES = ['n3-nature-prerequisites.tsv', 'n2-nature-prerequisites.tsv', 'n2-nature-and-materials.tsv']
ENTRIES = [dict(kind='word', source=name, batch=f'{125+n:03}-' + name.removesuffix('.tsv') + '.json')
           for n, name in enumerate(FILES)]
SNAPSHOT = dict(throughSource='n2-restriction-and-exceptions-readings.tsv',
                wordSourcesThrough='n2-restriction-reading-words.tsv')
REVIEW = 'content/staging/n2-nature-review.json'
REFERENCES = 'content/staging/n2-nature-references.json'
LEGACY_REPORT = 'content/staging/n2-context-and-mediation-review.json'
LEDGER = ROOT / 'content/source-checks/n2-nature-vocabulary.json'
IDS = [f'vn3y{n:03}' for n in range(1, 6)] + [f'vn2n{n:03}' for n in range(121, 129)] + [f'vn2n{n:03}' for n in range(1, 121)]


def sha(value):
    return hashlib.sha256(value).hexdigest()


@lru_cache(maxsize=None)
def previous(path):
    return subprocess.check_output(['git', 'show', BASELINE + ':' + path], cwd=ROOT)


@lru_cache(maxsize=1)
def handoff_checkpoint():
    path = ROOT / 'content/source-checks/n2-degree-chapter.json'
    if not path.exists():
        return None
    from check_n2_degree import check_prior_changes as check_degree
    ledger = json.loads(path.read_text())
    assert (ledger['baselineCommit'], ledger['baselineRuntimeSHA256']) == (
        '7d2154e0a514dd10a32e32bc826838103fb56853',
        '9df53ec511bc3a99be46645d1d8d133a9f2d64f527ab83a65488e287d1cfbd10')
    check_degree()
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
    review = json.loads((ROOT / REVIEW).read_text())
    assert sha(path.read_bytes()) == review['dictionary']['gzipSHA256']
    wanted = {w['entryID'] for w in review['wordEntries']}
    found = {}
    for _, entry in ET.iterparse(gzip.open(path, 'rb'), events=['end']):
        if entry.tag != 'entry':
            continue
        seq = int(entry.findtext('ent_seq'))
        if seq in wanted:
            found[seq] = dict(spellings=[x.text for x in entry.findall('k_ele/keb')],
                readings=[dict(reading=r.findtext('reb'), restrictions=[x.text for x in r.findall('re_restr')],
                               information=[x.text for x in r.findall('re_inf')]) for r in entry.findall('r_ele')],
                senses=[dict(ordinal=i+1, pos=[x.text for x in s.findall('pos')],
                             spellings=[x.text for x in s.findall('stagk')], readings=[x.text for x in s.findall('stagr')],
                             notes=[x.text for x in s.findall('s_inf')],
                             glosses=[g.text for g in s.findall('gloss')
                                      if g.get('{http://www.w3.org/XML/1998/namespace}lang', 'eng') == 'eng'])
                        for i, s in enumerate(entry.findall('sense'))])
        entry.clear()
    assert wanted == found.keys()
    for fact in review['wordEntries']:
        source = found[fact['entryID']]
        assert (source['spellings'], source['readings']) == (fact['spellings'], fact['readingFacts'])
        assert [s for s in source['senses'] if s['ordinal'] in fact['senseOrdinals']] == fact['selectedSenseFacts']
    return dict(dictionaryEntriesChecked=len(wanted), gzipSHA256=review['dictionary']['gzipSHA256'])


@lru_cache(maxsize=1)
def source_review():
    review = json.loads((ROOT / REVIEW).read_text())
    registered = review['registered']
    assert type(registered) is bool
    assert (review['baselineCommit'], review['baselineResourceSHA256']) == (BASELINE, BASELINE_SHA256)
    assert (review['independentLanguageReviews'], review['nativeIOSCompiled']) == (0, False)
    assert sha(previous(RESOURCE)) == BASELINE_SHA256
    before = json.loads(previous(RESOURCE))
    old_sources = {}
    with tarfile.open(fileobj=io.BytesIO(subprocess.check_output(['git', 'archive', BASELINE, 'content/authoring'], cwd=ROOT))) as stream:
        for member in stream.getmembers():
            if member.isfile():
                data = stream.extractfile(member).read()
                assert (ROOT / member.name).read_bytes() == data, ('Historical manuscript changed', member.name)
                old_sources[member.name] = sha(data)
    assert len(old_sources) == review['previousAuthoringFilesChecked'] == 123
    assert sha(json.dumps(old_sources, sort_keys=True).encode()) == review['previousAuthoringIndexSHA256']
    assert {name: sha(source_path(name).read_bytes()) for name in FILES} == review['manuscriptsSHA256']
    assert all(source_path(name).parent == ROOT / ('content/authoring' if registered else 'content/staging') for name in FILES)
    assert sha((ROOT / REFERENCES).read_bytes()) == review['referencesSHA256']
    refs = json.loads((ROOT / REFERENCES).read_text())
    assert (refs['bundledFullTexts'], refs['copiedSourceExamples'], refs['independentLanguageReviews']) == (False, False, 0)
    assert [r['id'] for r in refs['references']] == ['jmanaturevapor', 'tepconaturepower', 'jcacementmaterials', 'jcaconcretematerials', 'benessenaturevolume']
    assert refs['checkedScope'] == [dict(sourceID=r['id'], scope=r['attribution']) for r in refs['references']]
    assert not {r['id'] for r in before['references']} & {r['id'] for r in refs['references']}
    facts = review['wordEntries']
    assert [w['itemID'] for w in facts] == IDS
    assert len({w['entryID'] for w in facts}) == len(facts) == 133
    assert Counter(w['level'] for w in facts) == dict(N3=5, N2=128)
    seed = copy.deepcopy(before)
    seed['references'] += refs['references']
    for f in facts:
        accepted = [f['primaryReading']] + f['acceptedReadings']
        assert f['newRootCredit'] is True and f['existingRootIDs'] == []
        assert all(not s['spellings'] or f['text'] in s['spellings'] for s in f['selectedSenseFacts'])
        for reading in accepted:
            assert any(kana(r['reading']) == reading and not r['information'] and
                       (not r['restrictions'] or f['text'] in r['restrictions']) for r in f['readingFacts']), (f['itemID'], reading)
            assert any(not s['readings'] or reading in map(kana, s['readings']) for s in f['selectedSenseFacts'])
        assert [s['ordinal'] for s in f['selectedSenseFacts']] == f['senseOrdinals']
        if f['text'] == '工程':
            assert f['referenceFacts'] == [] and 'Unlisted' in f['levelDecision']
        else:
            assert f['referenceFacts'] and all((r['word'], r['jmdict_id'], r['level']) == (f['text'], f['entryID'], f['level']) for r in f['referenceFacts'])
        for old in before['items']:
            if old['kind'] != 'word':
                continue
            assert old.get('jmdictEntryID') != f['entryID']
            assert old['text'] not in (f['spellings'] or [r['reading'] for r in f['readingFacts']]), (f['text'], old['id'])
        seed['items'].append(dict(id=f['itemID'], kind='word', text=f['text'], reading=f['primaryReading'],
                                 acceptedReadings=f['acceptedReadings'], meaning=f['authoredMeaning'], jmdictEntryID=f['entryID']))
    validate_lexemes(seed['items'])
    batches = [compile_manuscript(source_path(name), seed) for name in FILES]
    combined = {key: [v for batch in batches for v in batch.get(key, [])] for key in COLLECTIONS}
    assert [w['id'] for w in combined['items']] == IDS
    assert (len(combined['sentences']), len(combined['exercises']), len(combined['lessons'])) == (266, 133, 28)
    items = {i['id']: i for i in combined['items']}
    for f in facts:
        w = items[f['itemID']]
        assert (w['text'], w['reading'], w['meaning'], w['partOfSpeech'], w['level']) == (
            f['text'], f['primaryReading'], f['authoredMeaning'], f['authoredPartOfSpeech'], f['level'])
        assert w['jmdictEntryID'] == f['entryID'] and w.get('acceptedReadings', []) == f['acceptedReadings']
        assert not w.get('lexemeID') and not w.get('readingOwnerID') and len(w['exampleSentenceIDs']) == 2
        assert any(c['sourceID'] == 'jmdict' and c['status'] == 'sourceChecked' for c in w['citations'])
        exercise = next(e for e in combined['exercises'] if e['targetID'] == f['itemID'])
        assert set(exercise['choices']) == {f['authoredMeaning'], *f['authoredDistractors']}
        assert len(set(exercise['choices'])) == 3 and exercise['choices'][exercise['answerIndex']] == f['authoredMeaning']
    index = copy.deepcopy(before)
    index['references'] += refs['references']
    for key in COLLECTIONS:
        index[key] += combined[key]
    stage = {s['id'].upper(): i for i, s in enumerate(index['stages'])}
    index['lessons'].sort(key=lambda lesson: stage[lesson['level']])
    validate(index)
    for key in COLLECTIONS:
        new_ids = {v['id'] for v in combined[key]}
        assert not new_ids & {v['id'] for v in before[key]}
        assert [v for v in index[key] if v['id'] not in new_ids] == before[key]
    lookup = word_lookup(index['items'])
    occurrences, explicit = 0, 0
    for name in FILES:
        rows = [line.split('\t') for line in source_path(name).read_text().splitlines() if line and not line.startswith('#')]
        for row in rows:
            if row[0] != 'E':
                continue
            segments, words = markup_sentence(row[3], lookup)
            assert words and all(w['itemID'] is not None for w in words), ('Untaught content word in example', row[1:3])
            expected = next(s for s in combined['sentences'] if s['id'] == 's' + row[1] + row[2])
            assert (expected['segments'], expected['translation']) == (segments, row[4])
            occurrences += len(words)
            explicit += sum(bool(lemma and lemma.startswith('@')) for _, _, lemma in RUBY.findall(row[3]))
    sentences = {s['id']: s for s in index['sentences']}
    bindings = [('svn2n004a', '指', 'vn4i171'), ('svn2n006b', '載', 'vn3k011'),
        ('svn2n007b', '描', 'vn3p002'), ('svn2n011a', '抜', 'vn4960'),
        ('svn2n046b', '描', 'vn5035'), ('svn2n049b', '描', 'vn5035'),
        ('svn2n051b', '市場', 'vn3u011'), ('svn2n056b', '描', 'vn3p002'),
        ('svn2n058b', '描', 'vn3p002'), ('svn2n077b', '射', 'vn2n065'),
        ('svn2n089a', '近', 'vn6206'), ('svn2n089b', '描', 'vn5035'),
        ('svn2n114b', '引', 'vn5224')]
    for sid, surface, owner in bindings:
        assert any(t['text'] == surface and t['itemID'] == owner for t in sentences[sid]['segments']), (sid, surface, owner)
    assert not any(t['itemID'] == 'vn5225' for t in sentences['svn2n017a']['segments'])
    assert not any(t['itemID'] == 'vn5389' for t in sentences['svn2n109b']['segments'])
    assert not any(t['itemID'] == 'vn6157' for t in sentences['svn2n117b']['segments'])
    selected = {f['text']: f for f in facts}
    for name in ['赤道', '半島', '枯れる', '果実', '気圧', '照る', '湿る', '乾燥', '渇く', '蒸気', '蒸発', '圧縮', '熱する', '薄める', '濃度', '煙突', '銅', 'ゴム', '艶', '粒', '塊', '混合', '真空', '引力', '中性', '電波', '発電', '農家', '空き', '蒔く', '編む', '矢印']:
        assert selected[name]['senseOrdinals'] == [1], name
    assert selected['粒']['acceptedReadings'] == selected['三日月']['acceptedReadings'] == selected['電波']['acceptedReadings'] == []
    assert selected['プラスチック']['primaryReading'] == 'ぷらすちっく' and selected['プラスチック']['acceptedReadings'] == []
    assert selected['ビニール']['primaryReading'] == 'びにーる' and selected['ビニール']['acceptedReadings'] == []
    heldout = [r for r in before['readings'] if r.get('purpose') == 'assessment']
    assert len(heldout) == 83
    protected = set().union(*(fragments(''.join(text(sentences[sid]) for sid in r['sentenceIDs'])) for r in heldout))
    exposures = [text(s) for s in combined['sentences']] + [''.join(text(sentences[sid]) for sid in l['sentenceIDs']) for l in combined['lessons']]
    assert all(not fragments(body) & protected for body in exposures), 'Heldout assessment leaked into vocabulary training'
    expected_catalog = json.loads(previous('content/catalog.json'))
    expected_catalog['references'] += refs['references']
    expected_manifest = json.loads(previous('content/manuscripts.json'))
    expected_manifest['entries'] += ENTRIES
    expected_manifest['vocabularySnapshots'].append(SNAPSHOT)
    for path, expected in [('content/catalog.json', expected_catalog), ('content/manuscripts.json', expected_manifest)]:
        actual = handoff_data(path)
        assert (json.loads(actual) == expected if registered else actual == previous(path)), path
    for path in ['Version.xcconfig', 'content/manifest.json', 'content/syllabus.json']:
        assert handoff_data(path) == previous(path), path
    workflow = previous('.github/workflows/build.yml')
    marker = b'          python3 scripts/check_n2_restriction.py\n'
    assert workflow.count(marker) == 1
    expected_workflow = workflow.replace(marker, b'          python3 scripts/check_n2_nature.py\n' + marker)
    assert handoff_data('.github/workflows/build.yml') == (expected_workflow if registered else workflow)
    runtime = handoff_data(RESOURCE)
    assert (json.loads(runtime) == index if registered else runtime == previous(RESOURCE)), 'Runtime differs from exact nature reconstruction'
    old_report = json.loads(previous(LEGACY_REPORT))
    expected_report = copy.deepcopy(old_report)
    if registered:
        expected_report['runtimeResourceSHA256'] = sha(runtime)
    assert json.loads(handoff_data(LEGACY_REPORT)) == expected_report, 'Only the live resource hash may refresh in the earlier report'
    summary = dict(registered=registered, newRoots=133, N2Roots=128, N3PrerequisiteRoots=5, newSenses=0,
                   wordContexts=266, exercises=133, lessons=28, newReadings=0, oldSourcesChecked=123,
                   annotatedOccurrences=occurrences, explicitBindings=explicit, criticalSenseBindings=len(bindings),
                   unknownOccurrences=0, oldHeldoutReadingsChecked=83, oldHeldoutLeaks=0,
                   fragmentCharacters=20, acrossBlockBoundaries=True, independentLanguageReviews=0, nativeIOSCompiled=False)
    return index, batches, combined, summary


def check_sources():
    return source_review()[3]


def check_prior_changes(current=None):
    actual = current if current is not None else json.loads((ROOT / RESOURCE).read_text())
    later = None
    if (ROOT / 'content/source-checks/n2-degree-chapter.json').exists():
        from check_n2_degree import check_prior_changes as check_degree
        later = check_degree(actual)
        actual = json.loads(handoff_data(RESOURCE))
    expected, batches, combined, summary = source_review()
    assert summary['registered'] is True
    assert actual == expected, 'Nature vocabulary or historical course differs from reconstruction'
    ledger = json.loads(LEDGER.read_text())
    assert (ledger['baselineCommit'], ledger['baselineRuntimeSHA256']) == (BASELINE, BASELINE_SHA256)
    assert sha(handoff_data(RESOURCE)) == ledger['runtimeSHA256']
    assert ledger['manuscripts'] == FILES and ledger['manifestAdditions'] == ENTRIES and ledger['vocabularySnapshot'] == SNAPSHOT
    assert ledger['newSourceSHA256'] == {name: sha(source_path(name).read_bytes()) for name in FILES}
    assert ledger['reviewSHA256'] == {name: sha((ROOT / name).read_bytes()) for name in [REVIEW, REFERENCES]}
    assert ledger['previousAuthoringIndexSHA256'] == json.loads((ROOT / REVIEW).read_text())['previousAuthoringIndexSHA256']
    assert ledger['newIDs'] == {k: [v['id'] for v in combined[k]] for k in COLLECTIONS}
    assert ledger['legacyReportRefresh'] == dict(path=LEGACY_REPORT, beforeSHA256=sha(previous(LEGACY_REPORT)),
        afterSHA256=sha(handoff_data(LEGACY_REPORT)), allowedFields=['runtimeResourceSHA256'])
    for entry, batch in zip(ENTRIES, batches):
        assert json.loads((ROOT / 'content/batches' / entry['batch']).read_text()) == batch
    return dict(baselineCommit=BASELINE, oldSourcesChecked=123, newRoots=133, newReadings=0, changedOldAssociations=0,
                allOldCollectionsPreserved=True, versionUnchanged=True,
                subsequentDegreeChapterVerified=bool(later))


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
