import hashlib
import json
import plistlib
import zipfile
from pathlib import Path

COMMIT = 'a' * 40
CONFIG = 'MARKETING_VERSION = 1.2.3\nCURRENT_PROJECT_VERSION = 45\n'
COURSE = b'{"version":"course-fixture","items":[]}'


def make_ipa(path, **changes):
    info = dict(CFBundleIdentifier='dev.jplearn.reader', CFBundleShortVersionString='1.2.3', CFBundleVersion='45',
                MinimumOSVersion='15.5', CFBundleExecutable='JPLearn', JPLearnBuildCommit=COMMIT,
                JPLearnCourseSHA256=hashlib.sha256(COURSE).hexdigest())
    info.update(changes)
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, 'w') as archive:
        archive.writestr('Payload/JPLearn.app/Info.plist', plistlib.dumps(info))
        archive.writestr('Payload/JPLearn.app/JPLearn', b'Unexecuted package fixture, not an iOS binary')
        archive.writestr('Payload/JPLearn.app/LearningCore.resources/foundation.json', COURSE)
    return info
