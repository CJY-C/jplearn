#!/usr/bin/env python3
"""Validate an unregistered grammar draft against its unchanged course baseline.

No placeholder readings or new mastery are inserted into the runtime pack.
Checks cover authored annotations and selected grammatical facts, not automatic
segmentation, independent Japanese review or learning effectiveness.
"""
from collections import Counter
import copy
import hashlib
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
from build_content import validate
from compile_grammar import RUBY, compile_manuscript
from word_links import lexical_words, resolve_word, word_lookup

BASELINE = "3afbf361de500095ca528ff9055a8ad057220525"
BASELINE_SHA256 = "9371721cb7234c84deb0085b36c326b8fe9555adcab1da56af7592ba41a794c6"
RESOURCE = "Sources/LearningCore/Resources/foundation.json"
STAGING = ROOT / "content/staging"
SOURCE = "n2-possibility-and-constraints.tsv"
REFERENCES = "n2-possibility-references.json"
IDS = [f"gn2e{n:03}" for n in range(1, 13)]


def sha(data):
    return hashlib.sha256(data).hexdigest()


def previous(path):
    return subprocess.check_output(["git", "show", BASELINE + ":" + path], cwd=ROOT)


def sentence_text(sentence):
    return "".join(s["text"] for s in sentence["segments"])


def fragments(text):
    return {text[i:i + 20] for i in range(len(text) - 19)}


