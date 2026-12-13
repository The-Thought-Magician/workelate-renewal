"""Fill the submission table on this machine: python3 bench.py [--runs 5] [--sizes 1000 10000]."""
import argparse
import contextlib
import json
import os
import platform
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
from typing import Iterator, List, Tuple

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)

from renewal.live import answers_of, apply_event, open_state  # noqa: E402

DATA = os.path.join(ROOT, 'challenge', 'data')
SCORE = re.compile(r'Correct groups \d+/\d+ \| ([\d.]+)/20')


LAUNCHER = """
import os, resource, sys, time
quiet = [(os.POSIX_SPAWN_OPEN, fd, os.devnull, os.O_WRONLY, 0) for fd in (1, 2)]
started = time.perf_counter()
pid = os.posix_spawn(sys.executable, [sys.executable] + sys.argv[1:], os.environ, file_actions=quiet)
status = os.waitpid(pid, 0)[1]
print(time.perf_counter() - started, resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss, os.waitstatus_to_exitcode(status))
"""


def spawn(args: List[str]) -> Tuple[float, float]:
    """Wall seconds and peak RSS in MiB of one fresh child running python3 with args, output discarded.

    A small `python3 -S` launcher starts the child so the launcher's own RSS stays below the child's floor.
    """
    seconds, kib, code = subprocess.run([sys.executable, '-S', '-c', LAUNCHER] + args, capture_output=True, text=True,
                                        check=True).stdout.split()
    if int(code):
        sys.exit('child failed: ' + ' '.join(args))
    return float(seconds), int(kib) / 1024


def median_run(args: List[str], runs: int) -> Tuple[float, float]:
    samples = [spawn(args) for _ in range(runs)]
    return statistics.median(s for s, _ in samples), statistics.median(m for _, m in samples)


@contextlib.contextmanager
def scratch_copy(source: str, scratch: str) -> Iterator[str]:
    """A throwaway copy of a data folder (without its checker file) that is deleted on exit."""
    with tempfile.TemporaryDirectory(dir=scratch) as holder:
        folder = os.path.join(holder, 'data')
        shutil.copytree(source, folder, ignore=shutil.ignore_patterns('checks.jsonl'))
        yield folder


def edit_one_record(folder: str) -> dict:
    """Change the first sign-off's decision on disk; returns the new record."""
    path = os.path.join(folder, 'signoffs.jsonl')
    with open(path, encoding='utf-8') as source:
        lines = source.read().split('\n')
    record = json.loads(lines[0])
    record['decision'] = 'revised'
    lines[0] = json.dumps(record, separators=(',', ':'))
    with open(path, 'w', encoding='utf-8') as out:
        out.write('\n'.join(lines))
    return record


def cold_update(source: str, scratch: str, runs: int) -> float:
    """Median seconds of `run.py --cache` after one record changed, the cache filled from the unchanged folder."""
    samples = []
    for _ in range(runs):
        with scratch_copy(source, scratch) as folder:
            cache = folder + '-cache'
            spawn([os.path.join(ROOT, 'run.py'), folder, '--cache', cache])
            edit_one_record(folder)
            samples.append(spawn([os.path.join(ROOT, 'run.py'), folder, '--cache', cache])[0])
    return statistics.median(samples)


def rerun_update(source: str, scratch: str, runs: int) -> float:
    """Median seconds of a full `run.py --baseline` on the folder after one record changed."""
    with scratch_copy(source, scratch) as folder:
        edit_one_record(folder)
        return statistics.median(spawn([os.path.join(ROOT, 'run.py'), folder, '--baseline'])[0] for _ in range(runs))


