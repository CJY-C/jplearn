"""Verify commerce and workplace vocabulary and preserve all earlier reading assessments."""
from functools import lru_cache
import json
from pathlib import Path
import subprocess
import sys

import check_n2_scene as scene
from build_content import COLLECTIONS, ROOT, validate
from compile_words import compile_manuscript
from reading_isolation import check_isolation
from word_chapter import check_primary, digest, encoded, verify_examples, verify_words

BASE = 'e2ba1ea2308fec41ead5d7eb7bcc7cc0ff6c06f5'
RESOURCE = 'Sources/LearningCore/Resources/foundation.json'
LEGACY = 'content/staging/n2-context-and-mediation-review.json'
MANIFEST = 'content/manuscripts.json'
ENTRY = dict(kind='word', source='n2-commerce-and-work.tsv', batch='152-n2-commerce-and-work.json')
BATCH = 'content/batches/' + ENTRY['batch']
SOURCE = ROOT / 'content/authoring' / ENTRY['source']
FACTS = ROOT / 'content/staging/n2-commerce-sources.json'
SNAPSHOT = dict(throughSource='n2-roles-readings.tsv', wordSourcesThrough='n2-school-and-arts.tsv')


@lru_cache(maxsize=None)
def previous(path):
    return subprocess.check_output(['git', 'show', f'{BASE}:{path}'], cwd=ROOT)


def verify_links(batch, pack):
    # Productive counters are annotated separately, without crediting 人 (ひと) or 月 (つき).
    suffixes = [('svn2w' + key, '人', 'にん') for key in ('002b', '004a')]
    suffixes += [('svn2w' + key, '月', 'がつ') for key in ('016a', '016b', '016b', '017a', '017b', '018a', '018b')]
    verify_examples(batch, pack, count=40, lesson_count=8, suffixes=suffixes)
    assert all(len(u['itemIDs']) == 5 and u['readingID'] is None for u in batch['lessons'])
    check_isolation({s['id']: s for s in pack['sentences']}, pack['readings'], batch,
                    dict(sentences=[], readings=[]), expected_count=96)
    examples = {s['id']: s['segments'] for s in batch['sentences']}
    for sid, surface, pronunciation, owner in [
        ('008b', 'かけ', 'かけ', 'vn5422'), ('009a', '電話に出る', 'でんわにでる', 'vn4438'),
        ('010a', '話', 'はなし', 'v0071'), ('011b', '付', 'つ', 'vn3i084'),
        ('016a', '四', 'し', 'vn5504'), ('017b', '九', 'く', 'vn5509'),
        ('018a', '二', 'に', 'vn5502'), ('020b', '載', 'の', 'vn3k011'),
        ('028b', '引く', 'ひく', 'vn5s001'), ('028b', '二', 'に', 'vn5502'),
        ('033a', '分', 'ぶん', 'vn3u013'), ('036b', '働', 'はたら', 'v0076'),
        ('036b', '少', 'すく', 'vn5215'), ('039b', '何', 'なん', 'v0024'),
    ]:
        seen = [(s['reading'], s['itemID']) for s in examples['svn2w' + sid] if s['text'] == surface]
        assert seen == [(pronunciation, owner)], ('Unexpected reading or sense', sid, seen)
    assert {i['text']: i['acceptedReadings'] for i in batch['items'] if i.get('acceptedReadings')} == {
        '早口': ['はやぐち'], '船便': ['せんびん'], 'ボーナス': ['ぼなす']}


@lru_cache(maxsize=1)
def reconstruct(source_sha, facts_sha):
    assert source_sha == '1f162ac184bc0e9c3cea978fd7f6f9d444153274bac3de3f1678b1f55765c357'
    assert facts_sha == 'b6ca19792bfe11d5c6b07b202e63d0a760c769096e8c3fba8d80c2a7a1d08ee4'
    baseline = previous(RESOURCE)
    assert digest(baseline) == '437028af7344c64acf93f8ee2a2f2a0d05ecc227012e05cd0e57294319b9e5c0'
    pack = json.loads(baseline)
    batch = compile_manuscript(SOURCE, pack)
    verify_words(batch['items'], json.loads(FACTS.read_bytes())['entries'], pack['items'],
                 prefix='vn2w', count=40, allowed_misc={'abbreviation'})
    verify_links(batch, pack)
    for key in COLLECTIONS:
        pack[key] += batch.get(key, [])
    validate(pack)
    runtime = encoded(pack)
    manifest = json.loads(previous(MANIFEST))
    manifest['entries'].append(ENTRY)
    manifest['vocabularySnapshots'].append(SNAPSHOT)
    legacy = json.loads(previous(LEGACY))
    legacy['runtimeResourceSHA256'] = digest(runtime)
    return runtime, {MANIFEST: encoded(manifest), LEGACY: encoded(legacy), BATCH: encoded(batch)}


def expected():
    return reconstruct(digest(SOURCE.read_bytes()), digest(FACTS.read_bytes()))


def check_prior_changes(resource=None):
    runtime, files = expected()
    scene.check_prior_changes(resource=resource)
    actual = scene.previous(RESOURCE)
    assert actual == runtime, 'Commerce, Roles, School chapter or prior course differs from reconstruction'
    for path, data in files.items():
        actual = scene.previous(path) if path in (MANIFEST, LEGACY) else (ROOT / path).read_bytes()
        assert actual == data, ('Historical content changed', path)
    return dict(newRoots=40, contexts=80, lessons=8, previousAssessments=96, runtimeSHA256=digest(runtime))


if __name__ == '__main__':
    print(check_prior_changes())
    if len(sys.argv) == 2:
        print(check_primary(Path(sys.argv[1]), FACTS, [json.loads((ROOT / BATCH).read_bytes())]))
