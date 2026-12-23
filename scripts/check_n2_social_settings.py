#!/usr/bin/env python3
"""Reconstruct people and social-setting targets without rewriting the verified course.

Counts cover authored occurrences, not exhaustive segmentation or learner
mastery. Dictionary facts are rechecked against the pinned source with --jmdict.
"""
import argparse
from collections import Counter
import copy
from functools import lru_cache
import gzip
import hashlib
import io
import json
import subprocess
from release_runtime import course_source
import tarfile
import xml.etree.ElementTree as ET

from build_content import ROOT, COLLECTIONS, validate
from compile_words import compile_manuscript
from compile_readings import markup_sentence
from compile_grammar import RUBY
from word_links import kana, validate_lexemes, word_lookup
from check_n2_body import primary_entry

BASELINE = 'b69ae64d1c2a5ac29c9bfbe97289e498478a6bc8'
BASELINE_SHA256 = 'dcaa13f53999a1a3033c4244024c53e5c15208d134bbca1df698c0f082abf26d'
RESOURCE = 'Sources/LearningCore/Resources/foundation.json'
FILES = ['n3-social-settings-prerequisites.tsv', 'n2-people-and-social-settings.tsv']
ENTRIES = [dict(kind='word', source=n, batch=f'{136+i:03}-'+n.removesuffix('.tsv')+'.json') for i,n in enumerate(FILES)]
SNAPSHOT = dict(throughSource='n2-food-and-household.tsv', wordSourcesThrough='n2-food-and-household.tsv')
REVIEW = 'content/staging/n2-social-settings-review.json'
LEDGER = 'content/source-checks/n2-social-settings-vocabulary.json'
LEGACY = 'content/staging/n2-context-and-mediation-review.json'
IDS = [f'vn3ab{i:03}' for i in range(1,10)] + [f'vn2r{i:03}' for i in range(1,51)]


def sha(value):
    return hashlib.sha256(value).hexdigest()


@lru_cache(maxsize=None)
def previous(path):
    return subprocess.check_output(['git','show',BASELINE+':'+path],cwd=ROOT)


@lru_cache(maxsize=1)
def archived_content():
    data = subprocess.check_output(['git','archive',BASELINE,'content'],cwd=ROOT)
    with tarfile.open(fileobj=io.BytesIO(data)) as stream:
        return {m.name:stream.extractfile(m).read() for m in stream.getmembers() if m.isfile()}


def source_path(name):
    paths = [ROOT/'content'/folder/name for folder in ['authoring','staging']]
    assert sum(p.exists() for p in paths)==1, ('Keep one manuscript',name)
    return next(p for p in paths if p.exists())


def basis_response_checkpoint(resource=None, workflow=None):
    if not (ROOT/'content/source-checks/n2-basis-response-chapter.json').exists():
        return None
    from check_n2_basis_response import BASELINE as checkpoint, check_prior_changes as check_basis
    assert checkpoint == '2a837a821f282a18f81dd53252966a4ba1de08e4'
    check_basis(resource=resource, workflow=workflow)
    return checkpoint


@lru_cache(maxsize=None)
def checkpoint_bytes(checkpoint, path):
    return subprocess.check_output(['git', 'show', checkpoint+':'+path], cwd=ROOT)


def social_metadata(path):
    if (ROOT/'content/source-checks/n2-basis-response-chapter.json').exists():
        return checkpoint_bytes('2a837a821f282a18f81dd53252966a4ba1de08e4', path)
    return (ROOT/path).read_bytes()


def expected_manifest():
    manifest=json.loads(previous('content/manuscripts.json'))
    manifest['entries'] += ENTRIES
    manifest['vocabularySnapshots'].append(SNAPSHOT)
    return manifest


def expected_workflow():
    workflow=previous('.github/workflows/build.yml')
    marker=b'          python3 scripts/check_n2_food.py\n'
    assert workflow.count(marker)==1
    return workflow.replace(marker,b'          python3 scripts/check_n2_social_settings.py\n'+marker)


def check_primary(path):
    review=json.loads((ROOT/REVIEW).read_text())
    assert sha(path.read_bytes())==review['dictionary']['gzipSHA256']
    wanted={int(k):v for k,v in review['dictionaryEntries'].items()}
    found={}
    for _,entry in ET.iterparse(gzip.open(path,'rb'),events=['end']):
        if entry.tag!='entry':continue
        seq=int(entry.findtext('ent_seq'))
        if seq in wanted:found[seq]=primary_entry(entry)
        entry.clear()
    assert found==wanted, 'Stored primary facts differ from the pinned dictionary'
    return dict(dictionaryEntriesChecked=len(found),gzipSHA256=review['dictionary']['gzipSHA256'])


