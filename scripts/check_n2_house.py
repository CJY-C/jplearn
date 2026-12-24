"""Verify the house and clothing vocabulary against the pre-expansion course."""
from functools import lru_cache
import json
from pathlib import Path
import subprocess
import sys

from build_content import COLLECTIONS, ROOT, validate
from compile_words import compile_manuscript
from reading_isolation import check_isolation
import word_chapter
from word_chapter import digest, encoded
import check_n2_journey as journey

BASE = '92b2184c09cdc3e8a7833fc025232fb72f084d39'
RESOURCE = 'Sources/LearningCore/Resources/foundation.json'
LEGACY = 'content/staging/n2-context-and-mediation-review.json'
MANIFEST = 'content/manuscripts.json'
ENTRY = dict(kind='word', source='n2-house-and-clothing.tsv', batch='146-n2-house-and-clothing.json')
SOURCE = ROOT / 'content/authoring' / ENTRY['source']
FACTS = ROOT / 'content/staging/n2-house-sources.json'
BATCH = 'content/batches/' + ENTRY['batch']
SNAPSHOT = dict(throughSource='n2-stance-readings.tsv', wordSourcesThrough='n2-tools-motion-and-description.tsv')


@lru_cache(maxsize=None)
def previous(path):
    return subprocess.check_output(['git', 'show', f'{BASE}:{path}'], cwd=ROOT)


def verify_words(items, facts, old):
    word_chapter.verify_words(items, facts, old, prefix='vn2t', count=40,
                              allowed_misc={'word usually written using kana alone'})


def verify_examples(batch, pack):
    word_chapter.verify_examples(batch, pack, count=40, lesson_count=8)
    examples = {s['id']: s for s in batch['sentences']}
    old = {s['id']: s for s in pack['sentences']}
    check_isolation(old, pack['readings'], batch, dict(sentences=[], readings=[]), expected_count=93)
    for sid, surface, reading, target in [
        ('008b', '曲', 'ま', 'vn5248'), ('009b', '覚', 'さ', 'vn6124'),
        ('013a', '入', 'い', 'vn5022'),
        ('021a', '着', 'き', 'v0311'), ('025b', '開', 'あ', 'v0106'),
        ('028a', '開', 'ひら', 'vn4o001'), ('028b', '閉', 'と', 'vn3a001'),
        ('033a', '着', 'き', 'v0311'),
    ]:
        segment, = [s for s in examples['svn2t' + sid]['segments'] if s['text'] == surface]
        assert (segment['reading'], segment['itemID']) == (reading, target), (sid, segment)


@lru_cache(maxsize=1)
def reconstruct(source_sha, facts_sha):
    assert facts_sha == '6d1157715e01b6393432330b08483acaf12f76174380df1584f7f4e78b31079d'
    assert source_sha == '7c86496b9cfffb7af8a4ecff12eb9c8f73a611e6a9156696d153a433c8f892cb'
    pack = json.loads(previous(RESOURCE))
    batch = compile_manuscript(SOURCE, pack)
    verify_words(batch['items'], json.loads(FACTS.read_bytes())['entries'], pack['items'])
    verify_examples(batch, pack)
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
    journey.check_prior_changes(resource=resource)
    actual = journey.previous(RESOURCE)
    assert actual == runtime, 'House chapter or prior course differs from reconstruction'
    for path, data in files.items():
        value = journey.previous(path) if path in (MANIFEST, LEGACY) else (ROOT / path).read_bytes()
        assert value == data, ('Historical content changed', path)
    return dict(newRoots=40, contexts=80, lessons=8, previousAssessments=93, runtimeSHA256=digest(runtime))


def check_primary(directory):
    return word_chapter.check_primary(directory, FACTS, [json.loads((ROOT / BATCH).read_bytes())])


if __name__ == '__main__':
    print(check_prior_changes())
    if len(sys.argv) == 2:
        print(check_primary(Path(sys.argv[1])))