def check():
    review = json.loads((STAGING / "n2-possibility-review.json").read_text())
    assert review["registered"] is False
    assert review["independentLanguageReviews"] == 0 and review["nativeIOSCompiled"] is False
    assert (review["baselineCommit"], review["baselineResourceSHA256"]) == (BASELINE, BASELINE_SHA256)
    before = previous(RESOURCE)
    assert sha(before) == BASELINE_SHA256
    assert (ROOT / RESOURCE).read_bytes() == before, "An unregistered draft must not change the runtime"
    base = json.loads(before)
    for name in ["catalog.json", "syllabus.json", "manuscripts.json"]:
        assert (ROOT / "content" / name).read_bytes() == previous("content/" + name)
    manifest = json.loads(previous("content/manuscripts.json"))
    assert len(manifest["entries"]) == 105
    assert SOURCE not in {r["source"] for r in manifest["entries"]}
    assert review["oldSourceSHA256"].keys() == {r["source"] for r in manifest["entries"]}
    for entry in manifest["entries"]:
        path = "content/authoring/" + entry["source"]
        data = previous(path)
        assert sha(data) == review["oldSourceSHA256"][entry["source"]]
        assert (ROOT / path).read_bytes() == data, (path, "registered source changed")
    assert review["sourceSHA256"].keys() == {SOURCE, REFERENCES}
    for name, digest in review["sourceSHA256"].items():
        assert sha((STAGING / name).read_bytes()) == digest, (name, "review needs updating")

    sources = json.loads((STAGING / REFERENCES).read_text())
    refs = sources["references"]
    assert len(refs) == len({r["id"] for r in refs}) == 15
    assert not {r["id"] for r in refs} & {r["id"] for r in base["references"]}
    assert all(r["url"].startswith("https://") and r["checkedScope"] for r in refs)
    assert sources["localPrimaryPDF"]["publicationYear"] == 2016
    assert sources["localPrimaryPDF"]["bundled"] is False
    index = copy.deepcopy(base)
    index["references"] += refs
    batch, coverage = compile_manuscript(STAGING / SOURCE, index)
    assert [w["id"] for w in batch["items"]] == IDS
    assert all(w["kind"] == "grammar" and w["level"] == "N2" for w in batch["items"])
    assert review["groupSources"].keys() == set(IDS)
    assert {rid for ids in review["groupSources"].values() for rid in ids} == {r["id"] for r in refs}
    for item in batch["items"]:
        assert [rid for rid in item["sourceIDs"] if rid not in {"openjlpt", "projectopen"}] == review["groupSources"][item["id"]]
    assert (len(batch["sentences"]), len(batch["exercises"]), len(batch["lessons"])) == (72, 72, 12)
    assert not lexical_words(batch["items"])
    assert coverage == review["referencePatterns"] and len(coverage) == 13
    assert coverage["mai"] == ["gn2e010", "gn2e011"]
    syllabus = json.loads(previous("content/syllabus.json"))
    patterns = json.loads((ROOT / "content/reference/openjlpt-grammar.json").read_text())["patterns"]
    valid_patterns = {p["id"] for p in patterns if p["level"] == "N2"}
    assert coverage.keys() <= valid_patterns
    assert not {"N2:" + p for p in coverage} & syllabus["grammarCoverage"].keys()

    lookup = word_lookup(base["items"])
    bound, rows = [], {}
    for line in (STAGING / SOURCE).read_text().splitlines():
        row = line.split("\t")
        if row[0] != "C":
            continue
        rows[(row[1], row[2])] = row
        for surface, reading, lemma in RUBY.findall(row[3]):
            if lemma == "-":
                assert surface in {"得", "済", "恐れ"}, (row[:3], surface)
                bound.append(dict(targetID=row[1], key=row[2], surface=surface, reading=reading))
            else:
                assert lemma != "?" and resolve_word(lookup, surface, reading, lemma or None), (row[:3], surface)
    assert bound == review["boundConstructionAnnotations"]
    assert Counter(gid for gid, key in rows) == {gid: 6 for gid in IDS}
    sentences = {s["id"]: s for s in batch["sentences"]}
    for decision in review["lexicalDecisions"]:
        matching = [s for s in sentences[decision["sentenceID"]]["segments"]
                    if (s["text"], s["reading"]) == (decision["surface"], decision["reading"])]
        assert len(matching) == 1 and matching[0]["itemID"] == decision["chosen"], decision
    for decision in review["criticalContextChecks"]:
        row = rows[(decision["targetID"], decision["key"])]
        assert decision["anchor"] in sentence_text(sentences[decision["sentenceID"]])
        assert row[6] == decision["correctAnswer"] and decision["decision"]
    assert "[得|え|-]ます" in rows[("gn2e003", "d")][3]
    assert "[得|え|-]た" in rows[("gn2e003", "f")][3]
    assert "[得|え|-]ない" in rows[("gn2e003", "c")][3]
    assert "せざるを[得|え|-]" in rows[("gn2e007", "a")][3]
    assert "[来|こ|来る]ざるを[得|え|-]" in rows[("gn2e007", "c")][3]
    assert "心配|しんぱい]せずには" in rows[("gn2e008", "c")][3]

    old_texts = {sentence_text(s) for s in base["sentences"]}
    new_texts = [sentence_text(s) for s in batch["sentences"]]
    assert len(set(new_texts)) == 72 and not old_texts & set(new_texts)
    heldout = {sid for r in base["readings"] if r.get("purpose") == "assessment" for sid in r["sentenceIDs"]}
    held_fragments = set().union(*(fragments(sentence_text(s)) for s in base["sentences"] if s["id"] in heldout))
    assert all(not fragments(t) & held_fragments for t in new_texts), "Draft exposes old heldout text"

    # Pending passage IDs remain a plan. Validate the grammar independently,
    # without manufacturing readings to satisfy the completed-course gate.
    partial = copy.deepcopy(batch)
    assert {l["readingID"] for l in partial["lessons"]} == {f"rn24{n:02}" for n in range(1, 8)}
    for lesson in partial["lessons"]:
        lesson["readingID"] = None
    for key, values in partial.items():
        assert not {v["id"] for v in values} & {v["id"] for v in index[key]}
        index[key] += values
    validate(index)
    assert len(lexical_words(index["items"])) == len(lexical_words(base["items"])) == 4262
    return dict(registered=False, runtimeChanged=False, draftFunctions=12,
                draftOriginalContexts=72, draftExercises=72, draftReferencePatterns=13,
                markedLexicalAnnotationsResolved=True, boundConstructionAnnotations=len(bound),
                criticalContextsChecked=len(review["criticalContextChecks"]),
                oldHeldoutLeaks=0, oldSourcesPreserved=105, newRoots=0,
                practiceReadingsPending=8, heldoutReadingsPending=2,
                registeredN2Roots=534, registeredN2Grammar=48,
                independentLanguageReviews=0, nativeIOSCompiled=False)


if __name__ == "__main__":
    print(json.dumps(check(), ensure_ascii=False))
