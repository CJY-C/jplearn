#!/usr/bin/env python3
"""Stamp the archived app and validate a versioned IPA against the checkout."""
import argparse
import hashlib
import json
from pathlib import Path
import plistlib
import re
import shutil
import zipfile

ROOT = Path(__file__).resolve().parents[1]
COURSE = ROOT / 'Sources/LearningCore/Resources/foundation.json'


def digest(data):
    return hashlib.sha256(data).hexdigest()


def version_settings(config):
    values = {}
    for key in ['MARKETING_VERSION', 'CURRENT_PROJECT_VERSION']:
        matches = re.findall(r'^' + key + r'\s*=\s*(\S+)\s*$', config, re.M)
        if len(matches) != 1:
            raise ValueError('Version.xcconfig must contain exactly one ' + key)
        values[key] = matches[0]
    if not re.fullmatch(r'\d+\.\d+\.\d+', values['MARKETING_VERSION']) or not re.fullmatch(r'\d+', values['CURRENT_PROJECT_VERSION']):
        raise ValueError('Invalid app version or build number')
    return values['MARKETING_VERSION'], values['CURRENT_PROJECT_VERSION']


def validate_info(info, course, commit, version, build):
    if not re.fullmatch(r'[a-f0-9]{40}', commit):
        raise ValueError('Expected an exact source commit')
    expected = dict(CFBundleIdentifier='dev.jplearn.reader', CFBundleShortVersionString=version,
                    CFBundleVersion=build, MinimumOSVersion='15.5', JPLearnBuildCommit=commit,
                    JPLearnCourseSHA256=digest(course))
    for key, value in expected.items():
        if info.get(key) != value:
            raise ValueError(f'IPA/app {key} differs from expected build: {info.get(key)!r} / {value!r}')
    return json.loads(course)['version']


def stamp(app, commit, run_id, config, course):
    if not re.fullmatch(r'[a-f0-9]{40}', commit) or not re.fullmatch(r'\d+|local', run_id):
        raise ValueError('Invalid build provenance')
    resources = list(app.rglob('foundation.json'))
    if len(resources) != 1 or resources[0].read_bytes() != course:
        raise ValueError('Archived course differs from tested checkout')
    path = app / 'Info.plist'
    info = plistlib.loads(path.read_bytes())
    version, build = version_settings(config)
    info.update(JPLearnBuildCommit=commit, JPLearnBuildRunID=run_id, JPLearnCourseSHA256=digest(course))
    validate_info(info, course, commit, version, build)
    path.write_bytes(plistlib.dumps(info, fmt=plistlib.FMT_BINARY, sort_keys=False))
    return info


def inspect_ipa(ipa, commit, config, course):
    version, build = version_settings(config)
    with zipfile.ZipFile(ipa) as archive:
        names = archive.namelist()
        if len(names) != len(set(names)):
            raise ValueError('IPA contains duplicate archive entries')
        plists = [n for n in names if re.fullmatch(r'Payload/[^/]+\.app/Info\.plist', n)]
        if len(plists) != 1:
            raise ValueError('IPA must contain exactly one application')
        info = plistlib.loads(archive.read(plists[0]))
        base = plists[0].removesuffix('Info.plist')
        resources = [n for n in names if n.startswith(base) and n.endswith('/foundation.json')]
        if len(resources) != 1 or archive.read(resources[0]) != course:
            raise ValueError('IPA course differs from tested checkout')
        executable = info.get('CFBundleExecutable', '')
        if not executable or '/' in executable or base + executable not in names:
            raise ValueError('IPA main executable missing')
        course_version = validate_info(info, course, commit, version, build)
    return dict(bundleID=info['CFBundleIdentifier'], version=version, build=build, minimumIOS='15.5',
                sourceCommit=commit, contentVersion=course_version, courseSHA256=digest(course))


def prepare(ipa, output, commit, config, course):
    app = inspect_ipa(ipa, commit, config, course)
    filename = f'JPLearn-{app["version"]}-build{app["build"]}.ipa'
    data = ipa.read_bytes()
    output.mkdir(parents=True, exist_ok=True)
    target = output / filename
    if target.exists() and target.read_bytes() != data:
        raise ValueError('A different IPA already uses this versioned filename; preserve it and bump the version')
    if target.resolve() != ipa.resolve() and not target.exists():
        shutil.copyfile(ipa, target)
    manifest = dict(format='dev.jplearn.release', schemaVersion=1, app=app,
                    artifact=dict(filename=filename, bytes=len(data), sha256=digest(data)))
    path = output / 'release-manifest.json'
    payload = json.dumps(manifest, ensure_ascii=False, indent=2) + '\n'
    if path.exists() and path.read_text() != payload:
        raise ValueError('Existing release manifest differs; it was preserved')
    path.write_text(payload)
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    package = commands.add_parser('prepare')
    package.add_argument('--ipa', type=Path, required=True)
    package.add_argument('--output', type=Path, required=True)
    archive = commands.add_parser('stamp')
    archive.add_argument('--app', type=Path, required=True)
    archive.add_argument('--run-id', default='local')
    for command in [package, archive]:
        command.add_argument('--commit', required=True)
    args = parser.parse_args()
    config, course = (ROOT / 'Version.xcconfig').read_text(), COURSE.read_bytes()
    if args.command == 'stamp':
        stamp(args.app, args.commit, args.run_id, config, course)
        print('Archived app provenance and exact course verified')
    else:
        print(json.dumps(prepare(args.ipa, args.output, args.commit, config, course), ensure_ascii=False))


if __name__ == '__main__':
    main()
