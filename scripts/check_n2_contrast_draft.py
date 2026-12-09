#!/usr/bin/env python3
"""Validate the unregistered contrast manuscript without changing course credit."""
import hashlib
import json
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from compile_grammar import RUBY, compile_manuscript as grammar
from compile_readings import compile_manuscript as readings

BASE = 'a80d0168b0a1bbd8ce08afce3dafd67e00915954'
RESOURCE = 'Sources/LearningCore/Resources/foundation.json'
STAGE = ROOT / 'content/staging'
OUT = ROOT / 'build/drafts/contrast-reading'


def sha(data):
    return hashlib.sha256(data).hexdigest()


def dump(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n')


def text(sentence):
    return ''.join(s['text'] for s in sentence['segments'])


def check():
    OUT.mkdir(parents=True, exist_ok=True)
    # Drafts do not modify the registered course or its declared inputs.
    frozen = [RESOURCE, 'content/catalog.json', 'content/manuscripts.json',
              '.github/workflows/build.yml']
    for relative in frozen:
        old = subprocess.check_output(['git', 'show', BASE + ':' + relative], cwd=ROOT)
        assert old == (ROOT / relative).read_bytes(), relative
    resource = (ROOT / RESOURCE).read_bytes()
    assert sha(resource) == '1ad72adfe816450f1f5060183af43f8378e66d63fb4f55725204115879b23c94'
    pack = json.loads(resource)
    original_ids = {item['id'] for item in pack['items']}
    original_sentences = {s['id']: s for s in pack['sentences']}
    previous_texts = {text(s) for s in pack['sentences']}
    extra = json.loads((STAGE / 'n2-contrast-references.json').read_text())['references']
    known_sources = {r['id'] for r in pack['references']}
    assert len(extra) == len({r['id'] for r in extra}) == 11
    assert not known_sources & {r['id'] for r in extra}
    pack['references'] += extra
    grammar_path = STAGE / 'n2-contrast-and-negative-expectation.tsv'
    reading_path = STAGE / 'n2-contrast-readings.tsv'
    g, coverage = grammar(grammar_path, pack)
    assert len(g['items']) == len(g['lessons']) == 8
    assert len(g['sentences']) == len(g['exercises']) == 48
    assert len(coverage) == 8
    assert Counter(e['targetID'] for e in g['exercises']) == {
        'gn2k%03d' % i: 6 for i in range(1, 9)}
    known = set(original_ids)
    for item in g['items']:
        assert item['id'] not in known
        assert set(item['prerequisiteIDs']) <= known, item['id']
        assert len(item['prerequisiteIDs']) == len(set(item['prerequisiteIDs']))
        known.add(item['id'])
    pack['items'] += g['items']
    r = readings(reading_path, pack)
    assert len(r['readings']) == 4 and len(r['sentences']) == 24
    assert not {'rn2k%03d' % i for i in range(1, 11)} & {a['id'] for a in pack['readings']}
    assert all(a['purpose'] == 'practice' for a in r['readings'])
    source_sentences = {s['id']: s for s in g['sentences'] + r['sentences']}
    assert len(source_sentences) == 72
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
    protected = [a for a in pack['readings'] if a.get('purpose') == 'assessment']
    assert len(protected) == 89
    heldout_fragments = set()
    for a in protected:
        passage = re.sub(r'\s+', '', ''.join(text(original_sentences[sid]) for sid in a['sentenceIDs']))
        heldout_fragments.update(passage[i:i+20] for i in range(len(passage)-19))
    candidates = [text(s) for s in g['sentences']]
    candidates += [''.join(text(source_sentences[sid]) for sid in a['sentenceIDs']) for a in r['readings']]
    for candidate in candidates:
        candidate = re.sub(r'\s+', '', candidate)
        assert not any(candidate[i:i+20] in heldout_fragments for i in range(len(candidate)-19))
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
    for name, batch in [('grammar-preview.json', g), ('readings-preview.json', r)]:
        dump(OUT / name, batch)
    report = dict(
        status='Draft compilation and scope checks passed; unregistered',
        baselineCommit=BASE, baselineResourceSHA256=sha(resource),
        registered=False, grammarFunctionCredit=0, referencePatternCredit=0,
        newWordRootCredit=0, readingCredit=0,
        draftGrammarFunctions=len(g['items']), draftGrammarQuestions=len(g['exercises']),
        draftOrdinaryReadings=len(r['readings']), draftReadingQuestions=sum(len(a['questions']) for a in r['readings']),
        ordinaryReadingGoal=8, assessmentReadingGoal=2, draftAssessmentReadings=0,
        resolvedGrammarWordOccurrences=sum(bool(s['itemID']) for a in g['sentences'] for s in a['segments']),
        resolvedReadingWordOccurrences=sum(len(a['vocabulary']) for a in r['readings']),
        unresolvedAnnotatedLexicalOccurrences=0,
        readingLengths={a['id']:sum(len(text(source_sentences[sid])) for sid in a['sentenceIDs']) for a in r['readings']},
        criticalSenseBindings=[dict(sentenceID=sid, text=surface, itemID=wid) for sid,surface,wid in critical],
        nonlexicalAnnotations=[dict(targetID=target,key=key,text=surface,reading=ruby) for target,key,surface,ruby in nonlexical],
        protectedEarlierAssessments=len(protected), heldoutFragmentLength=20,
        protectedAcrossBlockBoundaries=True,
        sourceSHA256={path.name:sha(path.read_bytes()) for path in [grammar_path, reading_path, STAGE/'n2-contrast-references.json']},
        independentLanguageReviews=0, nativeIOSExecuted=False,
        actionsDispatched=False, ipaBuilt=False,
        remaining=['four ordinary readings', 'two unexposed assessments',
                   'complete registration and history guard', 'native course integration', 'independent language review'])
    dump(OUT / 'preview-check.json', report)
    print(json.dumps({k:v for k,v in report.items() if k not in ['criticalSenseBindings','nonlexicalAnnotations']}, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    check()
