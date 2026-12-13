"""Print one JSON answer per question: python3 run.py FOLDER [--baseline] [--cache DIR] [--agent [--replies PATH] | --agent-count]."""
import sys

from renewal.engine import stream

USAGE = ('usage: run.py FOLDER [--baseline] [--cache DIR] [--agent [--replies PATH] | --agent-count]\n  FOLDER    folder with questions.jsonl and the tables\n'
         '  --baseline  scan full tables per question, no index\n  --cache DIR  folder for per-partition hashes and answers\n'
         '  --agent  send every question through a model loop; the printed answers stay the same\n'
         '  --replies PATH  where --agent writes the replies (default out/agent-replies.jsonl)\n'
         '  --agent-count  print the projected agent cost and call nothing but countTokens')
REPLIES = 'out/agent-replies.jsonl'


def parse(argv: list) -> tuple:
    folder = cache = replies = None
    baseline = agent = count = False
    items = iter(argv)
    for item in items:
        if item in ('-h', '--help'):
            print(USAGE)
            sys.exit(0)
        elif item == '--baseline':
            baseline = True
        elif item == '--cache':
            cache = next(items, None)
        elif item == '--agent':
            agent = True
        elif item == '--agent-count':
            count = True
        elif item == '--replies':
            replies = next(items, None)
        elif folder is None and not item.startswith('--'):
            folder = item
        else:
            sys.exit(USAGE + '\nrun.py: unexpected argument ' + item)
    if folder is None or (cache is None and '--cache' in argv) or (replies is None and '--replies' in argv):
        sys.exit(USAGE)
    if (agent or count) and (baseline or cache):
        sys.exit('run.py: --agent and --agent-count cannot be combined with --baseline or --cache')
    if agent and count:
        sys.exit('run.py: --agent and --agent-count cannot be combined')
    if replies and not agent:
        sys.exit('run.py: --replies needs --agent')
    if baseline and cache:
        sys.exit('run.py: --baseline and --cache cannot be combined')
    return folder, baseline, cache, agent, count, replies or REPLIES


def run_agent_mode(folder: str, count: bool, replies: str) -> None:
    import urllib.error

    from renewal import agent
    from renewal.llm import LLMError
    try:
        if count:
            return agent.count_agent(folder, print)
        summary = agent.run_agent(folder, print, replies)
    except (OSError, ValueError, KeyError, LLMError, urllib.error.URLError) as error:
        sys.exit('run.py: ' + repr(error))
    print('agent: %d model calls, tool called for %d of %d questions, %d replies blocked, %d input and %d output tokens, cost $%.4f' % (
        summary.calls, summary.tool_calls, summary.total, summary.blocked, summary.tokens_in, summary.tokens_out, summary.usd), file=sys.stderr)


def main() -> None:
    folder, baseline, cache, agent, count, replies = parse(sys.argv[1:])
    if agent or count:
        return run_agent_mode(folder, count, replies)
    try:
        stats = stream(folder, print, baseline, cache)
    except (OSError, ValueError, KeyError) as error:
        sys.exit('run.py: ' + repr(error))
    print('partitions recomputed %d / %d, %.2fs, duplicates dropped %d (differing %d)' % (
        stats.recomputed, stats.total, stats.seconds, stats.duplicates, stats.conflicts), file=sys.stderr)


if __name__ == '__main__':
    main()
