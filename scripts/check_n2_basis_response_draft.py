#!/usr/bin/env python3
"""Check the unregistered basis/response draft without awarding course credit.

Checks explicit annotations and original-text isolation; it does not perform
exhaustive tokenization, independent Japanese review or native iOS validation.
"""
import argparse
from collections import Counter
from functools import lru_cache
import gzip
import hashlib
import io
import json
from pathlib import Path
import re
import subprocess
import tarfile
import xml.etree.ElementTree as ET

from build_content import ROOT, COLLECTIONS
from compile_grammar import compile_manuscript as grammar, RUBY
from compile_words import compile_manuscript as words
from compile_readings import compile_manuscript as reading, markup_sentence
from word_links import resolve_word, word_lookup
from check_n2_body import primary_entry

BASELINE = '2a837a821f282a18f81dd53252966a4ba1de08e4'
RESOURCE = 'Sources/LearningCore/Resources/foundation.json'
RESOURCE_SHA256 = '1030be9520e7910fb911a27cd9a014380f65cb4b15120ea1c2ddcdb695c20ef6'
FILES = ['n3-basis-response-prerequisites.tsv', 'n2-basis-response-and-scope.tsv']
REVIEW = 'content/staging/n2-basis-response-review.json'
REFERENCES = 'content/staging/n2-basis-response-references.json'
READINGS = 'n2-basis-response-readings.tsv'
PATTERNS = {
    'ni-motozuite': ['gn2j001'], 'ni-kotaete': ['gn2j002'],
    'o-komete': ['gn2j003'], 'no-moto-de-no-moto-ni': ['gn2j004'],
    'nuki-de-nuki-ni': ['gn2j005'], 'o-hajime': ['gn2j006'],
    'ni-kakawaru': ['gn2j007'], 'ni-tsuki': ['gn2j008', 'gn2j009'],
}
FORMS = [
    'に基づ(?:いて|いた|く)', 'に(?:応え|こたえ)', 'を(?:込め|こめ)',
    'の(?:もと|下)[でに]', '(?:抜|ぬ)き', 'をはじめ',
    'に(?:かかわる|関わる)', 'につき', 'につき',
]
SELECTIONS = [
    ('vn3ac001', 1484660, [1], 'ひなん', []),
    ('vn3ac002', 1193280, [1], 'かし', []),
    ('vn3ac003', 1602120, [2], 'ひび', ['にちにち']),
    ('vn3ac004', 1522970, [1], 'ほんだい', []),
    ('vn3ac005', 1294180, [1], 'さいだい', []),
    ('vn3ac006', 1584180, [1], 'きたがわ', ['ほくそく']),
]
PRACTICE = {f'gn2j{i:03}': f'rn29{min(i, 8):02}' for i in range(1, 10)}
WITNESSES = {
    'gn2j001': ['rn2901sa', 'rn2901se'],
    'gn2j002': ['rn2902sa', 'rn2902sd'],
    'gn2j003': ['rn2903sc'],
    'gn2j004': ['rn2904sa', 'rn2904sb', 'rn2904se'],
    'gn2j005': ['rn2905sa', 'rn2905sc', 'rn2905sd', 'rn2905se'],
    'gn2j006': ['rn2906sa', 'rn2906sc', 'rn2906sd'],
    'gn2j007': ['rn2907sb', 'rn2907sc'],
    'gn2j008': ['rn2908sa', 'rn2908sd'],
    'gn2j009': ['rn2908sb'],
}


def sha(value):
    return hashlib.sha256(value).hexdigest()


@lru_cache(maxsize=None)
def previous(path):
    return subprocess.check_output(['git', 'show', BASELINE + ':' + path], cwd=ROOT)


@lru_cache(maxsize=1)
def old_content():
    data = subprocess.check_output(['git', 'archive', BASELINE, 'content'], cwd=ROOT)
    with tarfile.open(fileobj=io.BytesIO(data)) as archive:
        return {m.name: archive.extractfile(m).read() for m in archive.getmembers() if m.isfile()}


def plain(sentence):
    return ''.join(s['text'] for s in sentence['segments'])


def fragments(text):
    return {text[i:i+20] for i in range(len(text)-19)}


def read_review():
    return json.loads((ROOT / REVIEW).read_text())


