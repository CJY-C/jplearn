"""Verify classroom and arts vocabulary and preserve all earlier reading assessments."""
from functools import lru_cache
import json
from pathlib import Path
import subprocess
import sys

import check_n2_roles as roles
from build_content import COLLECTIONS, ROOT, validate
from compile_words import compile_manuscript
from reading_isolation import check_isolation
from word_chapter import check_primary, digest, encoded, verify_examples, verify_words

BASE = 'b4371a88a3b17ac7acd20097521b87b57f8dabaf'
RESOURCE = 'Sources/LearningCore/Resources/foundation.json'
LEGACY = 'content/staging/n2-context-and-mediation-review.json'
MANIFEST = 'content/manuscripts.json'
ENTRY = dict(kind='word', source='n2-school-and-arts.tsv', batch='149-n2-school-and-arts.json')
BATCH = 'content/batches/' + ENTRY['batch']
SOURCE = ROOT / 'content/authoring' / ENTRY['source']
FACTS = ROOT / 'content/staging/n2-school-sources.json'
SNAPSHOT = dict(throughSource='n2-journey-readings.tsv', wordSourcesThrough='n2-journeys-and-directions.tsv')


@lru_cache(maxsize=None)
def previous(path):
    return subprocess.check_output(['git', 'show', f'{BASE}:{path}'], cwd=ROOT)


def verify_links(batch, pack):
    verify_examples(batch, pack, count=40, lesson_count=8)
    assert all(len(u['itemIDs']) == 5 and u['readingID'] is None for u in batch['lessons'])
    check_isolation({s['id']: s for s in pack['sentences']}, pack['readings'], batch,
                    dict(sentences=[], readings=[]), expected_count=94)
    examples = {s['id']: s['segments'] for s in batch['sentences']}
    for sid, surface, pronunciation, owner, count in [
        ('001a', '通', 'かよ', 'vn6110', 1), ('002a', '渡', 'わた', 'vn5234', 1),
        ('007a', '終', 'お', 'vn5775', 1), ('011b', '確', 'たし', 'vn6162', 1),
        ('016a', '上', 'あ', 'vn6101', 1), ('017b', '点', 'てん', 'vn3a133', 2),
        ('022a', '分', 'わ', 'v0101', 1), ('025b', '載', 'の', 'vn3k011', 1),
        ('032b', '並', 'なら', 'vn5227', 1), ('038b', '閉', 'と', 'vn3a001', 1),
        ('040a', '歌', 'うた', 'vn5041', 1), ('040b', '訪', 'たず', 'vn6173', 1),
    ]:
        seen = [(s['reading'], s['itemID']) for s in examples['svn2v' + sid] if s['text'] == surface]
        assert seen == [(pronunciation, owner)] * count, ('Unexpected reading or sense', sid, seen)


@lru_cache(maxsize=1)
def reconstruct(source_sha, facts_sha):
    assert source_sha == '772c3189bc18f05566ee07c4ea4dde510918817c9571c9fd1c0f1ea8c7f1b719'
    assert facts_sha == '590117cb8a4377d567ee1d8d3a106274bb9706b5d1f5959e0a281e862b89bdda'
    baseline = previous(RESOURCE)
    assert digest(baseline) == '80c0ea87455e2fd89198c1fd6ede92bad081159025fa9130aa599786b666a219'
    pack = json.loads(baseline)
    batch = compile_manuscript(SOURCE, pack)
    verify_words(batch['items'], json.loads(FACTS.read_bytes())['entries'], pack['items'],
                 prefix='vn2v', count=40, allowed_misc={'abbreviation'})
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
    roles.check_prior_changes(resource=resource)
    actual = roles.previous(RESOURCE)
    assert actual == runtime, 'School chapter or prior course differs from reconstruction'
    for path, data in files.items():
        actual = roles.previous(path) if path in (MANIFEST, LEGACY) else (ROOT / path).read_bytes()
        assert actual == data, ('Historical content changed', path)
    return dict(newRoots=40, contexts=80, lessons=8, previousAssessments=94, runtimeSHA256=digest(runtime))


if __name__ == '__main__':
    print(check_prior_changes())
    if len(sys.argv) == 2:
        print(check_primary(Path(sys.argv[1]), FACTS, [json.loads((ROOT / BATCH).read_bytes())]))
