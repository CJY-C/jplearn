"""Rebuild the journeys chapter from the Build 42 course and verify its links."""
from functools import lru_cache
import json
from pathlib import Path
import re
import subprocess
import sys

import check_n2_school as school
from build_content import COLLECTIONS, ROOT, validate
from compile_readings import compile_manuscript as compile_readings
from compile_words import compile_manuscript as compile_words
from reading_isolation import check_isolation, text
from word_chapter import check_primary, digest, encoded, verify_examples, verify_words

BASE = '97d2ed434da9fc4d08f8fc45a072106a32a3390f'
RESOURCE = 'Sources/LearningCore/Resources/foundation.json'
LEGACY = 'content/staging/n2-context-and-mediation-review.json'
MANIFEST = 'content/manuscripts.json'
FACTS = ROOT / 'content/staging/n2-journey-sources.json'
ENTRIES = [
    dict(kind='word', source='n2-journeys-and-directions.tsv', batch='147-n2-journeys-and-directions.json'),
    dict(kind='reading', source='n2-journey-readings.tsv', batch='148-n2-journey-readings.json'),
]
WORDS, READINGS = [ROOT / 'content/authoring' / e['source'] for e in ENTRIES]
SNAPSHOT = dict(throughSource='n2-house-and-clothing.tsv', wordSourcesThrough='n2-house-and-clothing.tsv')
BINDINGS = [
    ('svn2u002a', '一', 'いち', 'vn5501'), ('svn2u005a', '入', 'い', 'vn5022'),
    ('svn2u014b', '引', 'ひ', 'vn5224'), ('svn2u027a', '曲', 'ま', 'vn5248'),
    ('svn2u033b', '回', 'まわ', 'vn5766'), ('svn2u042b', '発', 'た', 'vn2u042'),
    ('svn2u044b', '泊', 'と', 'vn2u044'), ('svn2u046a', '渡', 'わた', 'vn5234'),
    ('rn2m001sa', '来', 'こ', 'v0031'), ('rn2m001sa', '空', 'あ', 'vn4402'),
    ('rn2m001sc', '方', 'ほう', 'vn3x003'), ('rn2m001sf', '腰掛', 'こしか', 'vn2s045'),
    ('rn2m003sa', '方', 'かた', 'vn5710'), ('rn2m003sa', '会', 'かい', 'vn4i177'),
    ('rn2m003se', '降', 'お', 'v0307'), ('rn2m003sf', '行', 'ぎょう', 'vn3i162'),
    ('rn2m003sf', '並', 'なら', 'vn5227'),
]
GRAMMAR = {
    ('rn2m001sd', '限'): ('かぎ', 'gn2a006'),
    ('rn2m002sc', '上'): ('うえ', 'gn2a012'),
    ('rn2m002sc', '限'): ('かぎ', 'gn2c008'),
    ('rn2m003sc', '限'): ('かぎ', 'gn2g001'),
    ('rn2m003sd', '限'): ('かぎ', 'gn2c007'),
}


@lru_cache(maxsize=None)
def previous(path):
    return subprocess.check_output(['git', 'show', f'{BASE}:{path}'], cwd=ROOT)