def warm_update(source: str, scratch: str, runs: int) -> float:
    """Median seconds of apply_event for one changed record on a loaded state whose partition is cached."""
    samples = []
    for _ in range(runs):
        with scratch_copy(source, scratch) as folder:
            with open(os.path.join(folder, 'signoffs.jsonl'), encoding='utf-8') as signoffs:
                record = json.loads(signoffs.readline())
            record['decision'] = 'revised'
            state = open_state(folder)
            answers_of(state, (record['org'], record['room']))
            started = time.perf_counter()
            apply_event(state, 'signoffs', record)
            samples.append(time.perf_counter() - started)
            state.close()
    return statistics.median(samples)


def checker_points(size: str, flags: List[str], scratch: str) -> str:
    out = os.path.join(scratch, 'answers.jsonl')
    with open(out, 'w', encoding='utf-8') as sink:
        subprocess.run([sys.executable, os.path.join(ROOT, 'run.py'), os.path.join(DATA, size, 'renewal')] + flags,
                       stdout=sink, stderr=subprocess.DEVNULL, check=True)
    graded = subprocess.run([sys.executable, os.path.join(ROOT, 'challenge', 'check.py'), 'renewal', size, out],
                            capture_output=True, text=True).stdout
    return SCORE.search(graded).group(1) + '/20'


def machine() -> List[str]:
    cpu = next((line.split(':', 1)[1].strip() for line in open('/proc/cpuinfo') if line.startswith('model name')), platform.processor())
    ram = next(int(line.split()[1]) for line in open('/proc/meminfo') if line.startswith('MemTotal'))
    return ['CPU: %s' % cpu, 'Cores: %d' % os.cpu_count(), 'RAM: %.1f GiB' % (ram / 1048576),
            'OS: %s' % platform.platform(), 'Python: %s' % platform.python_version()]


def main() -> None:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--runs', type=int, default=5, help='runs per timing, the median is reported')
    cli.add_argument('--sizes', nargs='+', default=['1000', '10000'])
    args = cli.parse_args()
    rows = []
    os.makedirs(os.path.join(ROOT, 'scratch'), exist_ok=True)
    with tempfile.TemporaryDirectory(dir=os.path.join(ROOT, 'scratch')) as scratch:
        for size in args.sizes:
            source = os.path.join(DATA, size, 'renewal')
            for approach, flags in (('Baseline', ['--baseline']), ('Entry', [])):
                seconds, mib = median_run([os.path.join(ROOT, 'run.py'), source] + flags, args.runs)
                if approach == 'Baseline':
                    update = '%.2f s (full re-run)' % rerun_update(source, scratch, args.runs)
                else:
                    update = '%.2f s cold, %.4f s warm' % (cold_update(source, scratch, args.runs), warm_update(source, scratch, args.runs))
                rows.append('| {:,} | {} | {:.2f} | {:.1f} | {} | {} |'.format(
                    int(size), approach, seconds, mib, update, checker_points(size, flags, scratch)))
    print('| People | Approach | Total seconds | Peak memory in MiB | Time after one update | Checker points |')
    print('| ---: | --- | ---: | ---: | --- | ---: |')
    print('\n'.join(rows))
    print('\nMachine: ' + '; '.join(machine()))
    print('\nMethod:')
    print('- Total seconds: wall clock of `python3 run.py FOLDER [--baseline]` in a fresh child (started with posix_spawn, output to /dev/null), median of %d runs.' % args.runs)
    print('- Peak memory: `resource.getrusage(RUSAGE_CHILDREN).ru_maxrss` read by a fresh `python3 -S` launcher that started only that child (KiB on Linux, shown in MiB), median of %d runs.' % args.runs)
    print('- Baseline after one update: no cache exists, so a full `--baseline` re-run on a copy with one sign-off changed.')
    print('- Entry cold: copy the folder, fill `--cache DIR`, change one sign-off, then time `run.py --cache DIR` (one partition recomputed).')
    print('- Entry warm: in-process `renewal.live.apply_event` with the same changed sign-off, state loaded and its partition cached, no process start.')
    print('- Checker points: `challenge/check.py renewal SIZE` on that approach\'s output.')


if __name__ == '__main__':
    main()
