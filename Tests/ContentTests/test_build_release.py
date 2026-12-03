import hashlib
import json
from pathlib import Path
import plistlib
import sys
import tempfile
import unittest
import zipfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts'))
from build_release import inspect_ipa, prepare, stamp
from release_fixtures import COMMIT, CONFIG, COURSE, make_ipa


class BuildReleaseTests(unittest.TestCase):
    def test_versioned_filename_manifest_and_exact_source_course_are_derived_from_the_actual_ipa(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory); ipa = folder / 'JPLearn.ipa'; make_ipa(ipa)
            result = prepare(ipa, folder / 'out', COMMIT, CONFIG, COURSE)
            self.assertEqual(result['artifact']['filename'], 'JPLearn-1.2.3-build45.ipa')
            self.assertEqual(result['app']['sourceCommit'], COMMIT)
            self.assertEqual(result['app']['contentVersion'], 'course-fixture')
            target = folder / 'out' / result['artifact']['filename']
            self.assertEqual(target.read_bytes(), ipa.read_bytes())
            self.assertEqual(result['artifact']['sha256'], hashlib.sha256(ipa.read_bytes()).hexdigest())
            self.assertEqual(json.loads((folder / 'out/release-manifest.json').read_text()), result)
            self.assertEqual(prepare(target, target.parent, COMMIT, CONFIG, COURSE), result)

    def test_stale_version_build_source_or_bundle_cannot_be_labeled_as_the_new_release(self):
        for changes in [dict(CFBundleShortVersionString='1.2.2'), dict(CFBundleVersion='44'),
                        dict(JPLearnBuildCommit='b' * 40), dict(CFBundleIdentifier='dev.other.app'),
                        dict(JPLearnCourseSHA256='0' * 64), dict(MinimumOSVersion='16.0')]:
            with self.subTest(changes=changes), tempfile.TemporaryDirectory() as directory:
                ipa = Path(directory) / 'JPLearn.ipa'; make_ipa(ipa, **changes)
                with self.assertRaises(ValueError): inspect_ipa(ipa, COMMIT, CONFIG, COURSE)

    def test_changed_course_bytes_fail_even_if_the_embedded_hash_was_changed_to_match(self):
        with tempfile.TemporaryDirectory() as directory:
            ipa = Path(directory) / 'JPLearn.ipa'
            make_ipa(ipa)
            with self.assertRaises(ValueError): inspect_ipa(ipa, COMMIT, CONFIG, b'{"version":"other"}')

    def test_different_ipa_or_manifest_under_the_same_version_is_preserved(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory); ipa = folder / 'JPLearn.ipa'; make_ipa(ipa)
            out = folder / 'out'; out.mkdir(); target = out / 'JPLearn-1.2.3-build45.ipa'
            target.write_bytes(b'previous IPA')
            with self.assertRaises(ValueError): prepare(ipa, out, COMMIT, CONFIG, COURSE)
            self.assertEqual(target.read_bytes(), b'previous IPA')
            target.unlink(); (out / 'release-manifest.json').write_text('{"previous":true}')
            with self.assertRaises(ValueError): prepare(ipa, out, COMMIT, CONFIG, COURSE)
            self.assertEqual((out / 'release-manifest.json').read_text(), '{"previous":true}')

    def test_duplicate_zip_entries_or_multiple_payload_apps_are_rejected(self):
        for duplicate in [False, True]:
            with self.subTest(duplicate=duplicate), tempfile.TemporaryDirectory() as directory:
                ipa = Path(directory) / 'JPLearn.ipa'; info = make_ipa(ipa)
                with zipfile.ZipFile(ipa, 'a') as archive:
                    if duplicate:
                        import warnings
                        with warnings.catch_warnings():
                            warnings.simplefilter('ignore', UserWarning)
                            archive.writestr('Payload/JPLearn.app/Info.plist', plistlib.dumps(info))
                    else: archive.writestr('Payload/Other.app/Info.plist', plistlib.dumps(info))
                with self.assertRaises(ValueError): inspect_ipa(ipa, COMMIT, CONFIG, COURSE)

    def test_stamp_uses_exact_archived_course_and_does_not_overwrite_a_stale_app_identity(self):
        with tempfile.TemporaryDirectory() as directory:
            app = Path(directory) / 'JPLearn.app'; app.mkdir()
            info = dict(CFBundleIdentifier='dev.jplearn.reader', CFBundleShortVersionString='1.2.3',
                        CFBundleVersion='45', MinimumOSVersion='15.5')
            (app / 'Info.plist').write_bytes(plistlib.dumps(info))
            (app / 'foundation.json').write_bytes(COURSE)
            stamped = stamp(app, COMMIT, '123', CONFIG, COURSE)
            self.assertEqual(stamped['JPLearnBuildCommit'], COMMIT)
            self.assertEqual(stamped['JPLearnBuildRunID'], '123')
            before = (app / 'Info.plist').read_bytes()
            with self.assertRaises(ValueError): stamp(app, COMMIT, '123', CONFIG.replace('45', '46'), COURSE)
            self.assertEqual((app / 'Info.plist').read_bytes(), before)
            (app / 'foundation.json').write_bytes(b'other course')
            with self.assertRaises(ValueError): stamp(app, COMMIT, '123', CONFIG, COURSE)
