#!/usr/bin/env python3
"""Validate N2 stance lessons against their sources and the previous course."""
from collections import Counter
from functools import lru_cache
import hashlib
import json
import re
import subprocess

import check_n2_house as house
from build_content import COLLECTIONS, ROOT, validate
from compile_grammar import compile_manuscript as grammar
from compile_readings import compile_manuscript as readings
from reading_isolation import check_isolation, text

BASE = '9bacaf567eb48082b6f8c6598bcee31c28dbead5'
RESOURCE = 'Sources/LearningCore/Resources/foundation.json'
WORKFLOW = '.github/workflows/build.yml'
LEGACY = 'content/staging/n2-context-and-mediation-review.json'
REVIEW = ROOT / 'content/staging/n2-stance-review.json'
REFS = ROOT / 'content/staging/n2-stance-references.json'
ENTRIES = [
    dict(kind='grammar', source='n2-stance-and-interpretation.tsv', batch='144-n2-stance-and-interpretation.json'),
    dict(kind='reading', source='n2-stance-readings.tsv', batch='145-n2-stance-readings.json'),
]
INPUTS = [ROOT / 'content/authoring' / e['source'] for e in ENTRIES] + [REFS]
# Match the taught construction itself, including intervening words.
PATTERNS = {
    'tatoe-te-mo': 'たとえ[^。！？]*[てで]も',
    'ni-shiro-ni-seyo': 'にしろ|にせよ',
    'ni-soui-nai': 'に相違ない',
    'o-to-shite': 'を[^、。]{1,12}とし[てた]|を[^、。]{1,12}とする',
    'jou': '(仕事|健康|記録|安全|技術)上',
    'yara-yara': 'やら[^。]*やら',
    'you-ni-yotte-wa': 'ようによっては',
}
# The same written form can carry different readings or grammatical functions.
# Order matters where both readings occur in one sentence.
BINDINGS = {
    ('sgn2l001f', '会'): [('かい', 'vn4i177')],
    ('sgn2l003b', '開'): [('あ', 'v0106')],
    ('sgn2l003e', '相違'): [('そうい', 'vn2d010'), ('そうい', None)],
    ('sgn2l005c', '上'): [('うえ', 'v0054'), ('じょう', None)],
    ('sgn2l005f', '上'): [('うえ', None), ('じょう', None)],
    ('rn2l001sa', '開'): [('ひら', 'vn4o002')],
    ('rn2l002sa', '何'): [('なん', 'v0024')],
    ('rn2l002sd', '来'): [('こ', 'v0031'), ('き', 'v0031')],
    ('rn2l003se', '指す'): [('さす', 'vn2b020')],
    ('rn2l004sa', '降'): [('お', 'v0307')],
    ('rn2l004sd', '動'): [('うご', 'vn5763')],
    ('rn2l004sd', '並'): [('なら', 'vn5227')],
    ('rn2l005sc', '表'): [('あらわ', 'vn3a072')],
    ('rn2l005sd', '通'): [('とお', 'vn6109')],
    ('rn2l006se', '着'): [('き', 'v0311')],
    ('rn2l007sb', '閉'): [('と', 'vn3a001')],
    ('rn2l007sd', '開'): [('ひら', 'vn4o001')],
    ('rn2l007se', '来'): [('こ', 'v0031')],
    ('rn2l008sa', '開'): [('ひら', 'vn4o002')],
    ('rn2l008sc', '開'): [('ひら', 'vn4o001')],
    ('rn2l009sc', '過'): [('す', 'vn4i104')],
    ('rn2l009sd', '立'): [('た', 'vn4962')],
    ('rn2l009sd', '育'): [('そだ', 'vn3h131')],
    ('rn2l009se', '歌'): [('うた', 'vn5040')] * 3 + [('うた', 'vn5041'), ('うた', 'vn5040')],
}
# Only these grammar-bound readings are excluded from lexical coverage.
GRAMMAR_RUBY = {
    ('相違', 'そうい'): 'gn2l003', ('上', 'じょう'): 'gn2l005',
    ('上', 'うえ'): 'gn2a011', ('直', 'なお'): 'gn3b027',
    ('とき', 'とき'): 'gn411', ('時', 'とき'): 'gn411', ('ほう', 'ほう'): 'g029',
}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def encoded(value):
    return (json.dumps(value, ensure_ascii=False, indent=2) + '\n').encode()


