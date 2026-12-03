#!/usr/bin/env python3
"""Check that the ordered simulator runs actually execute every native test."""
import argparse
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
PREFLIGHT = {
    'testCourseExamplesAndReadingPreviewShareTheSameAnnotationChoice',
    'testLibraryWordAndExamplesShareOneDefaultOffAnnotationSwitch',
    'testManualAnnotationsResetBetweenWordAndSentenceQuestions',
    'testManualAnnotationsResetForTheNextQuestionOfTheSameReading',
}
UI_CASE = re.compile(r"Test Case '-\[JPLearnUITests\.SmallScreenTests (test\w+)\]' passed")
APP_CASE = re.compile(r"Test Case '-\[(JPLearnAppTests\.\w+) (test\w+)\]' passed")
FAILED_CASE = re.compile(r"Test Case '-\[[^\n]+\]' failed")
METHOD = re.compile(r'\bfunc\s+(test\w+)\s*\(')


def expected_ui():
    return set(METHOD.findall((ROOT / 'Tests/JPLearnUITests/SmallScreenTests.swift').read_text()))


def verify_preflight(log):
    assert PREFLIGHT <= expected_ui(), 'A required annotation regression is missing from the suite'
    assert not FAILED_CASE.search(log), 'Annotation preflight contains a failed test'
    assert set(UI_CASE.findall(log)) == PREFLIGHT, 'Annotation preflight did not pass every required regression'
    return dict(annotationPreflightPassed=len(PREFLIGHT))


def verify_complete(preflight, remaining):
    result = verify_preflight(preflight)
    assert not FAILED_CASE.search(remaining), 'Remaining native run contains a failed test'
    passed_ui = set(UI_CASE.findall(remaining))
    assert passed_ui == expected_ui() - PREFLIGHT, 'Remaining run did not pass every other SE3 test'
    expected_app = sum(len(METHOD.findall(path.read_text())) for path in (ROOT / 'Tests/JPLearnAppTests').glob('*.swift'))
    passed_app = set(APP_CASE.findall(remaining))
    assert len(passed_app) == expected_app > 0, 'The application integration tests were not all executed'
    result.update(remainingSE3Passed=len(passed_ui), totalDistinctSE3Passed=len(passed_ui | PREFLIGHT),
                  appIntegrationPassed=len(passed_app), nativeComplete=True)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('phase', choices=['preflight', 'complete'])
    parser.add_argument('preflight_log', type=Path)
    parser.add_argument('remaining_log', type=Path, nargs='?')
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    if args.phase == 'complete':
        assert args.remaining_log is not None, 'The remaining-run log is required'
        result = verify_complete(args.preflight_log.read_text(), args.remaining_log.read_text())
    else:
        result = verify_preflight(args.preflight_log.read_text())
    payload = json.dumps(result, indent=2) + '\n'
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(payload)
    print(payload, end='')


if __name__ == '__main__':
    main()