def fragments(text):
    return {text[i:i+20] for i in range(len(text)-19)}


def plain(sentence):
    return ''.join(s['text'] for s in sentence['segments'])


@lru_cache(maxsize=1)
def source_review():
    review=json.loads((ROOT/REVIEW).read_text())
    assert type(review['registered']) is bool
    assert (review['baselineCommit'],review['baselineResourceSHA256'])==(BASELINE,BASELINE_SHA256)
    assert sha(previous(RESOURCE))==BASELINE_SHA256
    assert (review['independentLanguageReviews'],review['nativeIOSCompiled'],
            review['copiedSourceExamples'],review['bundledFullDictionary'])==(0,False,False,False)
    facts=review['wordEntries']
    assert len(facts)==59 and {f['itemID'] for f in facts}==set(IDS)
    assert Counter(f['level'] for f in facts)==dict(N3=9,N2=50)
    before=json.loads(previous(RESOURCE));old_words={w['id']:w for w in before['items'] if w['kind']=='word'}
    seed=copy.deepcopy(before)
    for f in facts:
        e=review['dictionaryEntries'][str(f['entryID'])]
        assert f['dictionaryEntry']==e
        assert f['text'] in {s['text'] for s in e['spellings']} or any(kana(r['reading'])==kana(f['text']) for r in e['readings'])
        assert all(not s['information'] for s in e['spellings'] if s['text']==f['text'])
        assert f['selectedSenseFacts']==[s for s in e['senses'] if s['ordinal'] in f['senseOrdinals']]
        allowed_misc={'historical term'} if f['text']=='中世' else set()
        assert all(set(s['misc'])<=allowed_misc and not s['dialect'] for s in f['selectedSenseFacts'])
        assert all(not s['spellings'] or f['text'] in s['spellings'] for s in f['selectedSenseFacts'])
        assert [r['reading'] for r in f['readingSources']]==[f['primaryReading']]+f['acceptedReadings']
        for src in f['readingSources']:
            assert src['entryID']==f['entryID']
            assert any(kana(r['reading'])==src['reading'] and not r['information'] and
                       (not r['restrictions'] or f['text'] in r['restrictions']) for r in e['readings'])
            selected=[s for s in e['senses'] if s['ordinal'] in src['senseOrdinals']]
            assert len(selected)==len(src['senseOrdinals'])
            assert all(not s['readings'] or src['reading'] in map(kana,s['readings']) for s in selected)
        if f['level']=='N2':
            assert f['referenceFacts'] and all(r['level']=='N2' and r.get('jmdict_id')==f['entryID'] for r in f['referenceFacts'])
            assert any(kana(r['reading'])==f['primaryReading'] for r in f['referenceFacts'])
        else:
            assert 'project reading prerequisite' in f['levelDecision'] and 'no N2 root credit' in f['levelDecision']
        owner=f['lexemeID']
        assert f['newRootCredit']==(owner is None)
        assert f['existingRootIDs']==([owner] if owner else [])
        if owner: assert (f['itemID'],owner)==('vn3ab009','vn3a049')
        forms={kana(k['text']) for k in e['spellings']}|{kana(r['reading']) for r in e['readings']}
        aliases=forms|{x+'する' for x in forms}|{prefix+x for prefix in ['お','ご','御'] for x in forms}
        for old in ([] if owner else old_words.values()):
            assert old.get('jmdictEntryID')!=f['entryID'] and kana(old['text']) not in aliases,(f['itemID'],old['id'])
        seed['items'].append(dict(id=f['itemID'],kind='word',text=f['text'],reading=f['primaryReading'],
                                acceptedReadings=f['acceptedReadings'],meaning=f['authoredMeaning'],jmdictEntryID=f['entryID']))
        if owner:seed['items'][-1].update(lexemeID=owner,readingOwnerID=owner)
    assert sum(f['newRootCredit'] for f in facts)==58
    assert sum(f['newRootCredit'] for f in facts if f['level']=='N2')==50
    assert sum(f['newRootCredit'] for f in facts if f['level']=='N3')==8
    assert next(f for f in facts if f['itemID']=='vn3ab009')['lexemeID']=='vn3a049'
    assert len(review['dictionaryEntries'])==59
    teishi=next(f for f in facts if f['itemID']=='vn2r025')
    assert teishi['primaryReading']=='ていし' and teishi['acceptedReadings']==[]
    assert teishi['senseOrdinals']==[1,2]
    assert review['readingSelection']['vn2r025']['sourceURL']=='https://kotobank.jp/word/%E5%81%9C%E6%AD%A2-568461'
    assert review['readingSelection']['vn2r025']['scope']=='modern motion and operation stopping; prohibition and historical ritual contexts deferred'
    assert next(f for f in facts if f['itemID']=='vn2r006')['acceptedReadings']==[]
    assert next(f for f in facts if f['itemID']=='vn2r027')['acceptedReadings']==[]
    assert next(f for f in facts if f['itemID']=='vn2r045')['acceptedReadings']==[]
    assert review['deferredComparisons'][0]['referenceWord']=='製作'
    assert review['deferredComparisons'][0]['existingItemID']=='vn3i035'
    assert review['deferredComparisons'][0]['newRootCredit']==0
    validate_lexemes(seed['items'])
    batches=[compile_manuscript(source_path(name),seed) for name in FILES]
    combined={k:[v for b in batches for v in b.get(k,[])] for k in COLLECTIONS}
    assert [w['id'] for w in combined['items']]==IDS
    assert (len(combined['sentences']),len(combined['exercises']),len(combined['lessons']))==(118,59,13)
    compiled={w['id']:w for w in combined['items']}
    for f in facts:
        w=compiled[f['itemID']]
        assert (w['text'],w['reading'],w['meaning'],w['partOfSpeech'],w['level'])==(f['text'],f['primaryReading'],f['authoredMeaning'],f['authoredPartOfSpeech'],f['level'])
        assert w['jmdictEntryID']==f['entryID'] and w.get('acceptedReadings',[])==f['acceptedReadings']
        assert w.get('lexemeID')==f['lexemeID'] and w.get('readingOwnerID')==f['lexemeID']
        assert len(w['exampleSentenceIDs'])==2 and f['usageNote'] in w['explanation']
        assert not w.get('readingCue') or w['reading'] not in kana(w['readingCue'])
        exercise=next(e for e in combined['exercises'] if e['targetID']==w['id'])
        assert set(exercise['choices'])=={f['authoredMeaning'],*f['authoredDistractors']}
        assert exercise['choices'][exercise['answerIndex']]==f['authoredMeaning']
    index=copy.deepcopy(before)
    for k in COLLECTIONS:index[k]+=combined[k]
    rank={s['id'].upper():i for i,s in enumerate(index['stages'])}
    index['lessons'].sort(key=lambda l:rank[l['level']])
    validate(index)
    for k in COLLECTIONS:
        added={v['id'] for v in combined[k]}
        assert not added&{v['id'] for v in before[k]}
        assert [v for v in index[k] if v['id'] not in added]==before[k],('Old collection changed',k)
    lookup=word_lookup(index['items']);byid={w['id']:w for w in index['items']};occurrences=0
    sentences={s['id']:s for s in combined['sentences']}
    for name in FILES:
        for line in source_path(name).read_text().splitlines():
            row=line.split('\t')
            if row[0]!='E':continue
            assert all(lemma!='-' for _,_,lemma in RUBY.findall(row[3])),'No lexical word may be hidden as a grammar exclusion'
            segments,words=markup_sentence(row[3],lookup)
            assert all(w['itemID'] for w in words),('Untaught occurrence',row[1:3])
            assert sentences['s'+row[1]+row[2]]['segments']==segments
            if row[1].startswith('vn3'):
                assert all(byid[w['itemID']]['level']!='N2' for w in words),('Prerequisite needs a later word',row[1:3])
            occurrences+=len(words)
    assert occurrences==review['annotatedOccurrences']==764
    for f in review['semanticBindings']:
        parts=sentences[f['sentenceID']]['segments']
        assert any(s['text']==f['surface'] and s['itemID']==f['itemID'] for s in parts),f
        assert not {s['itemID'] for s in parts}&set(f['forbiddenItemIDs']),f
    assert len(review['semanticBindings'])>=18 and review['grammarExclusions']==[]
    old_sentences={s['id']:s for s in before['sentences']}
    heldout=[r for r in before['readings'] if r.get('purpose')=='assessment']
    assert len(heldout)==review['oldHeldoutReadingsProtected']==87
    protected=set().union(*(fragments(''.join(plain(old_sentences[s]) for s in r['sentenceIDs'])) for r in heldout))
    assert not set().union(*(fragments(plain(s)) for s in combined['sentences']))&protected
    assert (review['fragmentCharacters'],review['acrossBlockBoundaries'])==(20,True)
    summary=dict(registered=review['registered'],newRoots=58,newN2Roots=50,newN3Roots=8,
                 newMeaningTargets=59,additionalSenses=1,contexts=118,exercises=59,lessons=13,
                 newReadings=0,annotatedOccurrences=occurrences,unknownOccurrences=0,
                 oldSourcesChecked=134,oldHeldoutReadingsProtected=87,oldHeldoutLeaks=0,
                 fragmentCharacters=20,acrossBlockBoundaries=True,independentLanguageReviews=0,nativeIOSCompiled=False)
    return index,batches,combined,summary