@lru_cache(maxsize=None)
def previous(path):
    return subprocess.check_output(['git', 'show', f'{BASE}:{path}'], cwd=ROOT)


def verify_bindings(sentences, owners):
    for (sid, surface), expected in BINDINGS.items():
        actual = [(p['reading'], p['itemID']) for p in sentences[sid]['segments'] if p['text'] == surface]
        assert actual == expected, ('Incorrect sense or reading', sid, surface, actual)
    counts = Counter()
    for sid, sentence in sentences.items():
        for segment in sentence['segments']:
            if segment['reading'] is None or segment['itemID']:
                continue
            key = (segment['text'], segment['reading'])
            assert GRAMMAR_RUBY.get(key) in owners[sid], ('Unaccounted annotation', sid, key)
            counts[GRAMMAR_RUBY[key]] += 1
    # The volitional ending in 読もう must never confer knowledge of もう.
    segments = sentences['rn2l007sd']['segments']
    assert any(a['itemID'] == 'v0025' and a['text'] == '読' and b['text'].startswith('もうとした')
               and b['itemID'] is None for a, b in zip(segments, segments[1:])), 'Volitional ending'
    return dict(counts)


def verify_links(g, r, sentences):
    articles = r['readings']
    assert [a['id'] for a in articles] == [f'rn2l{i:03}' for i in range(1, 10)]
    assert [a['purpose'] for a in articles] == ['practice'] * 7 + ['assessment'] * 2
    assert len(g['items']) == len(g['lessons']) == len(PATTERNS)
    assert len(g['exercises']) == len(g['sentences']) == 42
    assert len(r['sentences']) == 54
    owners = {}
    lengths = {}
    for a in articles:
        assert len(a['paragraphs']) == len(a['questions']) == 2 and len(a['sentenceIDs']) == 6
        assert all(v['itemID'] for v in a['vocabulary']), a['id']
        assert all(len(set(q['evidenceSentenceIDs'])) >= 2 for q in a['questions'])
        body = ''.join(text(sentences[s]) for s in a['sentenceIDs'])
        lengths[a['id']] = len(body)
        assert 500 <= len(re.sub('[^一-龯ぁ-んァ-ヶー]', '', body)) <= len(body) <= 650, a['id']
        for sid in a['sentenceIDs']:
            assert sid not in owners
            owners[sid] = set(a['grammarIDs'])
    for i, (lesson, item, form) in enumerate(zip(g['lessons'], g['items'], PATTERNS.values()), 1):
        target = f'gn2l{i:03}'
        assert lesson['itemIDs'] == [target] and item['id'] == target
        assert lesson['readingID'] == articles[i-1]['id'], 'Practice link'
        examples = [sentences[e['sentenceID']] for e in g['exercises'] if e['targetID'] == target]
        assert len(examples) == 6 and all(re.search(form, text(s)) for s in examples), target
        for example in examples:
            assert example['id'] not in owners
            owners[example['id']] = {target, *item['prerequisiteIDs']}
        assessments = [a for a in articles[7:] if target in a['grammarIDs']]
        assert len(assessments) == 1, 'Missing independent transfer'
        for a in [articles[i-1], *assessments]:
            assert target in a['grammarIDs']
            evidence = {sid for q in a['questions'] for sid in q['evidenceSentenceIDs']}
            assert any(re.search(form, text(sentences[sid])) for sid in evidence), ('Missing textual evidence', target)
    assert owners.keys() == sentences.keys()
    return lengths, verify_bindings(sentences, owners)


def sources():
    return tuple((p.name, digest(p.read_bytes())) for p in INPUTS)


