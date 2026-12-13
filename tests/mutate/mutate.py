"""Deterministic meaning-preserving mutator for solver test data."""
import argparse
import copy
import json
import os
import random
import re
import sys
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Pattern, Set

KINDS = ("shuffle", "offsets", "duplicate", "rename")
OFFSETS = ("+00:00", "+05:30", "-04:00", "+09:00")
SKIPPED_FILES = ("checks.jsonl",)
REF_FIELDS = frozenset(
    "id room task viewer writer by quote parent source origin owner to link "
    "files docket thread vp finance author lot".split()
)
ISO = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}[+-]\d{2}:\d{2}")
EMAIL = re.compile(r"[A-Za-z0-9._+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+")
SHAPE = re.compile(r"(?<![\w-])(?:x|room|file|m|lot)[0-9a-f]{12}(?:-[A-Za-z0-9]+)?(?![\w-])")
LOT_CUES = re.compile(
    r"(?:Schedule|HOLD) ((?=[A-Za-z0-9-]*\d)[A-Za-z0-9-]*[A-Za-z0-9])(?![\w-])"
)
PREFIXED = re.compile(r"^(x|room|file|m|lot)([0-9a-f]{6,})")
HEX = "0123456789abcdef"

Table = List[Dict[str, Any]]
Tables = Dict[str, Table]


def load_tables(src: str) -> Tables:
    """Read every JSONL table except the checker file."""
    tables: Tables = {}
    for name in sorted(os.listdir(src)):
        if not name.endswith(".jsonl") or name in SKIPPED_FILES:
            continue
        with open(os.path.join(src, name), encoding="utf-8") as fh:
            tables[name] = [json.loads(line) for line in fh if line.strip()]
    return tables


def write_tables(out: str, tables: Tables) -> None:
    os.makedirs(out, exist_ok=True)
    for name, rows in tables.items():
        with open(os.path.join(out, name), "w", encoding="utf-8") as fh:
            for row in rows:
                fh.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")


def shift_iso(stamp: str, offset: str) -> str:
    """Return the same instant written with the given offset."""
    moment = datetime.strptime(stamp, "%Y-%m-%dT%H:%M%z")
    sign = -1 if offset[0] == "-" else 1
    delta = timedelta(hours=int(offset[1:3]), minutes=int(offset[4:6])) * sign
    return moment.astimezone(timezone(delta)).strftime("%Y-%m-%dT%H:%M") + offset


def shuffle_kind(tables: Tables, seed: int) -> Tables:
    for name, rows in tables.items():
        random.Random("%s:shuffle:%s" % (seed, name)).shuffle(rows)
    return tables


def offsets_kind(tables: Tables, seed: int) -> Tables:
    for name, rows in tables.items():
        rng = random.Random("%s:offsets:%s" % (seed, name))
        for row in rows:
            offset = rng.choice(OFFSETS)
            for key, value in row.items():
                if isinstance(value, str) and ISO.fullmatch(value):
                    row[key] = shift_iso(value, offset)
            if name == "documents.jsonl" and isinstance(row.get("text"), str):
                row["text"] = ISO.sub(lambda m: shift_iso(m.group(0), offset), row["text"])
    return tables


def duplicate_kind(tables: Tables, seed: int) -> Tables:
    for name, rows in tables.items():
        if name == "questions.jsonl" or not rows:
            continue
        rng = random.Random("%s:duplicate:%s" % (seed, name))
        count = max(1, round(len(rows) * 0.1))
        picks = rng.sample(range(len(rows)), count)
        rows.extend(copy.deepcopy(rows[i]) for i in picks)
    return tables


def iter_strings(row: Dict[str, Any]):
    """Yield (field, string) for every string value, including list items."""
    for key, value in row.items():
        for item in value if isinstance(value, list) else [value]:
            if isinstance(item, str):
                yield key, item


def scramble_chars(text: str, rng: random.Random) -> str:
    out = []
    for ch in text:
        if ch.isdigit():
            out.append(rng.choice("0123456789"))
        elif ch.islower():
            out.append(rng.choice("abcdefghijklmnopqrstuvwxyz"))
        elif ch.isupper():
            out.append(rng.choice("ABCDEFGHIJKLMNOPQRSTUVWXYZ"))
        else:
            out.append(ch)
    return "".join(out)


def fresh(old: str, rng: random.Random, used: Set[str]) -> str:
    """Draw a random token shaped like old and not seen before."""
    while True:
        prefixed = PREFIXED.match(old)
        if prefixed:
            digits = "".join(rng.choice(HEX) for _ in prefixed.group(2))
            cand = prefixed.group(1) + digits + scramble_chars(old[prefixed.end():], rng)
        else:
            cand = scramble_chars(old, rng)
        if cand not in used:
            used.add(cand)
            return cand


