#!/usr/bin/env python3
"""Fail packaging if the built app loses its legacy deployment target/resources."""
import os
import subprocess
import plistlib
import re
import sys
from pathlib import Path

app = Path(sys.argv[1])
with (app / "Info.plist").open("rb") as handle:
    info = plistlib.load(handle)
assert info["MinimumOSVersion"] == "15.5", info.get("MinimumOSVersion")
assert info["CFBundleIdentifier"] == "dev.jplearn.reader"
version_settings = dict(re.findall(r"^(MARKETING_VERSION|CURRENT_PROJECT_VERSION)\s*=\s*(\S+)\s*$",
                                  Path("Version.xcconfig").read_text(), re.MULTILINE))
assert info["CFBundleShortVersionString"] == version_settings["MARKETING_VERSION"], info.get("CFBundleShortVersionString")
assert info["CFBundleVersion"] == version_settings["CURRENT_PROJECT_VERSION"], info.get("CFBundleVersion")
assert (app / info["CFBundleExecutable"]).is_file(), "Missing executable"
assert list(app.rglob("foundation.json")), "Course resource missing"
assert list(app.rglob("ThirdPartyNotices.txt")), "Third-party license notice missing"
from build_release import COURSE, ROOT, validate_info, version_settings
commit = os.environ.get('GITHUB_SHA') or subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip()
version, build = version_settings((ROOT / 'Version.xcconfig').read_text())
validate_info(info, COURSE.read_bytes(), commit, version, build)
print("Archive: iOS 15.5 target, executable, source commit and exact course verified.")
