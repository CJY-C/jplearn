#!/usr/bin/env python3
"""Verify original continuation/intent teaching and preserve the earlier course.

Explicit lexical annotations and heldout isolation are checked, not exhaustive
segmentation, independent Japanese review or learner mastery.
"""
from collections import Counter
import copy
from functools import lru_cache
import hashlib
import io
import json
import re
import subprocess
from release_runtime import course_source
import tarfile

from build_content import ROOT, COLLECTIONS, validate
from compile_grammar import compile_manuscript as grammar
from compile_readings import compile_manuscript as reading, markup_sentence
from word_links import word_lookup

BASELINE = 'a6c9329a06fb6a98fe735e83f34273e765422784'
BASELINE_SHA256 = '1dec96a0c4cc95c1225a36a8b94ac30dceea560bbece406aa1f8bc74ba82c30b'
RESOURCE = 'Sources/LearningCore/Resources/foundation.json'
FILES = ['n2-continuation-and-intent.tsv', 'n2-continuation-readings.tsv']
ENTRIES = [dict(kind=k, source=n, batch=f'{132+i:03}-'+n.removesuffix('.tsv')+'.json')
           for i,(k,n) in enumerate(zip(['grammar','reading'], FILES))]
REVIEW = 'content/staging/n2-continuation-review.json'
REFERENCES = 'content/staging/n2-continuation-references.json'
LEDGER = 'content/source-checks/n2-continuation-chapter.json'
LEGACY = 'content/staging/n2-context-and-mediation-review.json'
GRAMMAR_IDS = [f'gn2i{i:03}' for i in range(1,8)]
READING_IDS = [f'rn28{i:02}' for i in range(1,9)]
PATTERNS = {
    'ppanashi': ('っぱなし', ['rn2801sa','rn2801sb'], '持续动作与结果状态合并教学，由动词与上下文判断，不逐个组合建词根。'),
    'nuku': ('抜[いくき]', ['rn2802sb','rn2803sa','rn2803sb'], '完遂和心理／认识的极深程度分别练习；不能由深度推出已脱困或无所不知。'),
    'mono-ka': ('も(?:の|ん)(?:です)?か', ['rn2804sa','rn2804sc'], '判断反问所否定的命题和人物意志；含对否定命题的反驳。'),
    'kurai-nara-gurai-nara': ('[くぐ]らいなら', ['rn2805sc','rn2805se'], 'くらい／ぐらい共享不愿方案取舍功能，另辨数量程度条件，不重复记忆为两项。'),
    'you-de-wa': ('よう(?:では|じゃ)', ['rn2806sb'], '基于所说的情况作不利评价，保留假设性和说话人立场。'),
    'you-de-wa-nai-ka': ('う(?:ではない|じゃない|ではありません)か', ['rn2806sc','rn2806sd','rn2806sf'], '通过意向形识别正式呼吁或挑战，与普通形加ようでは分开。'),
}


def sha(data):
    return hashlib.sha256(data).hexdigest()


@lru_cache(maxsize=None)
def previous(path):
    return subprocess.check_output(['git','show',BASELINE+':'+path],cwd=ROOT)


@lru_cache(maxsize=1)
def archived_content():
    with tarfile.open(fileobj=io.BytesIO(subprocess.check_output(['git','archive',BASELINE,'content'],cwd=ROOT))) as archive:
        return {m.name:archive.extractfile(m).read() for m in archive.getmembers() if m.isfile()}


def source_path(name):
    paths=[ROOT/'content'/folder/name for folder in ['staging','authoring']]
    assert sum(p.exists() for p in paths)==1, ('Keep exactly one manuscript',name)
    return next(p for p in paths if p.exists())


def food_checkpoint(resource=None,workflow=None):
    if not (ROOT/'content/source-checks/n2-food-vocabulary.json').exists():return None
    from check_n2_food import BASELINE as checkpoint, check_prior_changes as check_food
    assert checkpoint=='490fdbaba1b622030e486c60b9a46e2a3ccece46'
    check_food(resource=resource,workflow=workflow)
    return checkpoint


@lru_cache(maxsize=None)
def checkpoint_bytes(checkpoint,path):
    return subprocess.check_output(['git','show',checkpoint+':'+path],cwd=ROOT)


def continuation_metadata(path):
    if (ROOT/'content/source-checks/n2-food-vocabulary.json').exists():
        return checkpoint_bytes('490fdbaba1b622030e486c60b9a46e2a3ccece46',path)
    return (ROOT/path).read_bytes()


def plain(sentence):
    return ''.join(s['text'] for s in sentence['segments'])


def fragments(text):
    return {text[i:i+20] for i in range(len(text)-19)}


def expected_workflow():
    before=previous('.github/workflows/build.yml')
    marker=b'          python3 scripts/check_n2_body.py\n'
    assert before.count(marker)==1
    return before.replace(marker,b'          python3 scripts/check_n2_continuation.py\n'+marker)


