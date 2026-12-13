"""Tests for the mutator and the answer comparer on a tiny hand-made folder."""
import contextlib
import io
import json
import os
import re
import shutil
import sys
import unittest
from datetime import datetime
from typing import Any, Dict, List

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import compare  # noqa: E402
import mutate  # noqa: E402

FIXTURE = os.path.join(HERE, "fixture")
SCRATCH = os.path.join(HERE, "scratch")
STAMP = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}[+-]\d{2}:\d{2}")
EMAIL = mutate.EMAIL


def read_rows(folder: str, name: str) -> List[Dict[str, Any]]:
    with open(os.path.join(folder, name), encoding="utf-8") as fh:
        return [json.loads(line) for line in fh if line.strip()]


def read_lines(folder: str, name: str) -> List[str]:
    with open(os.path.join(folder, name), encoding="utf-8") as fh:
        return fh.read().splitlines()


def read_json(folder: str, name: str) -> Dict[str, Any]:
    with open(os.path.join(folder, name), encoding="utf-8") as fh:
        return json.load(fh)


def table_names(folder: str) -> List[str]:
    return sorted(n for n in os.listdir(folder) if n.endswith(".jsonl"))


def amounts(text: str) -> List[int]:
    """Money figures: numbers printed with commas or four or more digits, outside timestamps."""
    found = re.findall(r"\d[\d,]*", STAMP.sub("", text))
    return [int(n.replace(",", "")) for n in found if "," in n or len(n.rstrip(",")) > 3]


def instant(stamp: str) -> Any:
    return datetime.fromisoformat(stamp)


