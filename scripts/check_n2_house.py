"""Verify the house and clothing vocabulary against the pre-expansion course."""
from functools import lru_cache
import gzip
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tarfile
import xml.etree.ElementTree as ET

from build_content import COLLECTIONS, ROOT, validate
from compile_words import compile_manuscript
from reading_isolation import check_isolation, text, fragments
from word_links import kana

BASE = '92b2184c09cdc3e8a7833fc025232fb72f084d39'
RESOURCE = 'Sources/LearningCore/Resources/foundation.json'
LEGACY = 'content/staging/n2-context-and-mediation-review.json'
MANIFEST = 'content/manuscripts.json'
ENTRY = dict(kind='word', source='n2-house-and-clothing.tsv', batch='146-n2-house-and-clothing.json')
SOURCE = ROOT / 'content/authoring' / ENTRY['source']
FACTS = ROOT / 'content/staging/n2-house-sources.json'
BATCH = 'content/batches/' + ENTRY['batch']
SNAPSHOT = dict(throughSource='n2-stance-readings.tsv', wordSourcesThrough='n2-tools-motion-and-description.tsv')


def encoded(value):
    return (json.dumps(value, ensure_ascii=False, indent=2) + '\n').encode()


def digest(data):
    return hashlib.sha256(data).hexdigest()


@lru_cache(maxsize=None)
def previous(path):
    return subprocess.check_output(['git', 'show', f'{BASE}:{path}'], cwd=ROOT)


def verify_words(items, facts, old):
    assert len(items) == len(facts) == 40
    seen = {i.get('jmdictEntryID') for i in old}
    forms = {i['text'] for i in old if i['kind'] == 'word'}
    for i, (word, fact) in enumerate(zip(items, facts), 1):
        entry, ref = fact['dictionaryEntry'], fact['reference']
        assert word['id'] == fact['id'] == f'vn2t{i:03}'
        assert word['level'] == ref['level'] == 'N2'
        assert word['jmdictEntryID'] == ref['jmdict_id'] == entry['entryID']
        assert not word.get('lexemeID') and entry['entryID'] not in seen
        seen.add(entry['entryID'])
        spellings = {s['text'] for s in entry['spellings'] if not s['information']}
        written = spellings | {r['reading'] for r in entry['readings']}
        assert word['text'] == ref['word'] and word['text'] in written
        assert written.isdisjoint(forms)
        forms.update(written)
        assert word['reading'] == kana(ref['reading']) and word['romaji'] == ref['romaji']
        assert word['meaning'] == fact['meaning']
        senses = [s for s in entry['senses'] if s['ordinal'] in fact['selectedSenses']]
        assert senses and len(senses) == len(fact['selectedSenses'])
        allowed = {'gikun (meaning as reading) or jukujikun (special kanji reading)'} if word['text'] == '浴衣' else set()
        for reading in [word['reading'], *word.get('acceptedReadings', [])]:
            records = [r for r in entry['readings'] if kana(r['reading']) == reading
                       and (not r['restrictions'] or word['text'] in r['restrictions'])
                       and set(r['information']) <= allowed]
            assert records, ('Unverified reading', word['id'], reading)
            for sense in senses:
                assert not sense['spellings'] or word['text'] in sense['spellings']
                assert not sense['readings'] or any(r['reading'] in sense['readings'] for r in records)
                assert not sense['dialect'] and set(sense['misc']) <= {'word usually written using kana alone'}


def verify_examples(batch, pack):
    assert [len(batch[k]) for k in ['items', 'sentences', 'exercises', 'lessons']] == [40, 80, 40, 8]
    examples = {s['id']: s for s in batch['sentences']}
    old = {s['id']: s for s in pack['sentences']}
    bodies = set(map(text, examples.values()))
    assert len(bodies) == 80 and bodies.isdisjoint(map(text, old.values()))
    check_isolation(old, pack['readings'], batch, dict(sentences=[], readings=[]), expected_count=93)
    for item, question in zip(batch['items'], batch['exercises']):
        first, second = item['exampleSentenceIDs']
        assert question['sentenceID'] == second and question['targetID'] == item['id']
        assert question['choices'][question['answerIndex']] == item['meaning']
        for sid in (first, second):
            parts = examples[sid]['segments']
            assert sum(p['itemID'] == item['id'] for p in parts) == 1
            assert all(p['itemID'] for p in parts if p['reading'])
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
    actual = (ROOT / RESOURCE).read_bytes() if resource is None else resource
    assert actual == runtime, 'House chapter or prior course differs from reconstruction'
    for path, data in files.items():
        assert (ROOT / path).read_bytes() == data, ('Historical content changed', path)
    return dict(newRoots=40, contexts=80, lessons=8, previousAssessments=93, runtimeSHA256=digest(runtime))


def check_primary(directory):
    from check_n2_body import primary_entry
    facts = json.loads(FACTS.read_bytes())
    xml = directory / 'JMdict_e-current.gz'
    archive = directory / 'openjlpt.tar.gz'
    assert digest(xml.read_bytes()) == facts['dictionary']['gzipSHA256']
    assert digest(archive.read_bytes()) == facts['referenceArchiveSHA256']
    entries = {str(f['dictionaryEntry']['entryID']): f['dictionaryEntry'] for f in facts['entries']}
    with gzip.open(xml, 'rb') as stream:
        for _, node in ET.iterparse(stream):
            if node.tag != 'entry':
                continue
            seq = node.findtext('ent_seq')
            if seq in entries:
                assert primary_entry(node) == entries.pop(seq)
            node.clear()
    assert not entries
    with tarfile.open(archive) as tar:
        rows = {r['id']: r for r in json.load(tar.extractfile(facts['referenceArchiveMember']))}
    examples = set()
    for fact in facts['entries']:
        ref = fact['reference']
        row = rows[ref['id']]
        assert all(row[k] == v for k, v in ref.items())
        examples.update(e['ja'] for e in row.get('examples', []) if isinstance(e, dict) and 'ja' in e)
    protected = {f for s in examples for f in fragments(s)}
    for sentence in json.loads((ROOT / BATCH).read_bytes())['sentences']:
        assert text(sentence) not in examples and protected.isdisjoint(fragments(text(sentence)))
    return dict(verifiedFamilies=len(facts['entries']), referenceExamples=len(examples))


if __name__ == '__main__':
    print(check_prior_changes())
    if len(sys.argv) == 2:
        print(check_primary(Path(sys.argv[1])))
