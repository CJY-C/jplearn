"""Provide immutable input batches for an earlier chapter's source recipe.

The latest chapter still verifies the live resource, manuscript registry and
every permitted source edit. Older recipes use its pinned handoff to avoid
mistaking a later reviewed link for part of their own original batch.
"""
from functools import lru_cache
import hashlib
import json
import subprocess

from build_content import ROOT


@lru_cache(maxsize=None)
def previous(commit, path):
    return subprocess.check_output(["git", "show", commit + ":" + path], cwd=ROOT)


def overrides_before(ledger_name, manifest):
    path = ROOT / "content/source-checks" / ledger_name
    if not path.exists():
        return {}
    ledger = json.loads(path.read_text())
    commit = ledger["baselineCommit"]
    resource = previous(commit, "Sources/LearningCore/Resources/foundation.json")
    assert hashlib.sha256(resource).hexdigest() == ledger["baselineRuntimeSHA256"]
    before = json.loads(previous(commit, "content/manuscripts.json"))
    assert manifest["entries"][:len(before["entries"])] == before["entries"], "Historical manuscript registry changed"
    by_source = {r["source"]: r for r in before["entries"]}
    return {ROOT / "content/batches" / r["batch"]:
            json.loads(previous(commit, "content/batches/" + by_source[r["source"]]["batch"]))
            if r["source"] in by_source else {}
            for r in manifest["entries"]}