class MutatorCase(unittest.TestCase):
    def setUp(self) -> None:
        shutil.rmtree(SCRATCH, ignore_errors=True)
        os.makedirs(SCRATCH)

    def tearDown(self) -> None:
        shutil.rmtree(SCRATCH, ignore_errors=True)

    def make(self, kind: str, seed: int, tag: str = "a") -> str:
        out = os.path.join(SCRATCH, "%s_%s_%s" % (kind, seed, tag))
        mutate.run(FIXTURE, out, kind, seed)
        return out

    def test_every_kind_is_deterministic_and_writes_relation(self) -> None:
        for kind in mutate.KINDS:
            first = self.make(kind, 7, "a")
            second = self.make(kind, 7, "b")
            self.assertEqual(table_names(first), table_names(second))
            for name in table_names(first) + ["relation.json"]:
                self.assertEqual(read_lines(first, name), read_lines(second, name), (kind, name))
            relation = read_json(first, "relation.json")
            self.assertEqual((relation["kind"], relation["seed"]), (kind, 7))
            self.assertEqual(bool(relation["map"]), kind == "rename")
            self.assertNotIn("checks.jsonl", os.listdir(first))

    def test_different_seeds_differ(self) -> None:
        one = self.make("rename", 1)
        two = self.make("rename", 2)
        self.assertNotEqual(read_lines(one, "staff.jsonl"), read_lines(two, "staff.jsonl"))

    def test_shuffle_keeps_rows_and_changes_order(self) -> None:
        out = self.make("shuffle", 3)
        changed = False
        for name in table_names(out):
            src, got = read_lines(FIXTURE, name), read_lines(out, name)
            self.assertEqual(sorted(json.dumps(json.loads(x), separators=(",", ":"), ensure_ascii=False) for x in src), sorted(got))
            changed = changed or [json.loads(x) for x in src] != [json.loads(x) for x in got]
        self.assertTrue(changed)

    def test_duplicate_appends_exact_copies_except_questions(self) -> None:
        out = self.make("duplicate", 5)
        for name in table_names(out):
            src, got = read_rows(FIXTURE, name), read_rows(out, name)
            if name == "questions.jsonl":
                self.assertEqual(src, got)
                continue
            self.assertEqual(got[: len(src)], src)
            extra = got[len(src):]
            self.assertEqual(len(extra), max(1, round(len(src) * 0.1)))
            for row in extra:
                self.assertIn(row, src)

    def test_offsets_keep_every_instant(self) -> None:
        out = self.make("offsets", 11)
        offsets_seen = set()
        for name in table_names(out):
            src, got = read_rows(FIXTURE, name), read_rows(out, name)
            self.assertEqual(len(src), len(got))
            for old, new in zip(src, got):
                self.assertEqual(old.keys(), new.keys())
                for key, value in old.items():
                    if isinstance(value, str) and STAMP.fullmatch(value):
                        self.assertRegex(new[key], r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}[+-]\d{2}:\d{2}$")
                        self.assertEqual(instant(value), instant(new[key]), (name, key))
                        offsets_seen.add(new[key][16:])
                    elif key != "text" or name != "documents.jsonl":
                        self.assertEqual(value, new[key])
                if name == "documents.jsonl":
                    before = [instant(s) for s in STAMP.findall(old["text"])]
                    after = [instant(s) for s in STAMP.findall(new["text"])]
                    self.assertEqual(before, after)
                    self.assertEqual(STAMP.sub("T", old["text"]), STAMP.sub("T", new["text"]))
        self.assertGreater(len(offsets_seen), 1)
        self.assertLessEqual(offsets_seen, set(mutate.OFFSETS))

    def test_rename_leaves_no_old_token_and_handles_prefix_lots(self) -> None:
        out = self.make("rename", 4)
        mapping = read_json(out, "relation.json")["map"]
        self.assertIn("AB-3", mapping)
        self.assertIn("AB-3-B", mapping)
        self.assertNotEqual(mapping["AB-3"], mapping["AB-3-B"])
        text = "\n".join("\n".join(read_lines(out, n)) for n in table_names(out))
        for old in mapping:
            if old.isalpha():
                continue
            hit = re.search(r"(?<![\w-])%s(?![\w-])" % re.escape(old), text)
            self.assertIsNone(hit, old)
        for lot in ("AB-3", "AB-3-B", "CD-9"):
            self.assertNotRegex(text, r"(?<![\w-])%s(?![\w-])" % lot)
        self.assertNotIn("solway.example", text)
        self.assertNotIn("tamarind.example", text)
        self.assertIn("Kavya Rao", text)
        docs = {r["id"]: r for r in read_rows(out, "documents.jsonl")}
        quote = docs[mapping["x9c0d1e2f3a4b"]]
        self.assertEqual(quote["lot"], mapping["AB-3-B"])
        self.assertIn("Tariff letter " + mapping["AB-3-B"] + ".", quote["text"])
        agreement = docs[mapping["x6f7a8b9c0d1e"]]
        self.assertIn("Schedule " + mapping["AB-3"] + ".", agreement["text"])
        self.assertIn(mapping["AB-3-B"] + " is the other shift", agreement["text"])
        self.assertIn(mapping["desk.68738f@solway.example"], agreement["text"])

    def test_rename_maps_every_reference_field(self) -> None:
        out = self.make("rename", 4)
        mapping = read_json(out, "relation.json")["map"]
        for name in table_names(out):
            src, got = read_rows(FIXTURE, name), read_rows(out, name)
            self.assertEqual(len(src), len(got))
            for old, new in zip(src, got):
                for key, value in old.items():
                    if key in mutate.REF_FIELDS:
                        want = [mapping.get(v, v) for v in value] if isinstance(value, list) else mapping.get(value, value)
                        self.assertEqual(new[key], want, (name, key))
                    elif key in ("org", "at", "kind", "status", "name", "revision"):
                        self.assertEqual(new[key], value)
        for old, new in mapping.items():
            self.assertEqual(old.count("@"), new.count("@"))
            self.assertEqual(len(old), len(new))
        self.assertEqual(len(set(mapping.values())), len(mapping))

    def test_reword_changes_wording_but_keeps_values(self) -> None:
        out = self.make("reword", 6)
        src, got = read_rows(FIXTURE, "documents.jsonl"), read_rows(out, "documents.jsonl")
        self.assertNotEqual([r["text"] for r in src], [r["text"] for r in got])
        for old, new in zip(src, got):
            self.assertEqual({k: v for k, v in old.items() if k != "text"}, {k: v for k, v in new.items() if k != "text"})
            self.assertEqual(sorted(EMAIL.findall(old["text"])), sorted(EMAIL.findall(new["text"])))
            self.assertEqual(sorted(amounts(old["text"])), sorted(amounts(new["text"])))
            if "Write to" in old["text"]:
                self.assertEqual(STAMP.findall(old["text"]), STAMP.findall(new["text"])[: len(STAMP.findall(old["text"]))])
        for old, new in zip(read_rows(FIXTURE, "mail.jsonl"), read_rows(out, "mail.jsonl")):
            for key in ("sender", "to"):
                self.assertEqual(EMAIL.findall(new[key])[0].lower(), old[key].lower())
            self.assertEqual({k: v for k, v in old.items() if k not in ("sender", "to")},
                             {k: v for k, v in new.items() if k not in ("sender", "to")})

    def test_orgs_renames_codes_and_names_but_not_ids(self) -> None:
        out = self.make("orgs", 8)
        renamed = read_json(out, "relation.json")["renamed"]
        self.assertEqual(len(set(renamed["org"].values())), len(renamed["org"]))
        text = "\n".join("\n".join(read_lines(out, n)) for n in table_names(out))
        for old in ("Leena Das", "Rani Iyer", "Solway Shuttle"):
            self.assertIn(old, renamed["name"])
            self.assertNotIn(old, text)
        for name in table_names(out):
            for old, new in zip(read_rows(FIXTURE, name), read_rows(out, name)):
                self.assertEqual(old["id"], new["id"])
                self.assertEqual(renamed["org"].get(old.get("org")), new.get("org"))

    def test_cli_exit_codes(self) -> None:
        out = os.path.join(SCRATCH, "cli")
        self.assertEqual(mutate.main([FIXTURE, out, "--kind", "shuffle", "--seed", "1"]), 0)
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(mutate.main([FIXTURE, FIXTURE, "--kind", "shuffle", "--seed", "1"]), 2)


