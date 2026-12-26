"""Rebuild the N2 register chapter without assigning invented reference patterns."""
from functools import lru_cache
import json
import re
import subprocess

import check_n2_commerce as commerce
from build_content import COLLECTIONS, ROOT, validate
from compile_grammar import compile_manuscript as compile_grammar
from compile_readings import compile_manuscript as compile_readings
from reading_isolation import check_isolation, text
from word_chapter import digest, encoded

BASE = '4c0dbf8739a45782d2d2d65480a0e16bed2a023d'
RESOURCE = 'Sources/LearningCore/Resources/foundation.json'
LEGACY = 'content/staging/n2-context-and-mediation-review.json'
MANIFEST = 'content/manuscripts.json'
CATALOG = 'content/catalog.json'
ENTRIES = [
    dict(kind='grammar', source='n2-roles-and-register.tsv', batch='150-n2-roles-and-register.json'),
    dict(kind='reading', source='n2-roles-readings.tsv', batch='151-n2-roles-readings.json'),
]
GRAMMAR, READINGS = [ROOT / 'content/authoring' / e['source'] for e in ENTRIES]
REFERENCE = dict(
    id='bunkaroles', title='文化審議会（2007）『敬語の指針』第二章・第三章（抜粋）',
    url='https://www.bunka.go.jp/seisaku/bunkashingikai/kokugo/hokoku/pdf/keigo_tosin.pdf#page=18',
    checkedScope='核对第二章中伺う、尊敬语与美化语、お〜です、敬语连接，以及第三章中いただく与くださる、させていただく、内外关系的相关段落。',
    attribution='文化庁公开资料。仅用于核对敬语规则，课程分级、例句、正文与题目由项目编写。')
BINDINGS = [
    ('sgn2m008c', '参', 'まい', 'vn4j137'), ('sgn2m012e', 'ご覧にな', 'ごらんにな', 'vn4j134'),
    ('rn2n001sa', '会', 'かい', 'vn4i177'), ('rn2n001se', '行', 'ぎょう', 'vn3i162'),
    ('rn2n001sf', '空', 'あ', 'vn4402'), ('rn2n001sf', '方', 'ほう', 'vn3x003'),
    ('rn2n004sb', '行', 'い', 'v0030'), ('rn2n004sd', '伺', 'うかが', 'v0116'),
    ('rn2n005sc', '方', 'かた', 'vn5710'), ('rn2n006sd', '話', 'はな', 'v0028'),
    ('rn2n007sc', '開', 'ひら', 'vn4o001'), ('rn2n008sd', '申', 'もう', 'v0118'),
    ('rn2n009sc', '決', 'き', 'vn6155'), ('rn2n009sd', 'ご覧にな', 'ごらんにな', 'vn4j134'),
]
FORMS = [
    '読まれ|開けられ', 'お待ちですか|ていらっしゃ', 'からのお|へのお', 'お茶',
    'いただき|いただいた|くださ', 'させていただ|わせていただ|らせていただ',
    '伺っ', 'おります', 'お迎えいたします|お届けいたします',
    '部長|母|父', '母|お母さん', 'になってくださ|になっていらっしゃ',
]


@lru_cache(maxsize=None)
def previous(path):
    return subprocess.check_output(['git', 'show', f'{BASE}:{path}'], cwd=ROOT)


