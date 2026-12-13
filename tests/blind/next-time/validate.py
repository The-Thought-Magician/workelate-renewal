#!/usr/bin/env python3
"""Checks every blind case folder for shape. Python 3.9 stdlib only."""
import json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
REAL = os.path.join(HERE, "..", "..", "..", "challenge", "data", "1000", "renewal")
TABLES = ["access", "chat", "documents", "handoffs", "mail", "policy", "questions",
          "reminders", "signoffs", "staff", "tasks"]
GROUPS = {"agreement": ["source", "riders", "lot", "desk", "cutoff", "original", "current"],
          "price": ["quote", "letter", "annual", "increase", "bps", "year_one"],
          "approval": ["instruction", "paused", "policy", "vp", "finance", "over_limit", "cleared"],
          "followup": ["owner", "handoff", "due", "state", "receipt"],
          "next": ["action", "reminder", "ring", "ledger"]}
ACTIONS = {"closed", "escalate", "pause_contact", "review_price", "request_hold"}
REMINDERS = {"create", "keep", "replace", "cancel", "none"}
STATES = {"kept", "late", "open", "overdue", "expired"}
errors = []


def err(msg):
    errors.append(msg)


def rows(path):
    out = []
    with open(path) as f:
        for n, line in enumerate(f, 1):
            if not line.strip():
                err("%s:%d blank line" % (path, n))
                continue
            try:
                out.append(json.loads(line))
            except ValueError as e:
                err("%s:%d bad JSON: %s" % (path, n, e))
    return out


def real_keys(table):
    with open(os.path.join(REAL, table + ".jsonl")) as f:
        lines = [json.loads(next(f)) for _ in range(3)] if table == "documents" else [json.loads(next(f))]
    first = set(lines[0])
    union = set().union(*[set(x) for x in lines])
    return first, union


def check_time(s, where):
    if s is None:
        return
    if not (isinstance(s, str) and len(s) >= 22 and s[10] == "T" and (s.endswith("+05:30") or s.endswith("+00:00"))):
        err("%s bad time %r" % (where, s))


def check_case(d):
    name = os.path.basename(d)
    for t in TABLES + ["expected"]:
        if not os.path.isfile(os.path.join(d, t + ".jsonl")):
            err("%s missing %s.jsonl" % (name, t))
    if not os.path.isfile(os.path.join(d, "CASE.md")):
        err("%s missing CASE.md" % name)
    if errors and any(e.startswith(name + " missing") for e in errors):
        return 0
    data = {t: rows(os.path.join(d, t + ".jsonl")) for t in TABLES + ["expected"]}
    for t in TABLES:
        first, union = real_keys(t)
        for n, r in enumerate(data[t], 1):
            keys = set(r)
            if t == "documents":
                if not keys <= union or not {"id", "org", "room", "at", "kind", "status", "text"} <= keys:
                    err("%s %s row %d keys %s" % (name, t, n, sorted(keys ^ union)))
            elif keys != first:
                err("%s %s row %d keys differ: %s" % (name, t, n, sorted(keys ^ first)))
            for k in ("at", "due", "effective"):
                if k in r:
                    check_time(r[k], "%s %s row %d %s" % (name, t, n, k))
    qids = [q["id"] for q in data["questions"]]
    if not qids:
        err("%s has no questions" % name)
    if len(set(qids)) != len(qids):
        err("%s duplicate question ids" % name)
    exp = [e.get("q") for e in data["expected"]]
    if sorted(exp) != sorted(qids):
        err("%s expected lines do not match questions one to one" % name)
    for e in data["expected"]:
        if set(e) != {"q"} | set(GROUPS):
            err("%s expected keys %s" % (name, sorted(e)))
            continue
        nulls = [e[g] is None for g in GROUPS]
        if any(nulls) and not all(nulls):
            err("%s %s mixes null and non-null groups" % (name, e["q"]))
        for g, ks in GROUPS.items():
            if e[g] is not None and list(e[g]) != ks:
                err("%s %s group %s keys %s" % (name, e["q"], g, list(e[g])))
        if e["next"]:
            if e["next"]["action"] not in ACTIONS or e["next"]["reminder"] not in REMINDERS:
                err("%s %s bad next values" % (name, e["q"]))
            if e["followup"]["state"] not in STATES:
                err("%s %s bad state" % (name, e["q"]))
            for g, k in (("next", "ring"), ("followup", "due"), ("agreement", "cutoff")):
                v = e[g][k]
                if v is not None and not (len(v) == 22 and v.endswith("+05:30")):
                    err("%s %s %s.%s not IST to the minute: %r" % (name, e["q"], g, k, v))
            if e["next"]["ring"] is None and e["next"]["reminder"] not in ("cancel", "none"):
                err("%s %s null ring needs cancel or none" % (name, e["q"]))
    with open(os.path.join(d, "CASE.md")) as f:
        notes = [ln for ln in f if ln.startswith("- ")]
    if len(notes) != len(qids):
        err("%s CASE.md has %d lines for %d questions" % (name, len(notes), len(qids)))
    return len(qids)


def main():
    dirs = sorted(os.path.join(HERE, x) for x in os.listdir(HERE) if os.path.isdir(os.path.join(HERE, x)) and x[0] == "t")
    total = sum(check_case(d) for d in dirs)
    for e in errors:
        print("FAIL", e)
    print("%d cases, %d questions, %d errors" % (len(dirs), total, len(errors)))
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