class CompareCase(unittest.TestCase):
    def setUp(self) -> None:
        shutil.rmtree(SCRATCH, ignore_errors=True)
        os.makedirs(SCRATCH)
        self.rows = [
            {
                "q": "xq1",
                "agreement": {"source": "xa", "riders": ["xr1", "xr2"], "lot": "AB-3", "desk": "desk.1a@s.example", "cutoff": "2026-12-14T17:00+05:30", "original": 1},
                "price": None,
                "approval": {"paused": False, "vp": None},
                "followup": {"owner": "xo", "due": "2026-12-14T15:00+05:30", "state": "open"},
                "next": {"action": "request_hold", "ring": "2026-12-14T14:45+05:30"},
            },
            {"q": "xq2", "agreement": None, "price": None, "approval": None, "followup": None, "next": None},
        ]
        self.mapping = {"xq1": "yq1", "xa": "ya", "xr1": "yr1", "xr2": "yr2", "AB-3": "ZZ-9", "desk.1a@s.example": "d.2b@t.example", "xo": "yo"}
        self.relation = self.write("relation.json", json.dumps({"kind": "rename", "seed": 1, "map": self.mapping}))
        self.source = self.write("source.jsonl", self.lines(self.rows))

    def tearDown(self) -> None:
        shutil.rmtree(SCRATCH, ignore_errors=True)

    def lines(self, rows: List[Dict[str, Any]]) -> str:
        return "\n".join(json.dumps(r) for r in rows) + "\n"

    def write(self, name: str, text: str) -> str:
        path = os.path.join(SCRATCH, name)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)
        return path

    def run_compare(self, source: str, mutated: str, relation: str) -> int:
        with contextlib.redirect_stdout(io.StringIO()):
            return compare.main([source, mutated, relation])

    def mapped_rows(self) -> List[Dict[str, Any]]:
        return [compare.apply_map(r, self.mapping) for r in self.rows]

    def test_identical_answers_pass_with_empty_map(self) -> None:
        empty = self.write("empty.json", json.dumps({"kind": "shuffle", "seed": 1, "map": {}}))
        copy = self.write("same.jsonl", self.lines(list(reversed(self.rows))))
        self.assertEqual(self.run_compare(self.source, copy, empty), 0)

    def test_mapped_answers_pass_despite_rider_order_and_offsets(self) -> None:
        rows = self.mapped_rows()
        rows[0]["agreement"]["riders"].reverse()
        rows[0]["agreement"]["cutoff"] = "2026-12-14T11:30+00:00"
        rows[0]["next"]["ring"] = "2026-12-14T05:15-04:00"
        mutated = self.write("mut.jsonl", self.lines(rows))
        self.assertEqual(self.run_compare(self.source, mutated, self.relation), 0)

    def test_changed_answer_fails_and_names_group(self) -> None:
        rows = self.mapped_rows()
        rows[0]["followup"]["state"] = "late"
        mutated = self.write("bad.jsonl", self.lines(rows))
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = compare.main([self.source, mutated, self.relation])
        self.assertEqual(code, 1)
        self.assertIn("xq1  FAIL followup", out.getvalue())
        self.assertIn("group followup", out.getvalue())

    def test_unmapped_source_fails_and_missing_question_fails(self) -> None:
        self.assertEqual(self.run_compare(self.source, self.write("raw.jsonl", self.lines(self.rows)), self.relation), 1)
        short = self.write("short.jsonl", self.lines(self.mapped_rows()[:1]))
        self.assertEqual(self.run_compare(self.source, short, self.relation), 1)

    def test_wrong_instant_fails(self) -> None:
        rows = self.mapped_rows()
        rows[0]["agreement"]["cutoff"] = "2026-12-14T17:00+00:00"
        mutated = self.write("inst.jsonl", self.lines(rows))
        self.assertEqual(self.run_compare(self.source, mutated, self.relation), 1)


if __name__ == "__main__":
    unittest.main()
