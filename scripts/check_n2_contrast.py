#!/usr/bin/env python3
"""Reconstruct the N2 contrast chapter and verify practice/assessment separation."""
import hashlib
import json
import re
import subprocess
import io
import tarfile
from functools import lru_cache
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
from build_content import COLLECTIONS, validate
from compile_grammar import RUBY, compile_manuscript as grammar
from compile_readings import compile_manuscript as readings

BASE = '6e7f6645c6897d75371adddeba403731662c8dbb'
RESOURCE = 'Sources/LearningCore/Resources/foundation.json'
STAGE = ROOT / 'content/staging'
AUTHOR = ROOT / 'content/authoring'
REVIEW = STAGE / 'n2-contrast-review.json'
REFS = STAGE / 'n2-contrast-references.json'
LEGACY = 'content/staging/n2-context-and-mediation-review.json'
WORKFLOW = '.github/workflows/build.yml'
ENTRIES = [
    dict(kind='grammar', source='n2-contrast-and-negative-expectation.tsv',
         batch='142-n2-contrast-and-negative-expectation.json'),
    dict(kind='reading', source='n2-contrast-readings.tsv', batch='143-n2-contrast-readings.json'),
]
INPUTS = [AUTHOR / e['source'] for e in ENTRIES] + [REFS]
PATTERNS = ['koto-naku', 'bakari-da', 'ka-to-iu-to', 'dokoro-ka', 'dokoro-de-wa-nai',
            'to-itte-mo', 'to-ieba-to-iu-to', 'mo-kamawazu']
FORMS = ['ことなく', 'ばかりだ|ばかりで', 'かというと|かといえば', 'どころか',
         'どころではな|どころじゃな', 'といっても', 'といえば|というと', 'も構わず|もかまわず']


@lru_cache(maxsize=None)
def previous(path):
    return subprocess.check_output(['git', 'show', BASE + ':' + path], cwd=ROOT)


@lru_cache(maxsize=1)
def old_content():
    data = subprocess.check_output(['git', 'archive', BASE, 'content'], cwd=ROOT)
    with tarfile.open(fileobj=io.BytesIO(data)) as archive:
        return {m.name: archive.extractfile(m).read() for m in archive.getmembers() if m.isfile()}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def encoded(obj):
    return (json.dumps(obj, ensure_ascii=False, indent=2) + '\n').encode()


def text(sentence):
    return ''.join(s['text'] for s in sentence['segments'])


def fragments(body):
    body = re.sub(r'\s+', '', body)
    return (body[i:i+20] for i in range(len(body)-19))


def check_isolation(original_sentences, original_readings, g, r):
    # Include joins between text blocks even at paragraph boundaries.
    def passages(sentences, articles):
        for article in articles:
            yield ''.join(text(sentences[sid]) for sid in article['sentenceIDs'])

    protected = [a for a in original_readings if a.get('purpose') == 'assessment']
    assert len(protected) == 89
    sentences = {s['id']: s for s in r['sentences']}
    bodies = list(passages(sentences, r['readings']))
    heldout = set()
    for body in passages(original_sentences, protected):
        heldout.update(fragments(body))
    for body in [text(s) for s in g['sentences']] + bodies:
        assert heldout.isdisjoint(fragments(body)), 'Old assessment fragment reused'
    # Index the two small new assessments, then stream all older material.
    unseen = set()
    for article, body in zip(r['readings'], bodies):
        if article['purpose'] == 'assessment':
            assert unseen.isdisjoint(fragments(body)), 'Assessment pair overlaps'
            unseen.update(fragments(body))
    for sentence in [*original_sentences.values(), *g['sentences']]:
        assert unseen.isdisjoint(fragments(text(sentence))), 'Assessment leaked into a sentence'
    for body in passages(original_sentences, original_readings):
        assert unseen.isdisjoint(fragments(body)), 'Assessment leaked into a previous passage'
    for article, body in zip(r['readings'], bodies):
        if article['purpose'] == 'practice':
            assert unseen.isdisjoint(fragments(body)), 'Assessment leaked into practice'
    return len(protected)


def check_links(g, r, sentences):
    assert [a['id'] for a in r['readings']] == [f'rn2k{i:03}' for i in range(1, 11)]
    assert [a['purpose'] for a in r['readings']] == ['practice'] * 8 + ['assessment'] * 2
    for index, (lesson, article, form) in enumerate(zip(g['lessons'], r['readings'], FORMS), 1):
        gid = f'gn2k{index:03}'
        assert lesson['itemIDs'] == [gid] and lesson['readingID'] == article['id'], 'Practice link'
        assert gid in article['grammarIDs']
        tests = [a for a in r['readings'][8:] if gid in a['grammarIDs']]
        assert len(tests) == 1, 'Missing independent transfer'
        for passage in [article, *tests]:
            assert any(re.search(form, text(sentences[sid])) for sid in passage['sentenceIDs']), gid