def collect_tokens(tables: Tables):
    """Return id-like tokens, email addresses."""
    tokens: Set[str] = set()
    emails: Set[str] = set()
    for rows in tables.values():
        for row in rows:
            for key, text in iter_strings(row):
                if key in REF_FIELDS and "@" not in text:
                    tokens.add(text)
                tokens.update(SHAPE.findall(text))
                tokens.update(LOT_CUES.findall(text))
                emails.update(EMAIL.findall(text))
    return tokens, emails


def build_map(tables: Tables, seed: int) -> Dict[str, str]:
    """Old-to-new names for ids, lots, email locals, domains and addresses."""
    rng = random.Random("%s:rename" % seed)
    tokens, emails = collect_tokens(tables)
    used = set(tokens) | set(emails)
    mapping: Dict[str, str] = {}
    for token in sorted(tokens):
        mapping[token] = fresh(token, rng, used)
    locals_ = sorted({e.split("@")[0] for e in emails})
    domains = sorted({e.split("@")[1] for e in emails})
    used.update(locals_)
    used.update(domains)
    labels = sorted({lab for d in domains for lab in d.split(".")[:-1]})
    used.update(labels)
    new_label = {lab: fresh(lab, rng, used) for lab in labels}
    new_local = {loc: fresh(loc, rng, used) for loc in locals_}
    new_domain = {d: ".".join([new_label[x] for x in d.split(".")[:-1]] + [d.split(".")[-1]]) for d in domains}
    for loc in locals_:
        if any(ch.isdigit() for ch in loc):
            mapping.setdefault(loc, new_local[loc])
    for dom in domains:
        mapping.setdefault(dom, new_domain[dom])
    for email in sorted(emails):
        loc, dom = email.split("@")
        mapping[email] = new_local[loc] + "@" + new_domain[dom]
    return mapping


def alternation(keys: List[str]) -> str:
    return "|".join(re.escape(k) for k in sorted(keys, key=lambda k: (-len(k), k)))


def build_pattern(mapping: Dict[str, str]) -> Pattern[str]:
    emails = [k for k in mapping if EMAIL.fullmatch(k)]
    domains = sorted({e.split("@")[1] for e in emails})
    plain = [k for k in mapping if k not in emails and k not in domains]
    parts = [EMAIL.pattern]
    if domains:
        parts.append(r"(?<![\w.@-])(?:%s)(?![\w-])" % alternation(domains))
    if plain:
        parts.append(r"(?<![\w-])(?:%s)(?![\w-])" % alternation(plain))
    return re.compile("|".join(parts))


def replace_text(text: str, pattern: Pattern[str], mapping: Dict[str, str]) -> str:
    return pattern.sub(lambda m: mapping.get(m.group(0), m.group(0)), text)


def rename_value(value: Any, pattern: Pattern[str], mapping: Dict[str, str]) -> Any:
    if isinstance(value, str):
        return replace_text(value, pattern, mapping)
    if isinstance(value, list):
        return [rename_value(v, pattern, mapping) for v in value]
    return value


def rename_kind(tables: Tables, seed: int) -> Dict[str, str]:
    """Rename in place and return the old-to-new map."""
    mapping = build_map(tables, seed)
    pattern = build_pattern(mapping)
    for rows in tables.values():
        for row in rows:
            for key in row:
                row[key] = rename_value(row[key], pattern, mapping)
    return mapping


def run(src: str, out: str, kind: str, seed: int) -> Dict[str, str]:
    """Mutate the source folder into the output folder and write relation.json."""
    if os.path.abspath(src) == os.path.abspath(out):
        raise ValueError("source and output folders must differ")
    if kind not in KINDS:
        raise ValueError("unknown kind: %s" % kind)
    tables = load_tables(src)
    mapping: Dict[str, str] = {}
    if kind == "shuffle":
        shuffle_kind(tables, seed)
    elif kind == "offsets":
        offsets_kind(tables, seed)
    elif kind == "duplicate":
        duplicate_kind(tables, seed)
    else:
        mapping = rename_kind(tables, seed)
    write_tables(out, tables)
    with open(os.path.join(out, "relation.json"), "w", encoding="utf-8") as fh:
        json.dump({"kind": kind, "seed": seed, "map": mapping}, fh, ensure_ascii=False, indent=1)
        fh.write("\n")
    return mapping


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Write a meaning-preserving mutation of a data folder.")
    parser.add_argument("src")
    parser.add_argument("out")
    parser.add_argument("--kind", required=True, choices=KINDS)
    parser.add_argument("--seed", required=True, type=int)
    args = parser.parse_args(argv)
    try:
        run(args.src, args.out, args.kind, args.seed)
    except (OSError, ValueError) as err:
        print("mutate: %s" % err, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