def expected_metadata(refs,coverage):
    catalog=json.loads(previous('content/catalog.json'));catalog['references']+=refs['references']
    manifest=json.loads(previous('content/manuscripts.json'));manifest['entries']+=ENTRIES
    syllabus=json.loads(previous('content/syllabus.json'))
    additions={'N2:'+key:dict(itemIDs=coverage[key],note=PATTERNS[key][2]) for key in PATTERNS}
    assert not additions.keys() & syllabus['grammarCoverage'].keys()
    syllabus['grammarCoverage'].update(additions)
    return {'content/catalog.json':catalog,'content/manuscripts.json':manifest,'content/syllabus.json':syllabus}


@lru_cache(maxsize=1)
def source_review():
    review=json.loads((ROOT/REVIEW).read_text());refs=json.loads((ROOT/REFERENCES).read_text())
    assert (review['baselineCommit'],review['baselineResourceSHA256'])==(BASELINE,BASELINE_SHA256)
    assert sha(previous(RESOURCE))==BASELINE_SHA256
    assert (review['independentLanguageReviews'],review['nativeIOSCompiled'],review['newWordRootCredit'])==(0,False,0)
    assert (refs['copiedSourceExamples'],refs['bundledFullTexts'],refs['independentLanguageReviews'])==(False,False,0)
    assert len(refs['references'])==len({r['id'] for r in refs['references']})==7
    before=json.loads(previous(RESOURCE));index=copy.deepcopy(before)
    assert not {r['id'] for r in refs['references']} & {r['id'] for r in before['references']}
    assert all(r['url'].startswith('https://') and r['checkedScope']==r['attribution'] for r in refs['references'])
    assert review['referencesSHA256']==sha((ROOT/REFERENCES).read_bytes())
    assert review['manuscriptsSHA256']=={n:sha(source_path(n).read_bytes()) for n in FILES}
    assert all(source_path(n).parent==ROOT/'content'/('authoring' if review['registered'] else 'staging') for n in FILES)
    index['references']+=refs['references']
    gb,coverage=grammar(source_path(FILES[0]),index)
    for key in COLLECTIONS:index[key]+=gb.get(key,[])
    rb=reading(source_path(FILES[1]),index)
    for key in COLLECTIONS:index[key]+=rb.get(key,[])
    combined={key:gb.get(key,[])+rb.get(key,[]) for key in COLLECTIONS}
    assert [i['id'] for i in gb['items']]==GRAMMAR_IDS
    assert len(gb['sentences'])==len(gb['exercises'])==42 and len(gb['lessons'])==7
    assert set(coverage)==set(PATTERNS)
    assert [r['id'] for r in rb['readings']]==READING_IDS and len(rb['sentences'])==48
    assert Counter(r['purpose'] for r in rb['readings'])==dict(practice=6,assessment=2)
    assert all(len(r['sentenceIDs'])==6 and len(r['paragraphs'])==2 and len(r['questions'])==2 for r in rb['readings'])
    assert all(len(c)<=42 for r in rb['readings'] for q in r['questions'] for c in q['choices'])
    order={s['id'].upper():i for i,s in enumerate(index['stages'])}
    index['lessons'].sort(key=lambda l:order[l['level']]);validate(index)
    for key in COLLECTIONS:
        ids={r['id'] for r in combined[key]}
        assert not ids & {r['id'] for r in before[key]}
        assert [r for r in index[key] if r['id'] not in ids]==before[key], ('Old collection changed',key)
    sentences={s['id']:s for s in index['sentences']};lookup=word_lookup(index['items']);occurrences=0
    for name,kind,column in [(FILES[0],'C',3),(FILES[1],'S',4)]:
        for line in source_path(name).read_text().splitlines():
            row=line.split('\t')
            if row[0]!=kind:continue
            segments,words=markup_sentence(row[column],lookup)
            assert all(w['itemID'] is not None for w in words), ('Untaught occurrence',row[1:3],words)
            sid='s'+row[1]+row[2] if kind=='C' else row[1]+'s'+row[2]
            assert sentences[sid]['segments']==segments
            occurrences+=len(words)
    assert occurrences==review['annotatedOccurrences'] and review['unknownOccurrences']==0
    assert len(review['criticalSenseBindings'])>=12
    for fact in review['criticalSenseBindings']:
        assert any(s['text']==fact['surface'] and s['itemID']==fact['itemID'] for s in sentences[fact['sentenceID']]['segments']),fact
    for fact in review['forbiddenSenseBindings']:
        assert not any(s['itemID']==fact['itemID'] for s in sentences[fact['sentenceID']]['segments']),fact
    new_readings={r['id']:r for r in rb['readings']}
    for pattern,(form,witnesses,_) in PATTERNS.items():
        for sid in witnesses:
            matches=[r for r in rb['readings'] if sid in r['sentenceIDs']]
            assert len(matches)==1 and matches[0]['purpose']=='practice'
            assert set(coverage[pattern]) & set(matches[0]['grammarIDs'])
            assert re.search(form,plain(sentences[sid])),(pattern,sid)
    for item in gb['items']:
        examples=[sentences[s] for s in item['exampleSentenceIDs']]
        assert len(examples)==len({plain(s) for s in examples})==6
        forms=[PATTERNS[p][0] for p,ids in coverage.items() if item['id'] in ids]
        assert all(any(re.search(f,plain(s)) for f in forms) for s in examples),item['id']
        lesson=next(l for l in gb['lessons'] if l['itemIDs']==[item['id']])
        assert item['id'] in new_readings[lesson['readingID']]['grammarIDs']
    heldout=[r for r in before['readings'] if r.get('purpose')=='assessment']
    assert len(heldout)==review['oldHeldoutReadingsProtected']==85
    protected=set().union(*(fragments(''.join(plain(sentences[s]) for s in r['sentenceIDs'])) for r in heldout))
    bodies={r['id']:''.join(plain(sentences[s]) for s in r['sentenceIDs']) for r in rb['readings']}
    assert all(500<=len(t)<=650 for t in bodies.values()),{k:len(v) for k,v in bodies.items()}
    assert all(not fragments(t)&protected for t in [plain(s) for s in combined['sentences']]+list(bodies.values()))
    training=set().union(*(fragments(plain(s)) for s in before['sentences']+gb['sentences']))
    for r in before['readings']:
        if r.get('purpose')!='assessment':training|=fragments(''.join(plain(sentences[s]) for s in r['sentenceIDs']))
    for r in rb['readings']:
        if r['purpose']=='practice':training|=fragments(bodies[r['id']])
    assert all(not fragments(bodies[r['id']])&training for r in rb['readings'] if r['purpose']=='assessment')
    assert (review['fragmentCharacters'],review['acrossBlockBoundaries'])==(20,True)
    old_sources={n:sha(b) for n,b in archived_content().items() if n.startswith('content/authoring/') and n.endswith('.tsv')}
    assert len(old_sources)==review['previousAuthoringFilesChecked']==130
    assert sha(json.dumps(old_sources,sort_keys=True).encode())==review['previousAuthoringIndexSHA256']
    summary=dict(registered=review['registered'],newGrammar=7,newPatterns=6,grammarContexts=42,newReadings=8,
        practiceReadings=6,newAssessments=2,readingBlocks=48,readingQuestions=16,newWordRoots=0,
        annotatedOccurrences=occurrences,unknownOccurrences=0,oldSourcesChecked=130,
        oldHeldoutReadingsProtected=85,oldHeldoutLeaks=0,fragmentCharacters=20,acrossBlockBoundaries=True,
        independentLanguageReviews=0,nativeIOSCompiled=False,readingCharacters={k:len(v) for k,v in bodies.items()})
    return index,[gb,rb],coverage,combined,summary