def compile_draft():
    pack = json.loads((ROOT / RESOURCE).read_text())
    references = json.loads((ROOT / REFERENCES).read_text())
    pack['references'] += references['references']
    wb = words(ROOT / 'content/staging' / FILES[0], pack)
    for key in COLLECTIONS:
        pack[key] += wb.get(key, [])
    gb, coverage = grammar(ROOT / 'content/staging' / FILES[1], pack)
    return pack, wb, gb, coverage


def compile_reading_draft(pack, gb):
    index = {key: value + gb.get(key, []) if key in COLLECTIONS else value
             for key, value in pack.items()}
    return reading(ROOT / 'content/staging' / READINGS, index)


def inspect_readings(pack, wb, gb, rb, review):
    """Check full texts and semantic answers before manuscript hash approval."""
    assert [r['id'] for r in rb['readings']] == [f'rn29{i:02}' for i in range(1, 11)]
    assert Counter(r['purpose'] for r in rb['readings']) == dict(practice=8, assessment=2)
    assert len(rb['sentences']) == 60
    readings = {r['id']: r for r in rb['readings']}
    sentences = {s['id']: s for s in rb['sentences']}
    items = {i['id']: i for i in pack['items'] + gb['items']}
    assert len(sentences) == len({plain(s) for s in rb['sentences']}) == 60
    bodies = {r['id']: ''.join(plain(sentences[s]) for s in r['sentenceIDs']) for r in rb['readings']}
    assert all(500 <= len(text) <= 650 for text in bodies.values())
    questions = {}
    for r in rb['readings']:
        assert len(r['sentenceIDs']) == 6 and len(r['paragraphs']) == len(r['questions']) == 2
        assert [p['sentenceIDs'] for p in r['paragraphs']] == [r['sentenceIDs'][:3], r['sentenceIDs'][3:]]
        assert r['grammarIDs'] and all(items[gid]['kind'] == 'grammar' for gid in r['grammarIDs'])
        assert r['vocabulary'] == sum((p['vocabulary'] for p in r['paragraphs']), [])
        assert all(w['itemID'] in items and items[w['itemID']]['kind'] == 'word' for w in r['vocabulary']), (
            'Missing reading word target')
        for q in r['questions']:
            questions[q['id']] = q
            assert len(q['choices']) == len(set(q['choices'])) == 3 and all(len(c) <= 42 for c in q['choices'])
            assert q['evidenceSentenceIDs'] and set(q['evidenceSentenceIDs']) <= set(r['sentenceIDs'])
        for p in r['paragraphs']:
            assert p['vocabulary'], ('Empty paragraph vocabulary', r['id'])
    for item, form in zip(gb['items'], FORMS):
        gid = item['id']
        r = readings[PRACTICE[gid]]
        lesson = next(l for l in gb['lessons'] if l['itemIDs'] == [gid])
        assert lesson['readingID'] == r['id'] and r['purpose'] == 'practice' and gid in r['grammarIDs']
        assert all(sid in r['sentenceIDs'] and re.search(form, plain(sentences[sid])) for sid in WITNESSES[gid])
    for fact in review['readingSenseBindings']:
        assert any(s['text'] == fact['text'] and s['itemID'] == fact['itemID']
                   for s in sentences[fact['sentenceID']]['segments']), ('Incorrect reading sense binding', fact)
    for fact in review['readingAnswers']:
        q = questions[fact['questionID']]
        assert q['choices'][q['answerIndex']] == fact['answer'], ('Incorrect reading answer', fact)
        assert q['evidenceSentenceIDs'] == fact['evidenceSentenceIDs'], ('Incorrect answer evidence', fact)
    for fact in review['readingNonlexicalAnnotations']:
        r = readings[fact['sentenceID'].split('s')[0]]
        assert fact['taughtBy'] in r['grammarIDs'], ('Unscaffolded functional annotation', fact)
        assert any(s['text'] == fact['text'] and s['reading'] == fact['reading'] and s['itemID'] is None
                   for s in sentences[fact['sentenceID']]['segments'])
    assert '枯れるのが心配' in plain(sentences['rn2904sd']) and '枯ら' not in plain(sentences['rn2904sd'])
    assert '先生は帰る前に' in plain(sentences['rn2910sd'])
    before = json.loads(previous(RESOURCE))
    old_sentences = {s['id']: s for s in before['sentences']}
    protected = set().union(*(fragments(''.join(plain(old_sentences[s]) for s in r['sentenceIDs']))
                              for r in before['readings'] if r.get('purpose') == 'assessment'))
    assert all(not fragments(t) & protected for t in bodies.values()), 'Old heldout fragment reused in reading'
    training = set().union(*(fragments(plain(s)) for s in before['sentences'] + wb['sentences'] + gb['sentences']))
    for r in before['readings']:
        if r.get('purpose') != 'assessment':
            training |= fragments(''.join(plain(old_sentences[s]) for s in r['sentenceIDs']))
    for r in rb['readings']:
        if r['purpose'] == 'practice':
            training |= fragments(bodies[r['id']])
    assert all(not fragments(bodies[r['id']]) & training for r in rb['readings'] if r['purpose'] == 'assessment'), (
        'New assessment overlaps training')
    lookup = word_lookup(pack['items'])
    occurrences, nonlexical = 0, []
    for line in (ROOT / 'content/staging' / READINGS).read_text().splitlines():
        row = line.split('\t')
        if row[0] != 'S':
            continue
        segments, words_in_sentence = markup_sentence(row[4], lookup)
        assert all(w['itemID'] is not None for w in words_in_sentence), ('Untaught reading word', row[1:3])
        occurrences += len(words_in_sentence)
        assert segments == sentences[row[1] + 's' + row[2]]['segments'], 'Reading annotation differs from source'
        for text, ruby, lemma in RUBY.findall(row[4]):
            if lemma == '-':
                nonlexical.append(dict(sentenceID=row[1] + 's' + row[2], text=text, reading=ruby))
    assert nonlexical == [{k: fact[k] for k in ['sentenceID', 'text', 'reading']}
                         for fact in review['readingNonlexicalAnnotations']]
    assert occurrences == review['readingLexicalOccurrences'] == 1384
    return dict(readings=10, practice=8, assessments=2, blocks=60, questions=len(questions),
                annotatedLexicalOccurrences=occurrences, nonlexicalAnnotations=len(nonlexical),
                characters={rid: len(body) for rid, body in bodies.items()},
                oldHeldoutLeaks=0, newAssessmentTrainingLeaks=0)


