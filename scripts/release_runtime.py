"""Keep the course-only checkpoints intact across the 0.21.3 runtime merge."""
from functools import lru_cache
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]
COURSE = 'de1fb2f10853337dc734f43f0ae4ea30a8658626'
RUNTIME = '402aed7944cf73146ade54751bf4fea06c840144'
VERSION = b'MARKETING_VERSION = 0.22.0\nCURRENT_PROJECT_VERSION = 40\n'


@lru_cache(maxsize=None)
def original(commit, path):
    return subprocess.check_output(['git', 'show', commit + ':' + path], cwd=ROOT)


def course_source(path):
    """Verify the live file before returning the historical course checkpoint."""
    expected = VERSION if path == 'Version.xcconfig' else original(RUNTIME, path)
    assert (ROOT / path).read_bytes() == expected, ('Release runtime changed', path)
    return original(COURSE, path)


def check_runtime():
    paths = subprocess.check_output(['git', 'ls-tree', '-r', '--name-only', RUNTIME,
                                     'App', 'Sources', 'Tests/JPLearnAppTests', 'Tests/JPLearnUITests'],
                                    cwd=ROOT, text=True).splitlines()
    swift = {p for p in paths if p.endswith('.swift')}
    actual = {p.relative_to(ROOT).as_posix() for folder in
              ['App', 'Sources', 'Tests/JPLearnAppTests', 'Tests/JPLearnUITests']
              for p in (ROOT / folder).rglob('*.swift')}
    assert actual == swift, ('Release source set changed', actual ^ swift)
    for path in swift | {'project.yml', 'Package.swift', 'Tests/LearningCoreTests/BackupRestoreTests.swift',
                         'Tests/LearningCoreTests/LearningOverviewTests.swift',
                         'Tests/LearningCoreTests/QuestionAnnotationsTests.swift'}:
        assert (ROOT / path).read_bytes() == original(RUNTIME, path), ('Hotfix parity changed', path)
    course_source('Version.xcconfig')
    return len(swift)
