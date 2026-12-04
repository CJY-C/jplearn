#!/usr/bin/env python3
"""Reconstruct the degree/emotion chapter and verify its preserved source history.

This checks authored records and explicit lexical annotations, not independent
Japanese review, exhaustive segmentation, native execution or learner outcomes.
"""
from collections import Counter
import copy
from functools import lru_cache
import hashlib
import io
import json
import re
import subprocess
import tarfile

from build_content import ROOT, COLLECTIONS, validate
from compile_grammar import compile_manuscript as grammar
from compile_readings import compile_manuscript as reading, markup_sentence
from word_links import word_lookup

BASELINE = '7d2154e0a514dd10a32e32bc826838103fb56853'
BASELINE_SHA256 = '9df53ec511bc3a99be46645d1d8d133a9f2d64f527ab83a65488e287d1cfbd10'
RESOURCE = 'Sources/LearningCore/Resources/foundation.json'
FILES = ['n2-degree-and-emotion.tsv', 'n2-degree-readings.tsv']
ENTRIES = [dict(kind=kind, source=name, batch=f'{128+i:03}-' + name.removesuffix('.tsv') + '.json')
           for i, (kind, name) in enumerate(zip(['grammar', 'reading'], FILES))]
REVIEW = 'content/staging/n2-degree-review.json'
REFERENCES = 'content/staging/n2-degree-references.json'
LEGACY_REPORT = 'content/staging/n2-context-and-mediation-review.json'
LEDGER = ROOT / 'content/source-checks/n2-degree-chapter.json'
GRAMMAR_IDS = [f'gn2h{i:03}' for i in range(1, 14)]
READING_IDS = [f'rn27{i:02}' for i in range(1, 11)]
PATTERN_NOTES = {
    'ka-no-you-da': '非事实比况与印象表达；含名词、形容动词接续及普通阅读语境。',
    'mono-ga-aru': '引发感受的特质评价，区分客观存在和主观评价。',
    'koto-ka': '感叹程度与推想感叹，结合上下文判断感受主体。',
    'koto-ni-wa': '先提出感受再陈述事件，含省略は的表达。',
    'amari-ni': '过度导致结果，包含动词、名词、形容动词接续。',
    'te-naranai': '难以抑制的持续感受，区分义务表达。',
    'ge': '由可见样态推测情绪，不直接确认内心事实。',
    'dake-atte-dake-ni': '相称评价与因背景而加重的结果分为两项功能，各有六个原创语境。',
    'dake-no-koto-wa-aru': '值得、名不虚传的评价与だけあって共享同一项功能。',
    'ue-ni': '同方向补充事实，与ばかりか共享递加功能并练习接续。',
    'bakari-ka': '同方向递加与强调，与上に共享功能并保留各自语境。',
    'kara-shite': '起点或基本例强调与已有的判断依据功能分别关联，不重复新建旧功能。',
    'bakari-ni': '聚焦不希望的结果及后悔，不把主观归因当成客观唯一原因。',
    'koto-wa-ga': '承认事实后限定评价，不取消已经承认的事实。',
    'sei-ka': '复用已有せいか规则与练习，新阅读区分推测原因和确定原因。',
}


def sha(data):
    return hashlib.sha256(data).hexdigest()


@lru_cache(maxsize=None)
def previous(path):
    return subprocess.check_output(['git', 'show', BASELINE + ':' + path], cwd=ROOT)


@lru_cache(maxsize=1)
def runtime_checkpoint():
    if not (ROOT / 'content/source-checks/runtime-integration-0.22.json').exists():
        return None
    from check_runtime_integration import BASELINE as checkpoint, check_prior_changes as check_runtime
    assert checkpoint == '22f3b0d52f6a89c95529ed60347fc5b3cf30ff60'
    check_runtime()
    return checkpoint


def runtime_metadata(path):
    checkpoint = runtime_checkpoint()
    if checkpoint is None:
        return (ROOT / path).read_bytes()
    return subprocess.check_output(['git', 'show', checkpoint + ':' + path], cwd=ROOT)


def source_path(name):
    paths = [ROOT / 'content' / folder / name for folder in ['authoring', 'staging']]
    assert sum(p.exists() for p in paths) == 1, ('Keep exactly one manuscript', name)
    return next(p for p in paths if p.exists())


def text(sentence):
    return ''.join(s['text'] for s in sentence['segments'])


def fragments(value):
    return {value[i:i+20] for i in range(len(value)-19)}


