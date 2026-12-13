#!/usr/bin/env python3
"""Structural check of every blind case folder (stdlib only)."""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REAL = os.path.join(HERE, "..", "..", "..", "challenge", "data", "1000", "renewal")
TABLES = ["access", "chat", "documents", "handoffs", "mail", "policy", "questions", "reminders", "signoffs", "staff", "tasks"]
GROUPS = ["agreement", "price", "approval", "followup", "next"]
SHAPE = {
    "agreement": ["source", "riders", "lot", "desk", "cutoff", "original", "current"],
    "price": ["quote", "letter", "annual", "increase", "bps", "year_one"],
    "approval": ["instruction", "paused", "policy", "vp", "finance", "over_limit", "cleared"],
    "followup": ["owner", "handoff", "due", "state", "receipt"],
    "next": ["action", "reminder", "ring", "ledger"],
}


def lines(path):
    out = []
    with open(path, encoding="utf-8") as fh:
        for n, line in enumerate(fh, 1):
            if line.strip():
                try:
                    out.append(json.loads(line))
                except ValueError as e:
                    raise SystemExit("%s:%d bad JSON: %s" % (path, n, e))
    return out


def real_keys(table):
    """Union of keys over the first 3 real lines (documents differ by kind)."""
    first = []
    with open(os.path.join(REAL, table + ".jsonl"), encoding="utf-8") as fh:
        for i, line in enumerate(fh):
            if i >= 3:
                break
            first.append(json.loads(line))
    return set(first[0]), set().union(*[set(r) for r in first])


def main():
    errors = []
    cases = sorted(d for d in os.listdir(HERE) if os.path.isdir(os.path.join(HERE, d)))
    nq = 0
    for cid in cases:
        d = os.path.join(HERE, cid)
        for f in [t + ".jsonl" for t in TABLES] + ["expected.jsonl", "CASE.md"]:
            if not os.path.isfile(os.path.join(d, f)):
                errors.append("%s: missing %s" % (cid, f))
        if errors and errors[-1].startswith(cid + ": missing"):
            continue
        for t in TABLES:
            first, union = real_keys(t)
            for r in lines(os.path.join(d, t + ".jsonl")):
                keys = set(r)
                ok = keys == first if t != "documents" else (first - {"revision", "lot", "access_ends"}) <= keys <= union
                if t == "documents" and r.get("kind") == "quotation":
                    ok = keys == first
                if not ok:
                    errors.append("%s/%s: fields %s differ from real %s" % (cid, t, sorted(keys), sorted(first)))
                    break
        qs = [q["id"] for q in lines(os.path.join(d, "questions.jsonl"))]
        exp = lines(os.path.join(d, "expected.jsonl"))
        ids = [e.get("q") for e in exp]
        nq += len(qs)
        if sorted(ids) != sorted(qs) or len(set(ids)) != len(ids):
            errors.append("%s: expected.jsonl does not have exactly one line per question" % cid)
        for e in exp:
            if set(e) != set(["q"] + GROUPS):
                errors.append("%s: bad keys in expected %s" % (cid, e.get("q")))
                continue
            vals = [e[g] for g in GROUPS]
            if any(v is None for v in vals) and not all(v is None for v in vals):
                errors.append("%s: groups must be all null or all set (%s)" % (cid, e["q"]))
            for g in GROUPS:
                if e[g] is not None and list(e[g]) != SHAPE[g]:
                    errors.append("%s: group %s keys %s" % (cid, g, list(e[g])))
        note = open(os.path.join(d, "CASE.md"), encoding="utf-8").read()
        for q in qs:
            pass
    for e in errors:
        print("ERROR", e)
    print("%d cases, %d questions, %d errors" % (len(cases), nq, len(errors)))
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
