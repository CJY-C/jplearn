#!/usr/bin/env python3
"""Compatibility command for checking the time/results draft or registered trial."""
import argparse
import json
from pathlib import Path

from check_n2_time import check


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dictionary', type=Path)
    args = parser.parse_args()
    print(json.dumps(check(args.dictionary), ensure_ascii=False))