@lru_cache(maxsize=1)
def expected_runtime():
    index,_,_,_=source_review()
    return (json.dumps(index,ensure_ascii=False,indent=2)+'\n').encode()


def expected_ledger():
    index,batches,combined,summary=source_review()
    runtime=expected_runtime()
    report=json.loads(previous(LEGACY));report['runtimeResourceSHA256']=sha(runtime)
    return dict(status='Registered people and social-setting vocabulary; independent language review0',baselineCommit=BASELINE,
                baselineRuntimeSHA256=BASELINE_SHA256,runtimeSHA256=sha(runtime),manuscripts=FILES,
                manifestAdditions=ENTRIES,vocabularySnapshot=SNAPSHOT,
                newSourceSHA256={n:sha(source_path(n).read_bytes()) for n in FILES},
                reviewSHA256={REVIEW:sha((ROOT/REVIEW).read_bytes())},
                newIDs={k:[v['id'] for v in combined[k]] for k in COLLECTIONS},
                workflowSHA256=sha(expected_workflow()),summary=summary)


def check_history(registered):
    review=json.loads((ROOT/REVIEW).read_text())
    hashes={n.removeprefix('content/authoring/'):sha(b) for n,b in archived_content().items() if n.startswith('content/authoring/') and n.endswith('.tsv')}
    assert len(hashes)==review['previousAuthoringFilesChecked']==134
    assert sha(json.dumps(hashes,sort_keys=True).encode())==review['previousAuthoringIndexSHA256']
    for name,data in archived_content().items():
        if registered and name in ['content/manuscripts.json',LEGACY]:continue
        assert social_metadata(name)==data, ('Historical content changed',name)
    assert {n:sha(source_path(n).read_bytes()) for n in FILES}==review['manuscriptsSHA256']
    assert all(source_path(n).parent==ROOT/'content'/('authoring' if registered else 'staging') for n in FILES)
    return len(archived_content())


