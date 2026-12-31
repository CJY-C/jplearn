#!/usr/bin/env python3
"""Verify hotfix code parity while preserving the verified0.22 course bytes.

This checks source integration, not native execution of the0.22 application.
"""
from functools import lru_cache
import hashlib
import io
import json
from pathlib import Path
import subprocess
from release_runtime import course_source, check_runtime
import tarfile

ROOT = Path(__file__).resolve().parents[1]
BASELINE = '22f3b0d52f6a89c95529ed60347fc5b3cf30ff60'
HOTFIX = '7c7b41b2baa16ccd8c62c309932ea460b73d590b'
RELEASE_POLICY = 'a78d6fa76d100fce0074a96ba064b0cb4c4200df'
WORKFLOW_BASE = 'af4b3fcc9d96652d829004f805ff9ae6bead6c91'
RESOURCE = 'Sources/LearningCore/Resources/foundation.json'
RESOURCE_SHA256 = '6d97748d357f7dc67bdd01d668a532175a0d8c3aadbb77b2c30b72674b2bcbfe'
LEDGER = 'content/source-checks/runtime-integration-0.22.json'
COPIED_PATHS = [
    'App/JPLearnApp.swift', 'App/Services/AppModel.swift', 'App/Views/CourseViews.swift',
    'App/Views/LibraryView.swift', 'App/Views/RubyText.swift', 'App/Views/SessionView.swift',
    'App/Views/SettingsView.swift', 'App/Views/TextControls.swift',
    'Sources/LearningCore/InstalledBuild.swift', 'Sources/LearningCore/LocalRecovery.swift',
    'Sources/LearningCore/ReadingAnnotations.swift', 'Tests/ContentTests/release_fixtures.py',
    'Tests/ContentTests/test_build_release.py', 'Tests/ContentTests/test_release_publication.py',
    'Tests/JPLearnAppTests/UpgradeRecoveryTests.swift', 'Tests/JPLearnUITests/SmallScreenTests.swift',
    'Tests/LearningCoreTests/InstalledBuildTests.swift', 'Tests/LearningCoreTests/LocalRecoveryTests.swift',
    'Tests/LearningCoreTests/ReadingAnnotationsTests.swift', 'scripts/build_release.py',
    'scripts/check_archive.py', 'scripts/check_ios_test_runs.py',
    'scripts/publish_release.py', 'scripts/publish_release.sh',
    'Sources/LearningCore/QuestionAnnotations.swift',
    'Tests/LearningCoreTests/QuestionAnnotationsTests.swift',
    'Tests/JPLearnAppTests/ReadingProgressTests.swift',
]
MIGRATED_TESTS = ['Tests/LearningCoreTests/RestrictionChapterTests.swift',
                  'Tests/LearningCoreTests/IntegrationBridgeTests.swift']


def sha(data):
    return hashlib.sha256(data).hexdigest()


@lru_cache(maxsize=None)
def historical(commit, path):
    return subprocess.check_output(['git', 'show', commit + ':' + path], cwd=ROOT)


@lru_cache(maxsize=1)
def expected_workflow():
    old = historical(BASELINE, '.github/workflows/build.yml')
    hotfix = historical(WORKFLOW_BASE, '.github/workflows/build.yml')
    marker = b'      - name: Validate authored content and curriculum coverage\n        run: |\n'
    old_block = old.split(marker, 1)[1].split(b'      - name:', 1)[0]
    hotfix_block = hotfix.split(marker, 1)[1].split(b'      - name:', 1)[0]
    entry = b'          python3 scripts/check_n2_degree.py\n'
    assert old_block.count(entry) == 1
    new_block = old_block.replace(entry, b'          python3 scripts/check_runtime_integration.py\n' + entry)
    assert hotfix.count(hotfix_block) == 1
    return hotfix.replace(hotfix_block, new_block)


