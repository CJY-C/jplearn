"""Source, vocabulary and example checks shared across vocabulary chapters."""
import gzip
import hashlib
import json
import tarfile
import xml.etree.ElementTree as ET

from reading_isolation import text, fragments
from word_links import kana


def encoded(value):
    return (json.dumps(value, ensure_ascii=False, indent=2) + '\n').encode()


def digest(data):
    return hashlib.sha256(data).hexdigest()


def verify_words(items, facts, old, *, prefix, count, allowed_misc):
    for word, fact in zip(items, facts):
        ref = fact['reference']
        assert word['level'] == ref['level'] == 'N2'
        assert ref['jmdict_id'] == word['jmdictEntryID']
        assert word['text'] == ref['word']
        assert word['reading'] == kana(ref['reading']) and word['romaji'] == ref['romaji']
    verify_dictionary(items, facts, old, prefix=prefix, count=count, allowed_misc=allowed_misc)


def verify_dictionary(items, facts, old, *, prefix, count, allowed_misc):
    assert len(items) == len(facts) == count
    seen = {i.get('jmdictEntryID') for i in old}
    forms = {i['text'] for i in old if i['kind'] == 'word'}
    for i, (word, fact) in enumerate(zip(items, facts), 1):
        entry = fact['dictionaryEntry']
        assert word['id'] == fact['id'] == f'{prefix}{i:03}'
        assert word['jmdictEntryID'] == entry['entryID']
        assert not word.get('lexemeID') and entry['entryID'] not in seen
        seen.add(entry['entryID'])
        spellings = {s['text'] for s in entry['spellings'] if not s['information']}
        written = spellings | {r['reading'] for r in entry['readings']}
        assert word['text'] in written
        assert written.isdisjoint(forms)
        forms.update(written)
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
                assert not sense['dialect'] and set(sense['misc']) <= allowed_misc


def verify_examples(batch, pack, *, count, lesson_count, suffixes=None):
    assert [len(batch[k]) for k in ['items', 'sentences', 'exercises', 'lessons']] == [count, 2 * count, count, lesson_count]
    examples = {s['id']: s for s in batch['sentences']}
    old = {s['id']: s for s in pack['sentences']}
    bodies = set(map(text, examples.values()))
    assert len(bodies) == count * 2 and bodies.isdisjoint(map(text, old.values()))
    unlinked = []
    for item, question in zip(batch['items'], batch['exercises']):
        first, second = item['exampleSentenceIDs']
        assert question['sentenceID'] == second and question['targetID'] == item['id']
        assert question['choices'][question['answerIndex']] == item['meaning']
        for sid in (first, second):
            parts = examples[sid]['segments']
            assert sum(p['itemID'] == item['id'] for p in parts) == 1
            unlinked.extend((sid, p['text'], p['reading']) for p in parts if p['reading'] and not p['itemID'])
    assert unlinked == (suffixes or []), ('Unexpected unlinked annotations', unlinked)


def check_primary(directory, facts_path, batches):
    facts = json.loads(facts_path.read_bytes())
    verify_primary_dictionary(directory, facts)
    archive = directory / 'openjlpt.tar.gz'
    assert digest(archive.read_bytes()) == facts['referenceArchiveSHA256']
    with tarfile.open(archive) as tar:
        rows = {r['id']: r for r in json.load(tar.extractfile(facts['referenceArchiveMember']))}
    examples = set()
    for fact in facts['entries']:
        ref = fact['reference']
        row = rows[ref['id']]
        assert all(row[k] == v for k, v in ref.items())
        examples.update(e['ja'] for e in row.get('examples', []) if isinstance(e, dict) and 'ja' in e)
    protected = {f for s in examples for f in fragments(s)}
    for batch in batches:
        for sentence in batch['sentences']:
            assert text(sentence) not in examples and protected.isdisjoint(fragments(text(sentence))), sentence['id']
    return dict(verifiedFamilies=len(facts['entries']), referenceExamples=len(examples))


def verify_primary_dictionary(directory, facts):
    from check_n2_body import primary_entry
    xml = directory / 'JMdict_e-current.gz'
    assert digest(xml.read_bytes()) == facts['dictionary']['gzipSHA256']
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