def check_sources():
    basis_response_checkpoint()
    index,batches,combined,summary=source_review()
    check_history(summary['registered'])
    return summary


def check_prior_changes(resource=None,workflow=None):
    checkpoint=basis_response_checkpoint(resource=resource,workflow=workflow)
    index,batches,combined,summary=source_review()
    assert summary['registered'] is True
    count=check_history(True)
    actual=social_metadata(RESOURCE) if checkpoint is not None or resource is None else resource
    # Read the live bytes every time. Only the immutable reconstruction is
    # cached; overrides and file mutations still receive the same full check.
    assert actual==expected_runtime() or json.loads(actual)==index, 'Social-setting vocabulary or historical course differs from reconstruction'
    assert course_source('Version.xcconfig') == previous('Version.xcconfig')
    actual_workflow=social_metadata('.github/workflows/build.yml') if checkpoint is not None or workflow is None else workflow
    assert actual_workflow==expected_workflow(), 'Social-setting content and existing native checks must remain'
    assert json.loads(social_metadata('content/manuscripts.json'))==expected_manifest()
    report=json.loads(previous(LEGACY));report['runtimeResourceSHA256']=sha(social_metadata(RESOURCE))
    assert json.loads(social_metadata(LEGACY))==report
    assert json.loads((ROOT/LEDGER).read_text())==expected_ledger()
    for entry,batch in zip(ENTRIES,batches):
        assert json.loads((ROOT/'content/batches'/entry['batch']).read_text())==batch
    return dict(baselineCommit=BASELINE,oldContentFilesPreserved=count,
                allOldCollectionsPreserved=True,versionUnchanged=True,**{k:v for k,v in summary.items() if k!='registered'})


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--jmdict',type=lambda v:ROOT/v);a=p.parse_args()
    result=dict(source=check_sources())
    if (ROOT/LEDGER).exists():result['compatibility']=check_prior_changes()
    if a.jmdict:result['primary']=check_primary(a.jmdict)
    print(json.dumps(result,ensure_ascii=False))