def inspect_batches(pack, wb, gb, review):
    """Check semantic invariants on compiled candidates, independently of hashes."""
    before = json.loads(previous(RESOURCE))
    assert [i['id'] for i in wb['items']] == [f'vn3ac{i:03}' for i in range(1, 7)]
    assert [i['id'] for i in gb['items']] == [f'gn2j{i:03}' for i in range(1, 10)]
    assert len(wb['sentences']) == 12 and len(wb['exercises']) == 6 and len(wb['lessons']) == 2
    assert len(gb['sentences']) == len(gb['exercises']) == 54 and len(gb['lessons']) == 9
    assert not wb.get('readings') and not gb.get('readings')
    for key in COLLECTIONS:
        combined = wb.get(key, []) + gb.get(key, [])
        assert not {x['id'] for x in combined} & {x['id'] for x in before[key]}, ('Reused production ID', key)
    sentences = {s['id']: s for s in wb['sentences'] + gb['sentences']}
    items = {i['id']: i for i in pack['items'] + gb['items']}
    assert len({plain(s) for s in sentences.values()}) == 66
    for item, form in zip(gb['items'], FORMS):
        examples = [sentences[sid] for sid in item['exampleSentenceIDs']]
        assert len(examples) == 6 and all(re.search(form, plain(s)) for s in examples)
        assert item['prerequisiteIDs'] and all(key in items for key in item['prerequisiteIDs'])
        assert all(items[key]['level'] != 'N2' for key in item['prerequisiteIDs'] if items[key]['kind'] == 'word')
        assert item['id'] not in item['prerequisiteIDs']
    protected = set()
    old_sentences = {s['id']: s for s in before['sentences']}
    heldout = [r for r in before['readings'] if r.get('purpose') == 'assessment']
    assert len(heldout) == review['oldHeldoutReadingsProtected'] == 87
    for reading in heldout:
        protected |= fragments(''.join(plain(old_sentences[sid]) for sid in reading['sentenceIDs']))
    assert all(not fragments(plain(s)) & protected for s in sentences.values()), 'Heldout fragment reused'
    for fact in review['criticalSenseBindings']:
        assert any(s['text'] == fact['text'] and s['itemID'] == fact['itemID']
                   for s in sentences[fact['sentenceID']]['segments']), ('Incorrect sense binding', fact)
    questions = {q['id']: q for q in gb['exercises']}
    for fact in review['criticalAnswers']:
        q = questions[fact['exerciseID']]
        assert q['choices'][q['answerIndex']] == fact['answer'], ('Incorrect semantic answer', fact)
    for q in wb['exercises'] + gb['exercises']:
        assert len(q['choices']) == len(set(q['choices'])) == 3
        assert all(len(choice) <= 42 for choice in q['choices']), q['id']
    for sid in ['sgn2j002a', 'sgn2j002c', 'sgn2j002d', 'sgn2j002e', 'sgn2j002f']:
        for span in sentences[sid]['segments']:
            if span['text'] == '応':
                assert span['itemID'] is None, 'Expectation response cannot borrow answer-word mastery'
    for sid, text in [('sgn2j004b', '下'), ('sgn2j007b', '関')]:
        spans = [s for s in sentences[sid]['segments'] if s['text'] == text]
        if text == '下':
            assert [(s['reading'], s['itemID']) for s in spans] == [('もと', None), ('した', 'v0055')]
        else:
            assert len(spans) == 1 and spans[0]['itemID'] is None
    return sentences


