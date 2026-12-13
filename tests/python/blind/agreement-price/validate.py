"""Checks every case folder in this directory. Python 3.9 stdlib only."""
import json, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
REAL = os.path.join(HERE, "..", "..", "..", "challenge", "data", "1000", "renewal")
TABLES = ["access", "chat", "documents", "handoffs", "mail", "policy", "questions",
          "reminders", "signoffs", "staff", "tasks"]
GROUPS = {"agreement": ["source", "riders", "lot", "desk", "cutoff", "original", "current"],
          "price": ["quote", "letter", "annual", "increase", "bps", "year_one"],
          "approval": ["instruction", "paused", "policy", "vp", "finance", "over_limit", "cleared"],
          "followup": ["owner", "handoff", "due", "state", "receipt"],
          "next": ["action", "reminder", "ring", "ledger"]}
ISO = re.compile(r"^\d{4}-\d\d-\d\dT\d\d:\d\d([+-]\d\d:\d\d)$")
ISO_FIELDS = {"at", "effective", "access_ends", "due"}
errors = []


def err(msg):
    errors.append(msg)


def real_keys(table):
    with open(os.path.join(REAL, table + ".jsonl")) as f:
        return set(json.loads(f.readline()))


def load(path):
    rows = []
    with open(path) as f:
        for n, line in enumerate(f, 1):
            if not line.strip():
                err(f"{path}:{n} blank line")
                continue
            try:
                rows.append(json.loads(line))
            except ValueError as e:
                err(f"{path}:{n} bad JSON {e}")
    return rows


def main():
    keysets = {t: real_keys(t) for t in TABLES}
    quote = keysets["documents"]
    base = quote - {"revision", "lot", "access_ends"}
    doc_ok = {"quotation": quote, "amendment": base | {"series"}, "agreement": base}
    cases = sorted(d for d in os.listdir(HERE) if os.path.isdir(os.path.join(HERE, d)) and not d.startswith((".", "__")))
    nq = 0
    for c in cases:
        d = os.path.join(HERE, c)
        for name in [t + ".jsonl" for t in TABLES] + ["expected.jsonl", "CASE.md"]:
            if not os.path.isfile(os.path.join(d, name)):
                err(f"{c}: missing {name}")
        extra = set(os.listdir(d)) - {t + ".jsonl" for t in TABLES} - {"expected.jsonl", "CASE.md"}
        if extra:
            err(f"{c}: unexpected files {sorted(extra)}")
        if any(e.startswith(c) for e in errors):
            continue
        for t in TABLES:
            for i, r in enumerate(load(os.path.join(d, t + ".jsonl")), 1):
                allowed = doc_ok.get(r.get("kind")) if t == "documents" else keysets[t]
                if allowed is None or set(r) != allowed:
                    err(f"{c}/{t}:{i} field names {sorted(r)} do not match real file")
                for k in ISO_FIELDS & set(r):
                    if r[k] is not None and not ISO.match(str(r[k])):
                        err(f"{c}/{t}:{i} {k} not ISO with offset: {r[k]}")
        qs = load(os.path.join(d, "questions.jsonl"))
        ex = load(os.path.join(d, "expected.jsonl"))
        qids = [q["id"] for q in qs]
        eids = [e.get("q") for e in ex]
        if sorted(qids) != sorted(eids) or len(set(qids)) != len(qids):
            err(f"{c}: questions and expected lines do not pair one to one")
        nq += len(qs)
        for e in ex:
            if set(e) != {"q"} | set(GROUPS):
                err(f"{c}: expected keys {sorted(e)}")
            for g, ks in GROUPS.items():
                v = e.get(g)
                if v is None:
                    if any(e.get(x) is not None for x in GROUPS):
                        err(f"{c}: {e['q']} null group {g} mixed with non-null")
                elif sorted(v) != sorted(ks):
                    err(f"{c}: {e['q']} {g} keys {sorted(v)}")
            for g in ("agreement", "next", "followup"):
                for k in ("cutoff", "due", "ring"):
                    v = (e.get(g) or {}).get(k)
                    if v and not re.match(r"^\d{4}-\d\d-\d\dT\d\d:\d\d\+05:30$", v):
                        err(f"{c}: {e['q']} {k} not IST: {v}")
        notes = [l for l in open(os.path.join(d, "CASE.md")) if l.strip()]
        if len(notes) != len(qs):
            err(f"{c}: CASE.md has {len(notes)} lines for {len(qs)} questions")
        for q in qids:
            if not any(l.startswith(q) for l in notes):
                err(f"{c}: CASE.md lacks {q}")
    print(f"{len(cases)} cases, {nq} questions, {len(errors)} errors")
    for e in errors:
        print("ERROR", e)
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
