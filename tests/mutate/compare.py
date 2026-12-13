"""Compare solver answers on source data with answers on mutated data."""
import json
import re
import sys
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

GROUPS = ("agreement", "price", "approval", "followup", "next")
IST = timezone(timedelta(hours=5, minutes=30))
STAMP = re.compile(
    r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?(?:Z|[+-]\d{2}:\d{2})"
)


def load_answers(path: str) -> Dict[str, Dict[str, Any]]:
    answers: Dict[str, Dict[str, Any]] = {}
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            if line.strip():
                row = json.loads(line)
                answers[row["q"]] = row
    return answers


def apply_map(value: Any, mapping: Dict[str, str]) -> Any:
    """Replace every string that equals a map key, at any depth."""
    if isinstance(value, str):
        return mapping.get(value, value)
    if isinstance(value, list):
        return [apply_map(v, mapping) for v in value]
    if isinstance(value, dict):
        return {k: apply_map(v, mapping) for k, v in value.items()}
    return value


def to_ist(stamp: str) -> str:
    moment = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    return moment.astimezone(IST).strftime("%Y-%m-%dT%H:%M+05:30")


def normalise(value: Any, key: Optional[str] = None) -> Any:
    """Put times in +05:30 minute form and riders in sorted order."""
    if isinstance(value, str):
        return to_ist(value) if STAMP.fullmatch(value) else value
    if isinstance(value, dict):
        return {k: normalise(v, k) for k, v in value.items()}
    if isinstance(value, list):
        items = [normalise(v) for v in value]
        if key == "riders":
            items.sort(key=lambda v: json.dumps(v, sort_keys=True))
        return items
    return value


def compare(
    source: Dict[str, Dict[str, Any]],
    mutated: Dict[str, Dict[str, Any]],
    mapping: Dict[str, str],
) -> Tuple[Dict[str, List[str]], List[str], List[str]]:
    """Return failed groups per question, missing questions, unexpected questions."""
    failed: Dict[str, List[str]] = {}
    expected_ids = {}
    for q, row in source.items():
        new_q = mapping.get(q, q)
        expected_ids[new_q] = q
        got = mutated.get(new_q)
        bad = []
        for group in GROUPS:
            want = normalise(apply_map(row.get(group), mapping))
            have = normalise(got.get(group)) if got is not None else "<missing question>"
            if want != have:
                bad.append(group)
        failed[q] = bad
    missing = [q for q, bad in failed.items() if mutated.get(mapping.get(q, q)) is None]
    unexpected = sorted(q for q in mutated if q not in expected_ids)
    return failed, missing, unexpected


def report(
    source: Dict[str, Dict[str, Any]],
    failed: Dict[str, List[str]],
    missing: List[str],
    unexpected: List[str],
) -> bool:
    for q in source:
        status = "ok" if not failed[q] else "FAIL " + ",".join(failed[q])
        print("%s  %s" % (q, status))
    for q in unexpected:
        print("%s  UNEXPECTED question in mutated answers" % q)
    total = len(source)
    for group in GROUPS:
        bad = sum(1 for g in failed.values() if group in g)
        print("group %-9s %d/%d match" % (group, total - bad, total))
    print("missing %d, unexpected %d" % (len(missing), len(unexpected)))
    return not any(failed.values()) and not unexpected


def main(argv: Optional[List[str]] = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 3:
        print("usage: compare.py <source_answers.jsonl> <mutated_answers.jsonl> <relation.json>", file=sys.stderr)
        return 2
    try:
        source = load_answers(args[0])
        mutated = load_answers(args[1])
        with open(args[2], encoding="utf-8") as fh:
            mapping = json.load(fh)["map"]
    except (OSError, ValueError, KeyError) as err:
        print("compare: %s" % err, file=sys.stderr)
        return 2
    failed, missing, unexpected = compare(source, mutated, mapping)
    return 0 if report(source, failed, missing, unexpected) else 1


if __name__ == "__main__":
    sys.exit(main())
