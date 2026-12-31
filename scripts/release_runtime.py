"""Keep the course-only checkpoints intact across the 0.21.3 runtime merge."""
from functools import lru_cache
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]
COURSE = 'de1fb2f10853337dc734f43f0ae4ea30a8658626'
RUNTIME = '402aed7944cf73146ade54751bf4fea06c840144'
READING_FIX = '032d4685f630dfe6d009ef1903ea9a479798732f'
UPDATED = {'App/Views/SessionView.swift', 'App/Views/TextControls.swift', 'Tests/JPLearnUITests/SmallScreenTests.swift'}
TABLET = 'aa17f135839b7947275d070c6bd90ec9927d614b'
READING_FEEDBACK = '2bdd2d82f0bbeb0778f4653254112cc6e7e589d1'
FOLDER_SYNC = '0c3f08329fe3511d899576bf4e7e06d0071d43e3'
FOLDER_SYNC_FILES = {
    'App/Services/AppModel.swift', 'App/Services/FolderExchange.swift',
    'App/Views/SettingsView.swift', 'Tests/JPLearnAppTests/PersistenceTests.swift',
}
TABLET_FILES = {
    'project.yml', 'App/Views/SessionView.swift', 'App/Views/StudyStyle.swift',
    'App/Views/CourseViews.swift', 'App/Views/StatisticsView.swift', 'App/Views/LibraryView.swift',
    'App/Views/StudyWindowLayout.swift', 'Tests/JPLearnAppTests/StudyWindowLayoutTests.swift',
    'Tests/JPLearnUITests/TabletLayoutTests.swift',
}
VERSION = b'MARKETING_VERSION = 0.23.0\nCURRENT_PROJECT_VERSION = 43\n'


@lru_cache(maxsize=None)
def original(commit, path):
    return subprocess.check_output(['git', 'show', commit + ':' + path], cwd=ROOT)


def release_source(path):
    if path == 'Version.xcconfig':
        return VERSION
    if path == 'App/Views/SessionView.swift':
        return original(READING_FEEDBACK, path)
    if path in FOLDER_SYNC_FILES:
        return original(FOLDER_SYNC, path)
    if path in TABLET_FILES:
        return original(TABLET, path)
    return original(READING_FIX if path in UPDATED else RUNTIME, path)


def course_source(path):
    """Verify the live file before returning the historical course checkpoint."""
    expected = release_source(path)
    assert (ROOT / path).read_bytes() == expected, ('Release runtime changed', path)
    return original(COURSE, path)


def check_runtime():
    paths = subprocess.check_output(['git', 'ls-tree', '-r', '--name-only', TABLET,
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
        assert (ROOT / path).read_bytes() == release_source(path), ('Hotfix parity changed', path)
    course_source('Version.xcconfig')
    return len(swift)
