#!/usr/bin/env python3
"""Publish a verified immutable build; never silently reuse another commit's release."""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys

from build_release import COURSE, ROOT, prepare


def github_json(path):
    result = subprocess.run(['gh', 'api', path], text=True, capture_output=True)
    if result.returncode:
        if re.search(r'\bHTTP 404\b', result.stderr):
            return None
        raise RuntimeError('GitHub lookup failed; release was not changed: ' + result.stderr.strip())
    return json.loads(result.stdout)


def publish():
    repo, version, commit = (os.environ[k] for k in ['GH_REPO', 'APP_VERSION', 'RELEASE_COMMIT'])
    if not re.fullmatch(r'\d+\.\d+\.\d+', version) or not re.fullmatch(r'[a-f0-9]{40}', commit):
        raise ValueError('Invalid release version or commit')
    tag, ref = 'v' + version, os.environ.get('RELEASE_REF', '')
    if ref.startswith('refs/tags/') and ref != 'refs/tags/' + tag:
        raise ValueError('Tag does not match app version: ' + ref + ' / ' + tag)
    folder = ROOT / 'build/release'
    candidates = list(folder.glob('JPLearn-*-build*.ipa'))
    if not candidates and (folder / 'JPLearn.ipa').exists():
        candidates = [folder / 'JPLearn.ipa']
    if len(candidates) != 1:
        raise ValueError('Expected one versioned IPA artifact')
    manifest = prepare(candidates[0], folder, commit, (ROOT / 'Version.xcconfig').read_text(), COURSE.read_bytes())
    if manifest['app']['version'] != version:
        raise ValueError('Workflow release version differs from the IPA')
    assets = [folder / manifest['artifact']['filename'], folder / 'release-manifest.json']
    notes = subprocess.check_output([sys.executable, str(ROOT / 'scripts/release_notes.py'), version], cwd=ROOT, text=True)
    notes_path = ROOT / 'build/release-notes.md'
    notes_path.write_text(notes)
    existing = github_json(f'repos/{repo}/releases/tags/{tag}')
    tagged = github_json(f'repos/{repo}/git/ref/tags/{tag}')
    if tagged:
        obj = tagged['object']
        for _ in range(5):
            if obj['type'] != 'tag':
                break
            record = github_json(f'repos/{repo}/git/tags/{obj["sha"]}')
            if not record:
                raise ValueError('Cannot verify the existing tag')
            obj = record['object']
        if obj['type'] != 'commit' or obj['sha'] != commit:
            raise ValueError('Existing tag points to another commit; tag and old IPA were preserved')
    if existing and not tagged:
        raise ValueError('Existing release tag cannot be verified; original assets preserved')
    if not tagged:
        subprocess.run(['gh', 'api', f'repos/{repo}/git/refs', '--method', 'POST',
                        '-f', 'ref=refs/tags/' + tag, '-f', 'sha=' + commit], check=True)
    if existing:
        if existing.get('target_commitish') != commit:
            raise ValueError('Release already belongs to another commit; preserve it and bump the version')
        remote = {a['name']: a for a in existing.get('assets', [])}
        for asset in assets:
            expected = 'sha256:' + hashlib.sha256(asset.read_bytes()).hexdigest()
            if remote.get(asset.name, {}).get('digest') != expected:
                raise ValueError('Existing release assets differ or cannot be verified; original assets preserved')
        print(f'Release {tag} already contains this exact build; keeping its original assets.')
        return
    subprocess.run(['gh', 'release', 'create', tag, *map(str, assets), '--repo', repo, '--target', commit,
                    '--verify-tag', '--title', '日语拾阶 ' + version, '--notes-file', str(notes_path), '--latest'], cwd=ROOT, check=True)


if __name__ == '__main__':
    try:
        publish()
    except (ValueError, RuntimeError, KeyError, subprocess.CalledProcessError) as error:
        print(str(error), file=sys.stderr)
        sys.exit(1)