def check_selected_dictionary(review, wb, before):
    selected = review['selectedDictionaryEntries']
    assert len(selected) == 6 and len({s['entryID'] for s in selected}) == 6
    for selected, item, expected in zip(selected, wb['items'], SELECTIONS):
        fact = selected['dictionaryEntry']
        assert (selected['itemID'], selected['entryID'], selected['selectedSenses'],
                item['reading'], item.get('acceptedReadings', [])) == expected, 'Selected dictionary sense or reading changed'
        assert selected['itemID'] == item['id'] and selected['entryID'] == fact['entryID'] == item['jmdictEntryID']
        assert item['level'] == 'N3' and not item.get('lexemeID')
        assert item['text'] in {s['text'] for s in fact['spellings']}
        desired = {item['reading']} | set(item.get('acceptedReadings', []))
        readings = {r['reading']: r for r in fact['readings']}
        assert desired <= readings.keys()
        for reading in desired:
            source = readings[reading]
            assert not source['information']
            assert not source['restrictions'] or item['text'] in source['restrictions']
        senses = [s for s in fact['senses'] if s['ordinal'] in selected['selectedSenses']]
        assert len(senses) == len(selected['selectedSenses']) == 1
        for sense in senses:
            assert not sense['misc'] and not sense['dialect']
            assert not sense['spellings'] or item['text'] in sense['spellings']
            assert not sense['readings'] or desired <= set(sense['readings'])
        forms = {s['text'] for s in fact['spellings']} | set(readings)
        for old in before['items']:
            if old['kind'] != 'word':
                continue
            assert old.get('jmdictEntryID') != fact['entryID'], ('Duplicate dictionary root', item['id'], old['id'])
            assert old['text'] not in forms, ('Reuse an existing word or sense owner', item['id'], old['id'])
    extra = {e['dictionaryEntry']['entryID']: e for e in review['deferredDictionaryEntries']}
    assert set(extra) == {1600290, 2715440}
    assert {s['text'] for s in extra[1600290]['dictionaryEntry']['spellings']} == {'伸ばす', '延ばす'}
    assert next(i for i in before['items'] if i['id'] == 'vn4436')['meaning'] == '伸出；伸长（本单元义项）'
    assert next(i for i in wb['items'] if i['id'] == 'vn3ac002')['reading'] == 'かし'
    return 6


def check_primary(path):
    review = read_review()
    assert sha(Path(path).read_bytes()) == review['dictionary']['gzipSHA256']
    wanted = {x['entryID']: x['dictionaryEntry'] for x in review['selectedDictionaryEntries']}
    wanted.update({x['dictionaryEntry']['entryID']: x['dictionaryEntry'] for x in review['deferredDictionaryEntries']})
    found = {}
    for _, entry in ET.iterparse(gzip.open(path, 'rb'), events=['end']):
        if entry.tag != 'entry':
            continue
        identity = int(entry.findtext('ent_seq'))
        if identity in wanted:
            found[identity] = primary_entry(entry)
        entry.clear()
    assert found == wanted, 'Pinned raw dictionary entries differ from the reviewed facts'
    return dict(selectedEntries=6, deferredEntries=2, rawEntriesChecked=len(found), rootCredit=0)