def migrated_test(path):
    source = historical(BASELINE, path)
    for name in ['segment', 'word']:
        source = source.replace(f'isVisible({name}, showReading: true)'.encode(),
                                f'isVisible({name})'.encode())
        source = source.replace(f'isVisible({name}, showReading: false, showKatakana: true)'.encode(),
                                f'isVisible({name}, showAnnotations: true)'.encode())
    assert source != historical(BASELINE, path)
    return source


def body_checkpoint(resource=None, workflow=None):
    if not (ROOT / 'content/source-checks/n2-body-vocabulary.json').exists():
        return None
    from check_n2_body import BASELINE as checkpoint, check_prior_changes as check_body
    assert checkpoint == 'a0e99f17b6c6f93c8621e190e137db7cd5671a25'
    check_body(resource=resource, workflow=workflow)
    return checkpoint


def expected_ledger():
    return dict(format='dev.jplearn.runtime-integration', schemaVersion=1,
                baselineCommit=BASELINE, hotfixCommit=HOTFIX, workflowBaseCommit=WORKFLOW_BASE,
                buildTrigger='workflow_dispatch', resourceSHA256=RESOURCE_SHA256,
                version='0.22.0', build=37, native022Executed=False,
                copiedSourceSHA256={path: sha(historical(HOTFIX, path)) for path in COPIED_PATHS},
                migratedTestsSHA256={path: sha(migrated_test(path)) for path in MIGRATED_TESTS},
                workflowSHA256=sha(expected_workflow()), independentLanguageReviews=0)


@lru_cache(maxsize=1)
def check_sources():
    checkpoint = body_checkpoint()
    baseline = historical(BASELINE, RESOURCE)
    assert sha(baseline) == RESOURCE_SHA256
    archived = subprocess.check_output(['git', 'archive', BASELINE, 'content'], cwd=ROOT)
    count, sources = 0, 0
    with tarfile.open(fileobj=io.BytesIO(archived)) as archive:
        for member in archive.getmembers():
            if not member.isfile():
                continue
            data = historical(checkpoint, member.name) if checkpoint else (ROOT / member.name).read_bytes()
            assert data == archive.extractfile(member).read(), member.name
            count += 1
            sources += member.name.startswith('content/authoring/') and member.name.endswith('.tsv')
    assert sources == 128
    return dict(oldContentFilesPreserved=count, oldAuthoringFilesPreserved=sources)


def check_prior_changes(resource=None, workflow=None):
    checkpoint = body_checkpoint(resource=resource, workflow=workflow)
    source = check_sources()
    actual = historical(checkpoint, RESOURCE) if checkpoint else ((ROOT / RESOURCE).read_bytes() if resource is None else resource)
    assert sha(actual) == RESOURCE_SHA256, 'Runtime integration cannot change the course'
    version = b'MARKETING_VERSION = 0.22.0\nCURRENT_PROJECT_VERSION = 37\n'
    check_runtime()
    assert course_source('Version.xcconfig') == version
    live_workflow = historical(checkpoint, '.github/workflows/build.yml') if checkpoint else ((ROOT / '.github/workflows/build.yml').read_bytes() if workflow is None else workflow)
    assert (ROOT / 'AGENTS.md').read_bytes() == historical(RELEASE_POLICY, 'AGENTS.md')
    assert live_workflow == expected_workflow(), 'Content and staged native checks must remain complete'
    for path in COPIED_PATHS:
        assert course_source(path) == historical(HOTFIX, path), ('Hotfix parity changed', path)
    for path in MIGRATED_TESTS:
        assert (ROOT / path).read_bytes() == migrated_test(path), ('Annotation assertions changed', path)
    assert json.loads((ROOT / LEDGER).read_text()) == expected_ledger()
    return dict(**source, copiedHotfixFiles=len(COPIED_PATHS), migratedAnnotationTests=2,
                courseUnchanged=True, build=37, buildTrigger='workflow_dispatch', native022Executed=False,
                subsequentBodyChapterVerified=bool(checkpoint))


if __name__ == '__main__':
    print(json.dumps(check_prior_changes(), ensure_ascii=False))