def expected_metadata(before, refs, coverage):
    catalog = json.loads(previous('content/catalog.json'))
    catalog['references'] += refs['references']
    manifest = json.loads(previous('content/manuscripts.json'))
    manifest['entries'] += ENTRIES
    syllabus = json.loads(previous('content/syllabus.json'))
    mappings = {('N2:' + key): list(ids) for key, ids in coverage.items()}
    mappings['N2:kara-shite'].append('gn2b004')
    mappings['N2:sei-ka'] = ['gn373']
    assert len(mappings) == 15 and not mappings.keys() & syllabus['grammarCoverage'].keys()
    assert {key.removeprefix('N2:') for key in mappings} == set(PATTERN_NOTES)
    syllabus['grammarCoverage'].update({key: dict(itemIDs=ids, note=PATTERN_NOTES[key.removeprefix('N2:')])
                                       for key, ids in mappings.items()})
    workflow = previous('.github/workflows/build.yml')
    marker = b'          python3 scripts/check_n2_nature.py\n'
    assert workflow.count(marker) == 1
    workflow = workflow.replace(marker, b'          python3 scripts/check_n2_degree.py\n' + marker)
    # The user cancelled the private-repository quota convention. Preserve all
    # content checks while applying the same explicit tag-release policy as the
    # public hotfix branch; ordinary curriculum pushes still do not package.
    public_release_policy = [
        (b'# Builds run only when explicitly requested; source and tag pushes do not run CI.',
         b'# New version tags publish after validation; ordinary source pushes do not build.'),
        (b'on:\n  workflow_dispatch:', b"on:\n  push:\n    tags:\n      - 'v*'\n  workflow_dispatch:"),
        (b'    timeout-minutes: 35', b'    timeout-minutes: 45'),
        (b"    if: github.event_name == 'workflow_dispatch' && inputs.publish_release",
         b"    if: (github.event_name == 'push' && startsWith(github.ref, 'refs/tags/v')) || (github.event_name == 'workflow_dispatch' && inputs.publish_release)"),
    ]
    for old, new in public_release_policy:
        assert workflow.count(old) == 1
        workflow = workflow.replace(old, new)
    return {'content/catalog.json': catalog, 'content/manuscripts.json': manifest,
            'content/syllabus.json': syllabus}, workflow