def verify_links(g, r, pack):
    old = {s['id']: s for s in pack['sentences']}
    known = {w['id'] for w in pack['items']}
    words = {w['id'] for w in pack['items'] if w['kind'] == 'word'}
    sentences = {s['id']: s for s in g['sentences'] + r['sentences']}
    bodies = set(map(text, sentences.values()))
    assert len(bodies) == 126 and bodies.isdisjoint(map(text, old.values()))
    assert all(part['itemID'] in words for s in sentences.values() for part in s['segments'] if part['reading'])
    for sid, surface, reading, wid in BINDINGS:
        matches = [(p['reading'], p['itemID']) for p in sentences[sid]['segments'] if p['text'] == surface]
        assert matches == [(reading, wid)], ('Wrong reading or sense', sid, surface)
    for sid in ('rn2n001se', 'rn2n007sb'):
        assert '確かめ' in text(sentences[sid])
    assert len(g['lessons']) == len(g['items']) == 12 and len(g['exercises']) == len(g['sentences']) == 72
    links = {f'rn2n{i:03}': f'gn2m{n:03}' for i, n in enumerate((2, 4, 6, 8, 10, 11, 12), 1)}
    for i, (item, lesson) in enumerate(zip(g['items'], g['lessons']), 1):
        gid = f'gn2m{i:03}'
        assert item['id'] == gid and lesson['itemIDs'] == [gid] and lesson['id'] == 'l' + gid
        assert gid not in known and set(item['prerequisiteIDs']) <= known
        known.add(gid)
        assert item['sourceIDs'][0] == 'projectopen' and item['sourceIDs'][1:] in (
            ['bunkaroles'], ['tufskeigo'], ['bunkakeigobasics'])
        assert lesson['readingID'] == next((rid for rid, owner in links.items() if owner == gid), None)
        questions = [q for q in g['exercises'] if q['targetID'] == gid]
        assert len(questions) == 6 and sum(q['transfer'] for q in questions) == 5
        assert [q['sentenceID'] for q in questions] == lesson['sentenceIDs'] == item['exampleSentenceIDs']
        assert all(q['evidence'] == text(sentences[q['sentenceID']]) for q in questions)
    forms = {f'gn2m{i:03}': form for i, form in enumerate(FORMS, 1)}
    heldout = []
    assert len(r['readings']) == 9
    for i, article in enumerate(r['readings'], 1):
        rid = f'rn2n{i:03}'
        assert article['id'] == rid and article['purpose'] == ('practice' if rid in links else 'assessment')
        targets = article['grammarIDs']
        if rid in links:
            assert max(targets) == links[rid], ('Reading assigned too early', rid)
        else:
            heldout.extend(targets)
        sids = article['sentenceIDs']
        assert len(sids) == 6 and len(article['paragraphs']) == len(article['questions']) == 3
        body = ''.join(text(sentences[s]) for s in sids)
        assert 500 <= len(re.sub('[^一-龯ぁ-んァ-ヶー]', '', body)) <= len(body) <= 650
        assert all(v['itemID'] in words for v in article['vocabulary'])
        evidence = set()
        for q in article['questions']:
            ids = set(q['evidenceSentenceIDs'])
            assert len(ids) >= 2 and ids <= set(sids)
            evidence.update(ids)
        for gid in targets:
            assert any(re.search(forms[gid], text(sentences[s])) for s in evidence), (rid, gid)
    assert sorted(heldout) == sorted(forms)
    check_isolation(old, pack['readings'], g, r, expected_count=94)


@lru_cache(maxsize=1)
def reconstruct(fingerprints):
    assert fingerprints == (
        '533ed0fd3cf43daed882a1863c3862fdda960c8ad9e756955b4b23039f502e64',
        '451b48487640d9335873cd2d2b94458f446b1be76d63005e82e7c4073adb9280')
    baseline = previous(RESOURCE)
    assert digest(baseline) == '68d7c7834847f2bda70308a27411b2464e1700e0a32acee12b18e4b4619a70c3'
    pack = json.loads(baseline)
    catalog = json.loads(previous(CATALOG))
    for obj in (catalog, pack):
        obj['references'].append(REFERENCE)
    g, coverage = compile_grammar(GRAMMAR, pack)
    assert not coverage
    r = compile_readings(READINGS, pack)
    verify_links(g, r, pack)
    files = {CATALOG: encoded(catalog)}
    for entry, batch in zip(ENTRIES, (g, r)):
        files['content/batches/' + entry['batch']] = encoded(batch)
        for key in COLLECTIONS:
            pack[key] += batch.get(key, [])
    validate(pack)
    runtime = encoded(pack)
    manifest = json.loads(previous(MANIFEST))
    manifest['entries'].extend(ENTRIES)
    legacy = json.loads(previous(LEGACY))
    legacy['runtimeResourceSHA256'] = digest(runtime)
    files.update({MANIFEST: encoded(manifest), LEGACY: encoded(legacy)})
    return runtime, files


def expected():
    return reconstruct(tuple(digest(p.read_bytes()) for p in (GRAMMAR, READINGS)))


def check_prior_changes(resource=None):
    runtime, files = expected()
    commerce.check_prior_changes(resource=resource)
    actual = commerce.previous(RESOURCE)
    assert actual == runtime, 'Roles, School chapter or prior course differs from reconstruction'
    for path, data in files.items():
        actual = commerce.previous(path) if path in (MANIFEST, LEGACY) else (ROOT / path).read_bytes()
        assert actual == data, ('Historical content changed', path)
    return dict(knowledgePoints=12, contexts=72, lessons=12, practice=7, assessments=2,
                previousAssessments=94, runtimeSHA256=digest(runtime))


if __name__ == '__main__':
    print(check_prior_changes())