@lru_cache(maxsize=1)
def reconstruct(source_hashes):
    resource = previous(RESOURCE)
    assert sha(resource) == '1ad72adfe816450f1f5060183af43f8378e66d63fb4f55725204115879b23c94'
    pack = json.loads(resource)
    original_ids = {item['id'] for item in pack['items']}
    original_sentences = {s['id']: s for s in pack['sentences']}
    previous_texts = {text(s) for s in pack['sentences']}
    extra = json.loads(REFS.read_bytes())['references']
    known_sources = {r['id'] for r in pack['references']}
    assert len(extra) == len({r['id'] for r in extra}) == 11
    assert not known_sources & {r['id'] for r in extra}
    pack['references'] += extra
    grammar_path, reading_path, _ = INPUTS
    g, coverage = grammar(grammar_path, pack)
    assert len(g['items']) == len(g['lessons']) == 8
    assert len(g['sentences']) == len(g['exercises']) == 48
    assert coverage == {name: [f'gn2k{i:03}'] for i, name in enumerate(PATTERNS, 1)}
    assert Counter(e['targetID'] for e in g['exercises']) == {
        'gn2k%03d' % i: 6 for i in range(1, 9)}
    known = set(original_ids)
    for item in g['items']:
        assert item['id'] not in known
        assert set(item['prerequisiteIDs']) <= known, item['id']
        assert len(item['prerequisiteIDs']) == len(set(item['prerequisiteIDs']))
        known.add(item['id'])
    r = readings(reading_path, dict(pack, items=pack['items'] + g['items']))
    assert len(r['readings']) == 10 and len(r['sentences']) == 60
    assert not {'rn2k%03d' % i for i in range(1, 11)} & {a['id'] for a in pack['readings']}
    source_sentences = {s['id']: s for s in g['sentences'] + r['sentences']}
    assert len(source_sentences) == 108
    for a in r['readings']:
        assert a['id'] not in {x['id'] for x in pack['readings']}
        assert set(a['grammarIDs']) <= known, a['id']
        assert len(a['sentenceIDs']) == 6
        assert len(a['paragraphs']) == len(a['questions']) == 2
        assert all(v['itemID'] for v in a['vocabulary']), a['id']
        assert 500 <= sum(len(text(source_sentences[sid])) for sid in a['sentenceIDs']) <= 650, a['id']
        assert all(q['evidenceSentenceIDs'] for q in a['questions'])
    assert all(text(s) not in previous_texts for s in source_sentences.values())
    assert len({text(s) for s in source_sentences.values()}) == len(source_sentences)
    check_links(g, r, source_sentences)
    protected = check_isolation(original_sentences, pack['readings'], g, r)
    # The expected IDs come from the selected sense, not from resolver output.
    critical = [
        ('sgn2k001b', '話し合', 'vn3g023'),
        ('sgn2k001c', 'モデル', 'vn2s001'),
        ('sgn2k001e', '触', 'vn4j001'),
        ('sgn2k001e', 'レンズ', 'vn2s004'),
        ('sgn2k001e', 'カバー', 'vn2s012'),
        ('sgn2k002a', '溜', 'vn2s046'),
        ('sgn2k002e', '遠ざ', 'vn3f147'),
        ('sgn2k003b', '受け取', 'vn6157'),
        ('sgn2k003c', 'カラー', 'vn2s006'),
        ('sgn2k003c', 'プリント', 'vn2s019'),
        ('sgn2k004a', '痛み', 'vn3l041'),
        ('sgn2k005e', '開', 'vn4o001'),
        ('sgn2k006b', 'プログラム', 'vn2s003'),
        ('sgn2k006f', '持ち帰', 'vn3m049'),
        ('sgn2k007b', '灰色', 'vn2s008'),
        ('sgn2k007b', '校舎', 'vn2k015'),
        ('sgn2k007e', '言', 'v0168'),
        ('sgn2k008c', '構', 'vn4i102'),
        ('rn2k001sa', 'バンド', 'vn2s016'),
        ('rn2k001sb', '近づ', 'vn6206'),
        ('rn2k001sd', 'ステージ', 'vn2s017'),
        ('rn2k001sd', 'ロビー', 'vn2s021'),
        ('rn2k001sf', '知ら', 'vn6168'),
        ('rn2k002sf', 'シリーズ', 'vn2s018'),
        ('rn2k003sa', '高', 'v0041'),
        ('rn2k003sc', '重量', 'vn2s035'),
        ('rn2k004sa', '交換', 'vn3i070'),
        ('rn2k004sa', '開', 'vn4o002'),
        ('rn2k004sc', 'パンツ', 'vn2s076'),
        ('rn2k004sd', 'パンツ', 'vn2s076'),
        ('rn2k004sf', '靴', 'v0209'),
        ('sgn2k005c', '休み', 'v0080'),
        ('sgn2k006e', '合', 'vn4801'),
        ('rn2k005sa', '電話に出', 'vn4438'),
        ('rn2k005sc', '抜', 'vn4869'),
        ('rn2k006sa', '描', 'vn5035'),
        ('rn2k006sa', '引', 'vn5s002'),
        ('rn2k006sc', '重', 'vn3f089'),
        ('rn2k007sd', '方', 'vn3x003'),
        ('rn2k008sa', '方', 'vn5710'),
        ('rn2k008sb', '止める', 'v0320'),
        ('rn2k008sd', '受け取', 'vn6157'),
        ('rn2k009sa', '開', 'v0106'),
        ('rn2k009sd', '開', 'v0304'),
        ('rn2k009se', '重', 'vn3f088'),
        ('rn2k010sa', '行', 'vn3i162'),
        ('rn2k010se', 'まとめ', 'vn4r001'),
        ('rn2k010sf', '開', 'vn4o001'),
    ]
    for sid, surface, expected in critical:
        found = [s['itemID'] for s in source_sentences[sid]['segments'] if s['text'] == surface]
        assert found and set(found) == {expected}, (sid, surface, found, expected)
    nonlexical = []
    for source, kind in [(grammar_path, 'C'), (reading_path, 'S')]:
        for line in source.read_text().splitlines():
            f = line.split('\t')
            if f[0] != kind: continue
            markup = f[3 if kind == 'C' else 4]
            for surface, ruby, lemma in RUBY.findall(markup):
                if lemma == '-': nonlexical.append((f[1], f[2], surface, ruby))
    allowed_nonlexical = {'方', '十五', 'とき', '時'}
    assert all(surface in allowed_nonlexical for _, _, surface, _ in nonlexical)
    assert sum(s['reading'] is not None and s['itemID'] is None
               for sentence in source_sentences.values() for s in sentence['segments']) == len(nonlexical)
    batches = {}
    for entry, batch in zip(ENTRIES, [g, r]):
        batches['content/batches/' + entry['batch']] = encoded(batch)
        for key in COLLECTIONS:
            pack[key] += batch.get(key, [])
    validate(pack)
    runtime = encoded(pack)
    metadata = {p: json.loads(old_content()[p]) for p in [
        'content/catalog.json', 'content/manuscripts.json', 'content/syllabus.json', LEGACY]}
    metadata['content/catalog.json']['references'] += extra
    metadata['content/manuscripts.json']['entries'] += ENTRIES
    syllabus = metadata['content/syllabus.json']['grammarCoverage']
    for pattern, ids in coverage.items():
        assert 'N2:' + pattern not in syllabus
        syllabus['N2:' + pattern] = dict(itemIDs=ids, note='对比、反预期与限定表达。接续变体合组，在语境题与普通阅读中辨认。')
    metadata[LEGACY]['runtimeResourceSHA256'] = sha(runtime)
    report = dict(
        baselineCommit=BASE, baselineResourceSHA256=sha(resource), runtimeResourceSHA256=sha(runtime),
        registered=True, grammarFunctionCredit=len(g['items']), referencePatternCredit=len(coverage),
        newWordRootCredit=0, grammarQuestions=len(g['exercises']),
        ordinaryReadings=8, assessmentReadings=2, readingQuestions=sum(len(a['questions']) for a in r['readings']),
        resolvedGrammarWordOccurrences=sum(bool(s['itemID']) for a in g['sentences'] for s in a['segments']),
        resolvedReadingWordOccurrences=sum(len(a['vocabulary']) for a in r['readings']),
        unresolvedAnnotatedLexicalOccurrences=0,
        readingLengths={a['id']:sum(len(text(source_sentences[sid])) for sid in a['sentenceIDs']) for a in r['readings']},
        criticalSenseBindings=[dict(sentenceID=sid, text=surface, itemID=wid) for sid,surface,wid in critical],
        nonlexicalAnnotations=[dict(targetID=target,key=key,text=surface,reading=ruby) for target,key,surface,ruby in nonlexical],
        protectedEarlierAssessments=protected, heldoutFragmentLength=20,
        protectedAcrossBlockBoundaries=True,
        sourceSHA256=dict(source_hashes), independentLanguageReviews=0, nativeIOSExecuted=False)
    return runtime, metadata, batches, report


def sources():
    return tuple((path.name, sha(path.read_bytes())) for path in INPUTS)


def check_prior_changes(resource=None, workflow=None):
    runtime, metadata, batches, report = reconstruct(sources())
    actual = (ROOT / RESOURCE).read_bytes() if resource is None else resource
    assert actual == runtime, 'Contrast chapter or prior course differs from reconstruction'
    assert (workflow if workflow is not None else (ROOT / WORKFLOW).read_bytes()) == previous(WORKFLOW)
    assert json.loads(REVIEW.read_bytes()) == report
    for path, before in old_content().items():
        data = (ROOT / path).read_bytes()
        assert (json.loads(data) == metadata[path] if path in metadata else data == before), ('Historical content changed', path)
    for path, expected in batches.items():
        assert (ROOT / path).read_bytes() == expected, path
    return report


if __name__ == '__main__':
    result = check_prior_changes()
    print(json.dumps({k: v for k, v in result.items() if not isinstance(v, list)}, indent=2))