def verify_links(words, reading, pack):
    verify_examples(words, pack, count=60, lesson_count=12)
    old = {s['id']: s for s in pack['sentences']}
    sentences = {s['id']: s for s in words['sentences'] + reading['sentences']}
    bodies = set(map(text, sentences.values()))
    assert len(bodies) == 138 and bodies.isdisjoint(map(text, old.values()))
    assert [r['purpose'] for r in reading['readings']] == ['practice', 'practice', 'assessment']
    links = {u['readingID']: u['id'] for u in words['lessons'] if u['readingID']}
    assert links == {'rn2m001': 'lvn2u08', 'rn2m002': 'lvn2u10'}
    assert all(len(u['itemIDs']) == 5 for u in words['lessons'])
    for sid, surface, pronunciation, wid in BINDINGS:
        found = [(s['reading'], s['itemID']) for s in sentences[sid]['segments'] if s['text'] == surface]
        assert found == [(pronunciation, wid)], ('Wrong reading or sense', sid, surface)
    known = {w['id'] for w in pack['items'] if w['kind'] != 'word'}
    word_units = {w: u['id'] for u in words['lessons'] for w in u['itemIDs']}
    grammar = {}
    for article in reading['readings']:
        rid = article['id']
        sids = article['sentenceIDs']
        assert len(sids) == 6 and len(article['paragraphs']) == len(article['questions']) == 3
        assert article['grammarIDs'] and set(article['grammarIDs']) <= known
        body = ''.join(text(sentences[s]) for s in sids)
        assert 500 <= len(re.sub('[^一-龯ぁ-んァ-ヶー]', '', body)) <= len(body) <= 650
        assert all(v['itemID'] for v in article['vocabulary'])
        units = [word_units[v['itemID']] for v in article['vocabulary'] if v['itemID'] in word_units]
        assert len(set(units)) >= 4
        if rid in links:
            assert max(units) == links[rid], ('Reading assigned before its new vocabulary', rid)
        for q in article['questions']:
            assert len(set(q['evidenceSentenceIDs'])) >= 2 and set(q['evidenceSentenceIDs']) <= set(sids)
        for sid in sids:
            for part in sentences[sid]['segments']:
                if part['reading'] and not part['itemID']:
                    key = sid, part['text']
                    assert key not in grammar and key in GRAMMAR, ('Unlinked word', key)
                    owner = GRAMMAR[key][1]
                    assert owner in article['grammarIDs']
                    grammar[key] = part['reading'], owner
    assert grammar == GRAMMAR
    check_isolation(old, pack['readings'], words, reading, expected_count=93)


@lru_cache(maxsize=1)
def reconstruct(fingerprints):
    assert fingerprints == (
        'a7df60db900d378559b6746fa591bc60717c9ab049d04d565b02de4822d7327e',
        'a3669479a0e56ec4f34502a8580a2cb833153f21592671502b9b496516c1f1d9',
        'f73edebe6346ff0655db8f7c8cd95acb0878db2bcd0deb7cbc9c01bea1182da1')
    baseline = previous(RESOURCE)
    assert digest(baseline) == 'add86623d705c771668beba03bf63cf8e132e973c2906eb857a6d92cbc8f684c'
    pack = json.loads(baseline)
    words = compile_words(WORDS, pack)
    verify_words(words['items'], json.loads(FACTS.read_bytes())['entries'], pack['items'],
                 prefix='vn2u', count=60, allowed_misc={'abbreviation'})
    reading = compile_readings(READINGS, dict(pack, items=pack['items'] + words['items']))
    verify_links(words, reading, pack)
    files = {}
    for e, batch in zip(ENTRIES, (words, reading)):
        files['content/batches/' + e['batch']] = encoded(batch)
        for key in COLLECTIONS:
            pack[key] += batch.get(key, [])
    validate(pack)
    runtime = encoded(pack)
    manifest = json.loads(previous(MANIFEST))
    manifest['entries'].extend(ENTRIES)
    manifest['vocabularySnapshots'].append(SNAPSHOT)
    legacy = json.loads(previous(LEGACY))
    legacy['runtimeResourceSHA256'] = digest(runtime)
    files.update({MANIFEST: encoded(manifest), LEGACY: encoded(legacy)})
    return runtime, files


def expected():
    return reconstruct(tuple(digest(p.read_bytes()) for p in [WORDS, READINGS, FACTS]))


def check_prior_changes(resource=None):
    runtime, files = expected()
    school.check_prior_changes(resource=resource)
    actual = school.previous(RESOURCE)
    assert actual == runtime, 'Journey chapter or prior course differs from reconstruction'
    for path, data in files.items():
        actual = school.previous(path) if path in (MANIFEST, LEGACY) else (ROOT / path).read_bytes()
        assert actual == data, ('Historical content changed', path)
    return dict(newRoots=60, contexts=120, lessons=12, practice=2, assessments=1, previousAssessments=93,
                runtimeSHA256=digest(runtime))


if __name__ == '__main__':
    print(check_prior_changes())
    if len(sys.argv) == 2:
        batches = [json.loads((ROOT / 'content/batches' / e['batch']).read_bytes()) for e in ENTRIES]
        print(check_primary(Path(sys.argv[1]), FACTS, batches))
