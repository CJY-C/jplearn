#!/usr/bin/env python3
"""Compile registered manuscripts with explicit vocabulary contexts.

Word batches are compiled twice in memory so cross-batch links do not depend on
file order or stale generated data. A declared historical snapshot keeps earlier
manuscripts on their reviewed vocabulary, while new manuscripts use the complete
index. Validate every replacement before writing; --check only reads files.
"""
import argparse
import json
from pathlib import Path

from build_content import ROOT, make_pack
from compile_grammar import compile_manuscript as grammar
from compile_readings import compile_manuscript as reading
from compile_words import compile_manuscript as word

COMPILERS = {"grammar": grammar, "reading": reading, "word": word}


def vocabulary_snapshots(records, manifest, static_word_ids, declared_ids):
    """Map reviewed source ranges to their explicitly declared word boundary.

    This does not pick a meaning from an ambiguous spelling. It preserves the
    reviewed index for old manuscripts, including their unresolved occurrences;
    the ordinary resolver still requires explicit IDs for new homographs/senses.
    All boundaries refer to source declarations, never stale generated JSON.
    """
    # The manifest declares historical boundaries; execution order is irrelevant.
    authored = manifest.get('entries', records)
    assert {r['source']: r['kind'] for r in authored} == {r['source']: r['kind'] for r in records}, 'Snapshot sources differ from compilation inputs'
    positions = {record['source']: i for i, record in enumerate(authored)}
    contexts, start, previous_word_end = {}, 0, -1
    for snapshot in manifest.get('vocabularySnapshots', []):
        assert set(snapshot) == {'throughSource', 'wordSourcesThrough'}, 'Invalid vocabulary snapshot fields'
        through, words_through = snapshot['throughSource'], snapshot['wordSourcesThrough']
        assert through in positions and words_through in positions, 'Unknown vocabulary snapshot source'
        end, word_end = positions[through], positions[words_through]
        assert start <= end and previous_word_end <= word_end <= end, 'Unordered or forward vocabulary snapshot'
        assert authored[word_end]['kind'] == 'word', 'Vocabulary boundary must name a word manuscript'
        allowed = set(static_word_ids)
        for record in authored[:word_end + 1]:
            allowed.update(declared_ids.get(record['source'], set()))
        for record in authored[start:end + 1]:
            contexts[record['source']] = frozenset(allowed)
        start = end + 1
        previous_word_end = word_end
    return contexts


def entries():
    manifest = json.loads((ROOT / "content/manuscripts.json").read_text())
    assert manifest["version"] == 1
    if source := manifest.get("pronunciationSource"):
        assert Path(source).name == source and (ROOT / "content" / source).is_file(), "Missing pronunciation source"
    if source := manifest.get("ruleSource"):
        assert Path(source).name == source and (ROOT / "content" / source).is_file(), "Missing rule source"
    records = manifest["entries"]
    for field in ("source", "batch"):
        values = [r[field] for r in records]
        assert len(values) == len(set(values)), f"Duplicate manuscript {field}"
        assert all(Path(v).name == v for v in values), "Use sibling file names"
    assert all(r["kind"] in COMPILERS for r in records)
    actual_sources = {p.name for p in (ROOT / "content/authoring").glob("*.tsv")}
    assert {r["source"] for r in records} == actual_sources, "Unregistered or missing manuscript"
    allowed_batches = {r["batch"] for r in records} | set(manifest["staticBatches"])
    actual_batches = {p.name for p in (ROOT / "content/batches").glob("*.json")}
    assert actual_batches <= allowed_batches, "Unregistered generated batch"
    assert set(manifest["staticBatches"]) <= actual_batches, "Missing static batch"
    return records


def compile_all():
    records = entries()
    manifest = json.loads((ROOT / 'content/manuscripts.json').read_text())
    # Compile from authored/static records; stale managed JSON must not provide
    # phantom targets or prevent regeneration. All replacements validate later.
    # Pronunciation annotations belong to the finished pack; their targets may
    # be supplied by word manuscripts that are deliberately absent from this seed.
    index = make_pack(overrides={ROOT / "content/batches" / r["batch"]: {} for r in records}, include_pronunciation=False, include_rules=False)
    static_words = {w['id'] for w in index['items'] if w['kind'] == 'word'}
    declared_ids = {}
    # Explicit sense references may point to a later manuscript. Seed every
    # declared word before compiling examples, so file order cannot pick a sense.
    for record in records:
        if record["kind"] != "word": continue
        declared = {}
        fields = [line.split("\t") for line in (ROOT / "content/authoring" / record["source"]).read_text().splitlines()
                  if line and not line.startswith("#")]
        for row in fields:
            if row[0] == "W":
                _, wid, text, reading, _, meaning, *_ = row
                assert wid not in declared, f"Duplicate word declaration: {wid}"
                declared[wid] = dict(id=wid, kind="word", text=text, reading=reading, meaning=meaning)
        for row in fields:
            if row[0] == "A": declared[row[1]]["acceptedReadings"] = row[2].split(",")
            if row[0] == "G": declared[row[1]]["lexemeID"] = row[2]
            if row[0] == "J": declared[row[1]]["jmdictEntryID"] = int(row[2])
        assert not {w["id"] for w in index["items"]} & declared.keys(), "Duplicate authored word ID"
        index["items"].extend(declared.values())
        declared_ids[record['source']] = set(declared)
    snapshots = vocabulary_snapshots(records, manifest, static_words, declared_ids)
    outputs = {}

    def compile_one(record):
        context = index
        allowed = snapshots.get(record['source'])
        if allowed is not None:
            context = dict(index, items=[w for w in index['items']
                                        if w['kind'] != 'word' or w['id'] in allowed])
        result = COMPILERS[record["kind"]](ROOT / "content/authoring" / record["source"], context)
        batch = result[0] if record["kind"] == "grammar" else result
        outputs[ROOT / "content/batches" / record["batch"]] = batch
        ids = {i["id"] for i in batch.get("items", [])}
        index["items"] = [i for i in index["items"] if i["id"] not in ids] + batch.get("items", [])

    for _ in range(2):
        for record in records:
            if record["kind"] == "word": compile_one(record)
    # Rule references are needed when compiling reading prerequisites. Load
    # them only after words, since regular-word references cannot validate in
    # the deliberately empty authored seed. The final pack validates both.
    if source := manifest.get("ruleSource"):
        index["learningRules"] = json.loads((ROOT / "content" / source).read_text())["learningRules"]
    for record in records:
        if record["kind"] != "word": compile_one(record)
    make_pack(overrides=outputs)
    return outputs


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    outputs = compile_all()
    for path, batch in outputs.items():
        text = json.dumps(batch, ensure_ascii=False, indent=2) + "\n"
        if args.check:
            assert path.exists() and path.read_text() == text, f"Stale manuscript batch: {path.name}"
        else:
            path.write_text(text)
    print(f'{len(outputs)} manuscript batches {"checked" if args.check else "compiled"}.')


if __name__ == "__main__": main()