@lru_cache(maxsize=1)
def source_review():
    review = json.loads((ROOT / REVIEW).read_text())
    registered = review['registered']
    assert type(registered) is bool
    assert (review['baselineCommit'], review['baselineResourceSHA256']) == (BASELINE, BASELINE_SHA256)
    assert (review['independentLanguageReviews'], review['nativeIOSCompiled'], review['newWordRootCredit']) == (0, False, 0)
    assert sha(previous(RESOURCE)) == BASELINE_SHA256
    before = json.loads(previous(RESOURCE))
    old_sources = {}
    with tarfile.open(fileobj=io.BytesIO(subprocess.check_output(['git', 'archive', BASELINE, 'content/authoring'], cwd=ROOT))) as archive:
        for member in archive.getmembers():
            if member.isfile():
                data = archive.extractfile(member).read()
                assert (ROOT / member.name).read_bytes() == data, ('Historical manuscript changed', member.name)
                old_sources[member.name] = sha(data)
    assert len(old_sources) == review['previousAuthoringFilesChecked'] == 126
    assert sha(json.dumps(old_sources, sort_keys=True).encode()) == review['previousAuthoringIndexSHA256']
    assert {name: sha(source_path(name).read_bytes()) for name in FILES} == review['manuscriptsSHA256']
    assert all(source_path(name).parent == ROOT / 'content' / ('authoring' if registered else 'staging') for name in FILES)
    assert sha((ROOT / REFERENCES).read_bytes()) == review['referencesSHA256']
    refs = json.loads((ROOT / REFERENCES).read_text())
    assert (refs['copiedSourceExamples'], refs['bundledFullTexts'], refs['independentLanguageReviews']) == (False, False, 0)
    assert len(refs['references']) == len({r['id'] for r in refs['references']}) == 10
    assert not {r['id'] for r in before['references']} & {r['id'] for r in refs['references']}
    assert all(r['url'].startswith('https://') and r['checkedScope'] == r['attribution'] for r in refs['references'])
    index = copy.deepcopy(before)
    index['references'] += refs['references']
    gb, coverage = grammar(source_path(FILES[0]), index)
    for key in COLLECTIONS:
        index[key] += gb.get(key, [])
    rb = reading(source_path(FILES[1]), index)
    for key in COLLECTIONS:
        index[key] += rb.get(key, [])
    combined = {key: gb.get(key, []) + rb.get(key, []) for key in COLLECTIONS}
    assert [i['id'] for i in gb['items']] == GRAMMAR_IDS
    assert len(gb['sentences']) == len(gb['exercises']) == 78 and len(gb['lessons']) == 13
    assert [r['id'] for r in rb['readings']] == READING_IDS
    assert len(rb['sentences']) == 60 and Counter(r['purpose'] for r in rb['readings']) == dict(practice=8, assessment=2)
    assert all(len(r['sentenceIDs']) == 6 and len(r['paragraphs']) == 2 and len(r['questions']) == 2 for r in rb['readings'])
    assert all(len(choice) <= 42 for r in rb['readings'] for q in r['questions'] for choice in q['choices'])
    order = {s['id'].upper(): i for i, s in enumerate(index['stages'])}
    index['lessons'].sort(key=lambda l: order[l['level']])
    validate(index)
    for key in COLLECTIONS:
        new_ids = {v['id'] for v in combined[key]}
        assert not new_ids & {v['id'] for v in before[key]}
        assert [v for v in index[key] if v['id'] not in new_ids] == before[key], ('Historical collection drift', key)
    lookup = word_lookup(index['items'])
    occurrences = 0
    sentences = {s['id']: s for s in index['sentences']}
    for name, kind, column in [(FILES[0], 'C', 3), (FILES[1], 'S', 4)]:
        for line in source_path(name).read_text().splitlines():
            row = line.split('\t')
            if row[0] != kind:
                continue
            segments, words = markup_sentence(row[column], lookup)
            assert all(w['itemID'] is not None for w in words), ('Untaught lexical occurrence', row[1:3])
            sid = 's' + row[1] + row[2] if kind == 'C' else row[1] + 's' + row[2]
            assert sentences[sid]['segments'] == segments
            occurrences += len(words)
    assert occurrences == review['annotatedOccurrences'] == 2143 and review['unknownOccurrences'] == 0
    assert len(review['criticalSenseBindings']) == 13
    for fact in review['criticalSenseBindings']:
        assert any(s['text'] == fact['surface'] and s['itemID'] == fact['itemID']
                   for s in sentences[fact['sentenceID']]['segments']), fact
    for fact in review['forbiddenSenseBindings']:
        assert not any(s['itemID'] == fact['itemID'] for s in sentences[fact['sentenceID']]['segments']), fact
    for fact in review['variantWitnesses']:
        assert fact['form'] in text(sentences[fact['sentenceID']]), fact
    patterns = review['patternFunctions']
    assert len(patterns) == 15 and len({p['referenceID'] for p in patterns}) == 15
    expected_maps = {('N2:' + key): list(ids) for key, ids in coverage.items()}
    expected_maps['N2:kara-shite'].append('gn2b004')
    expected_maps['N2:sei-ka'] = ['gn373']
    assert {p['referenceID']: p['grammarIDs'] for p in patterns} == expected_maps
    new_readings = {r['id']: r for r in rb['readings']}
    for pattern in patterns:
        for sid in pattern['practiceWitnesses']:
            candidates = [r for r in rb['readings'] if sid in r['sentenceIDs']]
            assert len(candidates) == 1 and candidates[0]['purpose'] == 'practice'
            assert re.search(pattern['formRegex'], text(sentences[sid])), (pattern['referenceID'], sid)
            assert set(pattern['grammarIDs']) & set(candidates[0]['grammarIDs'])
    for item in gb['items']:
        contexts = [s for s in gb['sentences'] if s['id'] in item['exampleSentenceIDs']]
        assert len(contexts) == 6 and len({text(s) for s in contexts}) == 6
        forms = [p['formRegex'] for p in patterns if item['id'] in p['grammarIDs']]
        assert all(any(re.search(form, text(s)) for form in forms) for s in contexts), item['id']
        lesson = next(l for l in gb['lessons'] if l['itemIDs'] == [item['id']])
        assert item['id'] in new_readings[lesson['readingID']]['grammarIDs']
    old_items = {i['id']: i for i in before['items']}
    assert 'せいか' in old_items['gn373']['explanation'] and 'せいか' in text(sentences['sgn373d'])
    assert 'からすると' in old_items['gn2b004']['text']
    heldout = [r for r in before['readings'] if r.get('purpose') == 'assessment']
    assert len(heldout) == review['oldHeldoutReadingsProtected'] == 83
    protected = set().union(*(fragments(''.join(text(sentences[sid]) for sid in r['sentenceIDs'])) for r in heldout))
    new_bodies = {r['id']: ''.join(text(sentences[sid]) for sid in r['sentenceIDs']) for r in rb['readings']}
    assert all(500 <= len(t) <= 650 for t in new_bodies.values())
    assert all(not fragments(t) & protected for t in [text(s) for s in combined['sentences']] + list(new_bodies.values()))
    training = set().union(*(fragments(text(s)) for s in before['sentences']))
    for r in before['readings']:
        if r.get('purpose') != 'assessment':
            training |= fragments(''.join(text(sentences[sid]) for sid in r['sentenceIDs']))
    for s in gb['sentences']:
        training |= fragments(text(s))
    for r in rb['readings']:
        if r['purpose'] == 'practice':
            training |= fragments(new_bodies[r['id']])
    assert all(not fragments(new_bodies[r['id']]) & training for r in rb['readings'] if r['purpose'] == 'assessment')
    metadata, workflow = expected_metadata(before, refs, coverage)
    for path, expected in metadata.items():
        actual = runtime_metadata(path)
        assert (json.loads(actual) == expected if registered else actual == previous(path)), path
    assert runtime_metadata('.github/workflows/build.yml') == (workflow if registered else previous('.github/workflows/build.yml'))
    for path in ['Version.xcconfig', 'content/manifest.json']:
        assert runtime_metadata(path) == previous(path), path
    runtime = runtime_metadata(RESOURCE)
    assert (json.loads(runtime) == index if registered else runtime == previous(RESOURCE)), 'Runtime differs from exact degree reconstruction'
    report = json.loads(previous(LEGACY_REPORT))
    if registered:
        report['runtimeResourceSHA256'] = sha(runtime)
    assert json.loads(runtime_metadata(LEGACY_REPORT)) == report, 'Only the resource hash may refresh in the earlier report'
    summary = dict(registered=registered, newWordRoots=0, newGrammar=13, grammarContexts=78, newReadings=10,
        practiceReadings=8, assessments=2, questions=20, lessons=13, referencePatterns=15, annotatedOccurrences=occurrences,
        unknownOccurrences=0, criticalSenseBindings=13, oldSourcesChecked=126, oldHeldoutReadingsChecked=83,
        oldHeldoutLeaks=0, newAssessmentLeaks=0, fragmentCharacters=20, acrossBlockBoundaries=True,
        reusedFunctions=['gn373', 'gn2b004'], independentLanguageReviews=0, nativeIOSCompiled=False)
    return index, [gb, rb], combined, summary


