import contextlib
import csv
import hashlib
import io
import json
import tempfile
import unittest
from pathlib import Path

import csv_reconcile as c

SAMPLE = [Path(__file__).parent / "sample" / f"{m}.csv" for m in ("january", "february", "march")]


class Base(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.dir = Path(t.name)

    def file(self, name, text, encoding="utf-8"):
        path = self.dir / name
        path.write_bytes(text.encode(encoding))
        return path

    def run_cli(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = c.main([str(a) for a in args])
        return code, out.getvalue(), err.getvalue()


class Sample(Base):
    def go(self, out="out"):
        return self.run_cli(*SAMPLE, "--key", "order_id", "--amount", "amount", "--required", "store", "--out", self.dir / out)

    def test_summary(self):
        code, out, _ = self.go()
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out), {
            "rows": {"input": 14, "accepted": 8, "rejected": 6},
            "reasons": {"conflicting_key": 2, "exact_duplicate": 1, "invalid_amount": 1, "missing:amount": 1, "missing:store": 1},
            "totals": {"input": "1355.75", "accepted": "910.75", "rejected": "445.00"},
            "reconciled": True})

    def test_rejected_rows_point_to_their_origin(self):
        self.go()
        with open(self.dir / "out/rejected.csv", encoding="utf-8", newline="") as f:
            found = {(r["file"], r["line"], r["reason"]) for r in csv.DictReader(f)}
        self.assertIn(("january.csv", "5", "missing:amount"), found)
        self.assertIn(("february.csv", "4", "conflicting_key"), found)
        self.assertIn(("march.csv", "3", "conflicting_key"), found)

    def test_repeatable_and_inputs_untouched(self):
        before = [hashlib.sha256(p.read_bytes()).digest() for p in SAMPLE]
        self.go("one"), self.go("two")
        for name in c.OUTPUTS:
            self.assertEqual((self.dir / "one" / name).read_bytes(), (self.dir / "two" / name).read_bytes())
        self.assertEqual(before, [hashlib.sha256(p.read_bytes()).digest() for p in SAMPLE])


class Edges(Base):
    def test_decimals_are_exact(self):
        rows = [("f", i, [str(i), "0.1"]) for i in range(10)]
        self.assertEqual(c.reconcile(["id", "n"], rows, "id", "n")[2]["totals"]["accepted"], "1.0")

    def test_ambiguous_amounts_are_not_guessed(self):
        for bad in ("1,5", "1e3", "NaN", "$10", "1.000,50", "٣"):
            with self.subTest(bad):
                self.assertEqual(c.reconcile(["id", "n"], [("f", 2, ["1", bad])], "id", "n")[1][0][2], "invalid_amount")

    def test_short_and_long_rows_are_rejected(self):
        rows = [("f", 2, ["1"]), ("f", 3, ["2", "5", "x"])]
        self.assertEqual([r[2] for r in c.reconcile(["id", "n"], rows, "id", "n")[1]], ["wrong_column_count"] * 2)

    def test_excel_bom_semicolon_and_quoted_line_break(self):
        f = self.file("a.csv", 'id;n;note\r\n1;5;"two\r\nlines"\r\n', "utf-8-sig")
        header, rows = c.read_rows([f], ";")
        self.assertEqual((header, rows[0][2]), (["id", "n", "note"], ["1", "5", "two\r\nlines"]))

    def test_unsafe_input_stops_without_output(self):
        good = self.file("good.csv", "id,n\n1,2\n")
        cases = {
            "different header": [good, self.file("b.csv", "id,m\n1,2\n")],
            "empty": [self.file("e.csv", "")],
            "repeated column": [self.file("r.csv", "id,n,n\n1,2,3\n")],
            "not utf-8": [self.file("l.csv", "id,n\nñ,2\n", "latin-1")],
            "missing file": [self.dir / "none.csv"],
        }
        for name, files in cases.items():
            with self.subTest(name):
                code, _, err = self.run_cli(*files, "--key", "id", "--amount", "n", "--out", self.dir / "out")
                self.assertEqual(code, 2)
                self.assertTrue(err.startswith("error: "))
                self.assertFalse((self.dir / "out").exists())

    def test_never_overwrites_an_input(self):
        f = self.file("clean.csv", "id,n\n1,2\n")
        self.assertEqual(self.run_cli(f, "--key", "id", "--amount", "n", "--out", self.dir)[0], 2)
        self.assertEqual(f.read_text(), "id,n\n1,2\n")


if __name__ == "__main__":
    unittest.main()
