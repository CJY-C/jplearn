#!/usr/bin/env bash
set -euo pipefail
: "${GH_REPO:?GH_REPO is required}"
: "${APP_VERSION:?APP_VERSION is required}"
: "${RELEASE_COMMIT:?RELEASE_COMMIT is required}"
python3 scripts/publish_release.py