def check_sources():
    return source_review()[3]


def check_prior_changes(current=None):
    actual = current if current is not None else json.loads((ROOT / RESOURCE).read_text())
    if (ROOT / 'content/source-checks/runtime-integration-0.22.json').exists():
        from check_runtime_integration import check_prior_changes as check_runtime
        encoded = (json.dumps(actual, ensure_ascii=False, indent=2) + '\n').encode()
        check_runtime(resource=encoded)
        actual = json.loads(runtime_metadata(RESOURCE))
    expected, batches, combined, summary = source_review()
    assert summary['registered'] is True
    assert actual == expected, 'Degree chapter or historical course differs from reconstruction'
    ledger = json.loads(LEDGER.read_text())
    assert (ledger['baselineCommit'], ledger['baselineRuntimeSHA256']) == (BASELINE, BASELINE_SHA256)
    assert sha(runtime_metadata(RESOURCE)) == ledger['runtimeSHA256']
    assert ledger['manuscripts'] == FILES and ledger['manifestAdditions'] == ENTRIES
    assert ledger['newSourceSHA256'] == {name: sha(source_path(name).read_bytes()) for name in FILES}
    assert ledger['reviewSHA256'] == {path: sha((ROOT / path).read_bytes()) for path in [REVIEW, REFERENCES]}
    assert ledger['newIDs'] == {key: [v['id'] for v in combined[key]] for key in COLLECTIONS}
    assert ledger['previousAuthoringIndexSHA256'] == json.loads((ROOT / REVIEW).read_text())['previousAuthoringIndexSHA256']
    assert ledger['legacyReportRefresh'] == dict(path=LEGACY_REPORT, beforeSHA256=sha(previous(LEGACY_REPORT)),
        afterSHA256=sha(runtime_metadata(LEGACY_REPORT)), allowedFields=['runtimeResourceSHA256'])
    for entry, batch in zip(ENTRIES, batches):
        assert json.loads((ROOT / 'content/batches' / entry['batch']).read_text()) == batch
    return dict(baselineCommit=BASELINE, oldSourcesChecked=126, newWordRoots=0, newGrammar=13, newReadings=10,
                changedOldAssociations=0, allOldCollectionsPreserved=True, versionUnchanged=True)


if __name__ == '__main__':
    print(json.dumps(dict(source=check_sources(), **({'compatibility': check_prior_changes()} if LEDGER.exists() else {})), ensure_ascii=False))