@lru_cache(maxsize=1)
def reconstruct(source_hashes):
    baseline = previous(RESOURCE)
    assert digest(baseline) == '39a1072fe5ecd9fbe365c263b61ac8b598d1b13351f97d09bc2324b30ed271be'
    pack = json.loads(baseline)
    refs = json.loads(REFS.read_bytes())['references']
    assert len(refs) == len({r['id'] for r in refs}) == 8
    assert not {r['id'] for r in refs}.intersection(r['id'] for r in pack['references'])
    pack['references'] += refs
    g, coverage = grammar(INPUTS[0], pack)
    assert coverage == {name: [f'gn2l{i:03}'] for i, name in enumerate(PATTERNS, 1)}
    known = {item['id'] for item in pack['items']}
    for item in g['items']:
        assert item['id'] not in known and set(item['prerequisiteIDs']) <= known
        known.add(item['id'])
    r = readings(INPUTS[1], dict(pack, items=pack['items'] + g['items']))
    assert all(set(a['grammarIDs']) <= known for a in r['readings'])
    original = {s['id']: s for s in pack['sentences']}
    sentences = {s['id']: s for s in g['sentences'] + r['sentences']}
    bodies = {text(s) for s in sentences.values()}
    assert len(bodies) == len(sentences) == 96 and bodies.isdisjoint(map(text, original.values()))
    lengths, nonlexical = verify_links(g, r, sentences)
    protected = check_isolation(original, pack['readings'], g, r, expected_count=91)
    batches = {}
    for entry, batch in zip(ENTRIES, [g, r]):
        batches['content/batches/' + entry['batch']] = encoded(batch)
        for key in COLLECTIONS:
            pack[key] += batch.get(key, [])
    validate(pack)
    runtime = encoded(pack)
    metadata = {p: json.loads(previous(p)) for p in [
        'content/catalog.json', 'content/manuscripts.json', 'content/syllabus.json', LEGACY]}
    metadata['content/catalog.json']['references'] += refs
    metadata['content/manuscripts.json']['entries'] += ENTRIES
    syllabus = metadata['content/syllabus.json']['grammarCoverage']
    for pattern, ids in coverage.items():
        assert 'N2:' + pattern not in syllabus
        syllabus['N2:' + pattern] = dict(itemIDs=ids, note='条件、立场与解读。六个语境、普通阅读和未见检测均有对应表达。')
    metadata[LEGACY]['runtimeResourceSHA256'] = digest(runtime)
    report = dict(
        baselineCommit=BASE, baselineResourceSHA256=digest(baseline), runtimeResourceSHA256=digest(runtime),
        registered=True, grammarFunctions=len(g['items']), patterns=coverage, newWordRoots=0,
        grammarQuestions=len(g['exercises']), ordinaryReadings=7, assessmentReadings=2,
        readingQuestions=sum(len(a['questions']) for a in r['readings']), readingLengths=lengths,
        grammarWordOccurrences=sum(bool(p['itemID']) for s in g['sentences'] for p in s['segments']),
        readingWordOccurrences=sum(len(a['vocabulary']) for a in r['readings']),
        nonlexicalByGrammar=nonlexical, senseAndReadingChecks=sum(map(len, BINDINGS.values())),
        protectedEarlierAssessments=protected, heldoutFragmentLength=20, sourceSHA256=dict(source_hashes),
        independentLanguageReviews=0, nativeIOSExecuted=False)
    return runtime, metadata, batches, report


def check_prior_changes(resource=None, workflow=None):
    house.check_prior_changes(resource=resource)
    runtime, metadata, batches, report = reconstruct(sources())
    actual = house.previous(RESOURCE)
    assert actual == runtime, 'Stance chapter or prior course differs from reconstruction'
    assert (workflow if workflow is not None else (ROOT / WORKFLOW).read_bytes()) == previous(WORKFLOW)
    assert json.loads(REVIEW.read_bytes()) == report
    for path, expected in metadata.items():
        data = house.previous(path) if path in (house.MANIFEST, LEGACY, 'content/catalog.json') else (ROOT / path).read_bytes()
        assert json.loads(data) == expected, ('Historical content changed', path)
    for path, expected in batches.items():
        assert (ROOT / path).read_bytes() == expected, path
    return report


if __name__ == '__main__':
    print(json.dumps(check_prior_changes(), ensure_ascii=False, indent=2))
