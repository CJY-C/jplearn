"""Verify spatial narration vocabulary and preserve all earlier reading assessments."""
import csv
import io
import zipfile
from functools import lru_cache
import json
from pathlib import Path
import subprocess
import sys

from build_content import COLLECTIONS, ROOT, validate
from compile_words import compile_manuscript
from reading_isolation import check_isolation
from word_links import kana
from word_chapter import digest, encoded, verify_examples, verify_dictionary, verify_primary_dictionary

BASE = '84a62e8164e73dad889b4168556ce3c6c659baee'
RESOURCE = 'Sources/LearningCore/Resources/foundation.json'
LEGACY = 'content/staging/n2-context-and-mediation-review.json'
MANIFEST = 'content/manuscripts.json'
ENTRY = dict(kind='word', source='n2-scene-and-motion.tsv', batch='153-n2-scene-and-motion.json')
BATCH = 'content/batches/' + ENTRY['batch']
SOURCE = ROOT / 'content/authoring' / ENTRY['source']
FACTS = ROOT / 'content/staging/n2-scene-sources.json'
SNAPSHOT = dict(throughSource='n2-commerce-and-work.tsv', wordSourcesThrough='n2-commerce-and-work.tsv')


@lru_cache(maxsize=None)
def previous(path):
    return subprocess.check_output(['git', 'show', f'{BASE}:{path}'], cwd=ROOT)


def verify_links(batch, pack):
    verify_examples(batch, pack, count=40, lesson_count=8)
    assert all(len(u['itemIDs']) == 5 and u['readingID'] is None for u in batch['lessons'])
    check_isolation({s['id']: s for s in pack['sentences']}, pack['readings'], batch,
                    dict(sentences=[], readings=[]), expected_count=96)
    examples = {s['id']: s['segments'] for s in batch['sentences']}
    for sid, surface, sound, owner in [
        ('003a', '触', 'ふ', 'vn4j001'), ('012b', '移', 'うつ', 'vn3c068'),
        ('015b', '流れる', 'ながれる', 'vn3z006'), ('016b', '下', 'くだ', 'vn6117'),
        ('018a', '行く手', 'ゆくて', 'vn2x018'), ('022a', '広', 'ひろ', 'vn3k002'),
        ('023b', '閉', 'し', 'v0107'), ('029b', '動', 'うご', 'vn5763'),
        ('034a', '方', 'ほう', 'vn3x003'), ('037a', '方', 'ほう', 'vn3x003'),
    ]:
        seen = [(s['reading'], s['itemID']) for s in examples['svn2x' + sid] if s['text'] == surface]
        assert seen == [(sound, owner)], ('Unexpected reading or sense', sid, seen)
    assert {i['text']: i['acceptedReadings'] for i in batch['items'] if i.get('acceptedReadings')} == {
        '人影': ['じんえい'], '両端': ['りょうはし', 'りょうはじ'], '外側': ['がいそく']}


def check_primary(directory):
    # Frequency ranks are only an authoring filter. No rank or corpus text is bundled.
    facts = json.loads(FACTS.read_bytes())
    verify_primary_dictionary(directory, facts)
    spec = facts['selection']
    path = directory / 'BCCWJ_frequencylist_suw_ver1_1.zip'
    assert digest(path.read_bytes()) == spec['archiveSHA256']
    wanted = {(f['word'], f['reading'], f['partOfSpeech']) for f in facts['entries']}
    assert len(wanted) == 40
    with zipfile.ZipFile(path) as z, z.open('BCCWJ_frequencylist_suw_ver1_1.tsv') as f:
        for row in csv.DictReader(io.TextIOWrapper(f, encoding='utf-8'), delimiter='\t'):
            key = row['lemma'], kana(row['lForm']), row['pos']
            if key not in wanted:
                continue
            ranks = [row[name + '_rank'] for name in spec['registers']]
            if sum(r.isdigit() and 0 < int(r) <= spec['maxRank'] for r in ranks) >= spec['minRegisters']:
                wanted.remove(key)
    assert not wanted, ('Unverified book selection', wanted)
    return dict(verifiedEntries=40, levelBasis=spec['levelBasis'])


@lru_cache(maxsize=1)
def reconstruct(source_sha, facts_sha):
    assert source_sha == '62721f0f8f57c55f4ae9e82c162db94567a74d69be8fd8340049f33f68457d62'
    assert facts_sha == 'ae3625bc643946fbe8729b0869e87464a669abc82bd8b4650e2b53bf48e69ae8'
    baseline = previous(RESOURCE)
    assert digest(baseline) == '311c6e6cba294a5b8bae5df98ba6f33d7fc3c9926c78d97456725b0287ae1c0c'
    pack = json.loads(baseline)
    batch = compile_manuscript(SOURCE, pack)
    facts = json.loads(FACTS.read_bytes())['entries']
    verify_dictionary(batch['items'], facts, pack['items'], prefix='vn2x', count=40, allowed_misc=set())
    for item, fact in zip(batch['items'], facts):
        assert item['level'] == 'N2' and item['text'] == fact['word'] and item['reading'] == fact['reading']
        assert set(item['sourceIDs']) == {'projectopen', 'jmdict'}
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
    actual = (ROOT / RESOURCE).read_bytes() if resource is None else resource
    assert actual == runtime, 'Scene, Commerce, Roles, School chapter or prior course differs from reconstruction'
    for path, data in files.items():
        actual = (ROOT / path).read_bytes()
        assert actual == data, ('Historical content changed', path)
    return dict(newRoots=40, contexts=80, lessons=8, previousAssessments=96, runtimeSHA256=digest(runtime))


if __name__ == '__main__':
    print(check_prior_changes())
    if len(sys.argv) == 2:
        print(check_primary(Path(sys.argv[1])))
