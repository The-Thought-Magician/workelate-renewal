"""Print one JSON answer per question: python3 run.py FOLDER [--baseline] [--cache DIR]."""
import sys

from renewal.engine import stream

USAGE = 'usage: run.py FOLDER [--baseline] [--cache DIR]\n  FOLDER    folder with questions.jsonl and the tables\n  --baseline  scan full tables per question, no index\n  --cache DIR  folder for per-partition hashes and answers'


def parse(argv: list) -> tuple:
    folder = cache = None
    baseline = False
    items = iter(argv)
    for item in items:
        if item in ('-h', '--help'):
            print(USAGE)
            sys.exit(0)
        elif item == '--baseline':
            baseline = True
        elif item == '--cache':
            cache = next(items, None)
        elif folder is None and not item.startswith('--'):
            folder = item
        else:
            sys.exit(USAGE + '\nrun.py: unexpected argument ' + item)
    if folder is None or (cache is None and '--cache' in argv):
        sys.exit(USAGE)
    if baseline and cache:
        sys.exit('run.py: --baseline and --cache cannot be combined')
    return folder, baseline, cache


def main() -> None:
    folder, baseline, cache = parse(sys.argv[1:])
    try:
        stats = stream(folder, print, baseline, cache)
    except (OSError, ValueError, KeyError) as error:
        sys.exit('run.py: ' + repr(error))
    print('partitions recomputed %d / %d, %.2fs, duplicates dropped %d (differing %d)' % (
        stats.recomputed, stats.total, stats.seconds, stats.duplicates, stats.conflicts), file=sys.stderr)


if __name__ == '__main__':
    main()
