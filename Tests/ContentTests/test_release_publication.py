import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from release_fixtures import COMMIT, CONFIG, COURSE, make_ipa

ROOT = Path(__file__).resolve().parents[2]


class ReleasePublicationTests(unittest.TestCase):
    def publish(self, state='new', ref='refs/tags/v1.2.3'):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory); binary = folder / 'bin'; binary.mkdir()
            (binary / 'python3').symlink_to(sys.executable)
            fake = binary / 'gh'
            fake.write_text('#!' + sys.executable + '\n' + '''import hashlib,json,os,sys
from pathlib import Path
args=sys.argv[1:];state=os.environ['TEST_RELEASE_STATE']
if args[:2]==['release','create']:
 Path(os.environ['TEST_RELEASE_ARGS']).write_text(json.dumps(args));sys.exit(0)
if args[0]!='api':sys.exit(2)
if '--method' in args:
 if state=='tag_race':print('gh: Reference already exists (HTTP 422)',file=sys.stderr);sys.exit(1)
 print('{}');sys.exit(0)
if state=='network':print('gh: connection failed',file=sys.stderr);sys.exit(1)
if '/releases/tags/' in args[1]:
 if state.startswith('existing'):
  assets=[dict(name=p.name,digest='sha256:'+hashlib.sha256(p.read_bytes()).hexdigest()) for p in Path('build/release').iterdir() if p.name!='JPLearn.ipa']
  if state=='existing_asset':assets[0]['digest']='sha256:wrong'
  print(json.dumps(dict(target_commitish=('b'*40 if state=='existing_commit' else 'a'*40),assets=assets)));sys.exit(0)
if '/git/ref/tags/' in args[1] and (state=='tag_conflict' or state.startswith('existing')):
 print(json.dumps(dict(object=dict(type='commit',sha=('b'*40 if state in ['tag_conflict','existing_tag'] else 'a'*40)))));sys.exit(0)
print('gh: Not Found (HTTP 404)',file=sys.stderr);sys.exit(1)
''')
            fake.chmod(0o755)
            (folder / 'scripts').mkdir()
            for name in ['publish_release.py', 'build_release.py', 'release_notes.py']:
                shutil.copyfile(ROOT / 'scripts' / name, folder / 'scripts' / name)
            course = folder / 'Sources/LearningCore/Resources/foundation.json'; course.parent.mkdir(parents=True)
            course.write_bytes(COURSE)
            (folder / 'Version.xcconfig').write_text(CONFIG)
            (folder / 'CHANGELOG.md').write_text('# Changes\n\n## 1.2.3\n\n- Fixed updates.\n')
            artifact = folder / 'build/release/JPLearn.ipa'; make_ipa(artifact)
            original = artifact.read_bytes(); log = folder / 'create-args.json'
            env = dict(os.environ, PATH=str(binary)+os.pathsep+os.environ.get('PATH',''), GH_REPO='example/jplearn-tests',
                       APP_VERSION='1.2.3', RELEASE_COMMIT=COMMIT, RELEASE_REF=ref, TEST_RELEASE_STATE=state, TEST_RELEASE_ARGS=str(log))
            result = subprocess.run(['bash', str(ROOT / 'scripts/publish_release.sh')], cwd=folder, env=env,
                                    text=True, capture_output=True)
            self.assertEqual(artifact.read_bytes(), original)
            return result, json.loads(log.read_text()) if log.exists() else None

    def test_existing_exact_build_is_kept_without_replacing_assets(self):
        result,args=self.publish('existing_same')
        self.assertEqual(result.returncode,0,result.stderr);self.assertIsNone(args)
        self.assertIn('keeping its original assets',result.stdout)

    def test_new_release_uses_tested_commit_versioned_ipa_and_manifest(self):
        result,args=self.publish()
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertEqual(args[:3],['release','create','v1.2.3'])
        self.assertEqual(Path(args[3]).name,'JPLearn-1.2.3-build45.ipa')
        self.assertEqual(Path(args[4]).name,'release-manifest.json')
        self.assertEqual(args[args.index('--target')+1],COMMIT)
        self.assertIn('--notes-file',args)

    def test_mismatched_tag_cannot_publish_a_different_version(self):
        result,args=self.publish(ref='refs/tags/v9.9.9')
        self.assertNotEqual(result.returncode,0);self.assertIsNone(args)
        self.assertIn('Tag does not match app version',result.stderr)

    def test_another_commit_cannot_silently_reuse_an_existing_release(self):
        result,args=self.publish('existing_commit')
        self.assertNotEqual(result.returncode,0);self.assertIsNone(args)
        self.assertIn('another commit',result.stderr)

    def test_existing_assets_must_match_the_actual_new_build(self):
        result,args=self.publish('existing_asset')
        self.assertNotEqual(result.returncode,0);self.assertIsNone(args)
        self.assertIn('original assets preserved',result.stderr)

    def test_existing_tag_on_another_commit_is_not_reused(self):
        result,args=self.publish('tag_conflict')
        self.assertNotEqual(result.returncode,0);self.assertIsNone(args)
        self.assertIn('tag points to another commit',result.stderr)

    def test_existing_release_with_a_moved_tag_is_rejected(self):
        result,args=self.publish('existing_tag')
        self.assertNotEqual(result.returncode,0);self.assertIsNone(args)
        self.assertIn('tag points to another commit',result.stderr)

    def test_racing_tag_creation_cannot_publish_from_a_different_commit(self):
        result,args=self.publish('tag_race')
        self.assertNotEqual(result.returncode,0);self.assertIsNone(args)

    def test_network_lookup_failure_does_not_pretend_a_release_is_missing(self):
        result,args=self.publish('network')
        self.assertNotEqual(result.returncode,0);self.assertIsNone(args)
        self.assertIn('lookup failed',result.stderr)