def expected_ledger():
    index,batches,coverage,combined,summary=source_review()
    return dict(status='Registered original continuation/intent teaching; independent language review0',
        baselineCommit=BASELINE,baselineRuntimeSHA256=BASELINE_SHA256,
        runtimeSHA256=sha((json.dumps(index,ensure_ascii=False,indent=2)+'\n').encode()),
        manuscripts=FILES,manifestAdditions=ENTRIES,newSourceSHA256={n:sha(source_path(n).read_bytes()) for n in FILES},
        reviewSHA256={p:sha((ROOT/p).read_bytes()) for p in [REVIEW,REFERENCES]},
        newIDs={k:[v['id'] for v in combined[k]] for k in COLLECTIONS},workflowSHA256=sha(expected_workflow()),summary=summary)


def check_sources():
    food_checkpoint()
    return source_review()[-1]


def check_prior_changes(resource=None,workflow=None):
    checkpoint=food_checkpoint(resource=resource,workflow=workflow)
    index,batches,coverage,combined,summary=source_review()
    assert summary['registered'] is True
    actual=continuation_metadata(RESOURCE) if checkpoint is not None or resource is None else resource
    assert json.loads(actual)==index,'Current continuation chapter or earlier course differs from reconstruction'
    expected=expected_metadata(json.loads((ROOT/REFERENCES).read_text()),coverage)
    report=json.loads(previous(LEGACY));report['runtimeResourceSHA256']=expected_ledger()['runtimeSHA256'];expected[LEGACY]=report
    for name,prior in archived_content().items():
        data=continuation_metadata(name)
        assert (json.loads(data)==expected[name] if name in expected else data==prior),('Old source changed',name)
    assert course_source('Version.xcconfig') == previous('Version.xcconfig')
    assert (ROOT/'content/manifest.json').read_bytes()==previous('content/manifest.json')
    actual_workflow=continuation_metadata('.github/workflows/build.yml') if checkpoint is not None or workflow is None else workflow
    assert actual_workflow==expected_workflow(),'Keep manual workflow and all earlier content/native checks'
    assert json.loads((ROOT/LEDGER).read_text())==expected_ledger()
    for entry,batch in zip(ENTRIES,batches):
        assert json.loads((ROOT/'content/batches'/entry['batch']).read_text())==batch
    return dict(baselineCommit=BASELINE,allOldCollectionsPreserved=True,oldContentFilesPreserved=len(archived_content()),
                versionUnchanged=True,**{k:v for k,v in summary.items() if k!='registered'})


if __name__=='__main__':
    print(json.dumps(dict(source=check_sources(),compatibility=check_prior_changes()),ensure_ascii=False))