def check_draft():
    review = read_review()
    assert (review['baselineCommit'], review['baselineResourceSHA256']) == (BASELINE, RESOURCE_SHA256)
    assert sha(previous(RESOURCE)) == RESOURCE_SHA256 == sha((ROOT / RESOURCE).read_bytes())
    assert (review['registered'], review['referencePatternCredit'], review['grammarFunctionCredit'],
            review['newN2WordRootCredit'], review['independentLanguageReviews'], review['nativeIOSCompiled']) == (
                False, 0, 0, 0, 0, False)
    assert (review['fragmentCharacters'], review['acrossBlockBoundaries']) == (20, True)
    for name, content in old_content().items():
        assert (ROOT / name).read_bytes() == content, ('Production source changed during draft', name)
    assert len(old_content()) == review['oldContentFilesPreserved'] == 413
    for name in ['.github/workflows/build.yml', 'Version.xcconfig']:
        assert (ROOT / name).read_bytes() == previous(name), ('Draft changed release configuration', name)
    assert review['manuscriptsSHA256'] == {name: sha((ROOT / 'content/staging' / name).read_bytes()) for name in FILES + [READINGS]}
    assert review['referencesSHA256'] == sha((ROOT / REFERENCES).read_bytes())
    references = json.loads((ROOT / REFERENCES).read_text())
    assert (references['copiedSourceExamples'], references['bundledFullTexts'], references['independentLanguageReviews']) == (
        False, False, 0)
    assert len(references['references']) == len({r['id'] for r in references['references']}) == 9
    before = json.loads(previous(RESOURCE))
    assert not {r['id'] for r in references['references']} & {r['id'] for r in before['references']}
    assert all(r['checkedScope'] == r['attribution'] and r['url'].startswith('https://') for r in references['references'])
    pack, wb, gb, coverage = compile_draft()
    assert coverage == PATTERNS
    sentences = inspect_batches(pack, wb, gb, review)
    checked = check_selected_dictionary(review, wb, before)
    lookup = word_lookup(pack['items'])
    occurrences, nonlexical = 0, []
    teachers = {i['id'] for i in pack['items'] + gb['items']}
    for name in FILES:
        for line in (ROOT / 'content/staging' / name).read_text().splitlines():
            row = line.split('\t')
            if row[0] not in ['E', 'C']:
                continue
            for match in RUBY.finditer(row[3]):
                text, reading, lemma = match.groups()
                word = resolve_word(lookup, text, reading, lemma)
                if word:
                    occurrences += 1
                else:
                    assert lemma == '-', ('Untaught annotated word', name, row[1:3], text)
                    nonlexical.append(dict(sentenceID='s' + row[1] + row[2], text=text, reading=reading))
    approved = review['nonlexicalAnnotations']
    assert nonlexical == [{k: fact[k] for k in ['sentenceID', 'text', 'reading']} for fact in approved]
    assert all(fact['taughtBy'] in teachers and fact['reason'] for fact in approved)
    assert occurrences == review['annotatedLexicalOccurrences'] == 474
    assert review['unknownAnnotatedOccurrences'] == 0
    assert not any(i['text'].startswith(('として：', 'を通じて・を通して：')) for i in gb['items'])
    reading_proof = inspect_readings(pack, wb, gb, compile_reading_draft(pack, gb), review)
    return dict(status='Draft only; no production or reference credit', registered=False, grammarDraftFunctions=9,
                grammarContexts=54, prerequisiteRoots=6, prerequisiteContexts=12, prerequisiteMeaningQuestions=6,
                candidatePatterns=len(coverage), referencePatternCredit=0, grammarFunctionCredit=0, newN2WordRootCredit=0,
                annotatedLexicalOccurrences=occurrences, nonlexicalAnnotations=len(nonlexical), unknownAnnotatedOccurrences=0,
                oldHeldoutReadingsProtected=87, oldHeldoutLeaks=0, oldContentFilesPreserved=413,
                checkedSelectedDictionaryEntries=checked, independentLanguageReviews=0, nativeIOSCompiled=False,
                readingDraft=reading_proof, pending=['registration and runtime gates', 'native integration and independent language review'])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--jmdict', type=Path)
    args = parser.parse_args()
    result = check_draft()
    if args.jmdict:
        result['primary'] = check_primary(args.jmdict)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
