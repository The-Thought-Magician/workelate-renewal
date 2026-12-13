"""Print one JSON answer per question: python3 run.py FOLDER [--baseline] [--cache DIR]."""
import argparse
import json
import sys
from pathlib import Path

from renewal.engine import run


def main() -> None:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('folder', type=Path, help='folder with questions.jsonl and the tables')
    cli.add_argument('--baseline', action='store_true', help='scan full tables per question, no index')
    cli.add_argument('--cache', type=Path, help='folder for per-partition hashes and answers')
    args = cli.parse_args()
    if args.baseline and args.cache:
        cli.error('--baseline and --cache cannot be combined')
    try:
        answers, stats = run(args.folder, args.baseline, args.cache)
    except (OSError, ValueError, KeyError) as error:
        sys.exit('run.py: ' + repr(error))
    for result in answers:
        print(json.dumps(result, allow_nan=False))
    print('partitions recomputed %d / %d, %.2fs, duplicates dropped %d (differing %d)' % (
        stats.recomputed, stats.total, stats.seconds, stats.duplicates, stats.conflicts), file=sys.stderr)


if __name__ == '__main__':
    main()
