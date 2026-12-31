from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts'))
import release_runtime as release


class ReleaseRuntimeTests(unittest.TestCase):
    def test_release_includes_stable_backup_layout_and_annotation_sources(self):
        self.assertGreater(release.check_runtime(), 0)
        self.assertEqual(release.course_source('Version.xcconfig'),
                         b'MARKETING_VERSION = 0.22.0\nCURRENT_PROJECT_VERSION = 37\n')
        self.assertEqual(release.VERSION, b'MARKETING_VERSION = 0.23.1\nCURRENT_PROJECT_VERSION = 44\n')

    def test_reading_fix_preserves_the_other_runtime_sources(self):
        for path in release.UPDATED:
            before = release.original(release.RUNTIME, path)
            with self.subTest(path=path), patch.object(Path, 'read_bytes', return_value=before):
                with self.assertRaisesRegex(AssertionError, 'Release runtime changed'):
                    release.course_source(path)

    def test_tablet_sources_and_project_are_checked_before_projecting_course_history(self):
        project = release.release_source('project.yml')
        self.assertIn(b'UISupportedInterfaceOrientations~ipad:', project)
        self.assertIn(b'UIInterfaceOrientationPortraitUpsideDown', project)
        self.assertIn(b'TARGETED_DEVICE_FAMILY: "1,2"', project)
        for path in ['project.yml', 'App/Views/SessionView.swift', 'App/Views/StudyStyle.swift']:
            old = release.original(release.READING_FIX, path)
            with self.subTest(path=path), patch.object(Path, 'read_bytes', return_value=old):
                with self.assertRaisesRegex(AssertionError, 'Release runtime changed'):
                    release.course_source(path)

    def test_tablet_layout_without_question_visibility_or_answer_update_is_rejected(self):
        path = 'App/Views/SessionView.swift'
        for before in (release.TABLET, 'bd2be4d6e759586d569393bde1596c14801e1cd2'):
            with self.subTest(before=before), patch.object(Path, 'read_bytes', return_value=release.original(before, path)):
                with self.assertRaisesRegex(AssertionError, 'Release runtime changed'):
                    release.course_source(path)

    def test_sync_grant_and_publication_changes_are_checked_before_projecting_history(self):
        for path in release.FOLDER_SYNC_FILES:
            previous = release.original(release.READING_FEEDBACK, path)
            with self.subTest(path=path), patch.object(Path, 'read_bytes', return_value=previous):
                with self.assertRaisesRegex(AssertionError, 'Release runtime changed'):
                    release.course_source(path)

    def test_old_build_or_missing_hotfix_cannot_pass_as_course_checkpoint(self):
        for path in ('Version.xcconfig', 'App/Views/SessionView.swift',
                     'Sources/LearningCore/QuestionAnnotations.swift'):
            with self.subTest(path=path), patch.object(
                    Path, 'read_bytes', return_value=release.original(release.COURSE, path)):
                with self.assertRaisesRegex(AssertionError, 'Release runtime changed'):
                    release.course_source(path)
