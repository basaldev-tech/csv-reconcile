"""Merge CSV files, reject bad rows with a reason, and prove that the totals still match.

Standard library only. Input files are never modified and missing values are never filled in.
"""
import argparse
import csv
import json
import re
import sys
from collections import Counter, defaultdict
from decimal import Decimal
from pathlib import Path

AMOUNT = re.compile(r"-?\d+(\.\d+)?", re.ASCII)
OUTPUTS = ("clean.csv", "rejected.csv", "summary.json")


class InputError(Exception):
    """The files cannot be processed safely."""


def read_rows(paths, delimiter=","):
    """Return the shared header and every data row as (file, line, values)."""
    header, rows = None, []
    for path in paths:
        try:
            with open(path, encoding="utf-8-sig", newline="") as f:
                reader = csv.reader(f, delimiter=delimiter, strict=True)
                current = [c.strip() for c in next(reader, [])]
                if not current:
                    raise InputError(f"{path}: file is empty")
                if len(set(current)) != len(current):
                    raise InputError(f"{path}: repeated column name")
                if header is not None and current != header:
                    raise InputError(f"{path}: header differs from {paths[0]}")
                header = current
                for values in reader:
                    if values:
                        rows.append((Path(path).name, reader.line_num, [v.strip() for v in values]))
        except (OSError, UnicodeDecodeError, csv.Error) as error:
            raise InputError(f"{path}: {error}") from error
    if header is None:
        raise InputError("no input files")
    return header, rows


def reconcile(header, rows, key, amount, required=()):
    """Split rows into accepted and rejected, and compute the control totals."""
    for column in (key, amount, *required):
        if column not in header:
            raise InputError(f"column not found: {column}")
    k, a = header.index(key), header.index(amount)
    needed = [header.index(c) for c in dict.fromkeys((key, amount, *required))]

    variants = defaultdict(set)
    for _, _, values in rows:
        if len(values) == len(header) and values[k]:
            variants[values[k]].add(tuple(values))

    accepted, rejected, seen = [], [], set()
    for name, line, values in rows:
        if len(values) != len(header):
            reason = "wrong_column_count"
        elif missing := [header[i] for i in needed if not values[i]]:
            reason = "missing:" + "+".join(missing)
        elif not AMOUNT.fullmatch(values[a]):
            reason = "invalid_amount"
        elif len(variants[values[k]]) > 1:
            reason = "conflicting_key"  # nobody can know which one is right: reject them all
        elif values[k] in seen:
            reason = "exact_duplicate"
        else:
            seen.add(values[k])
            accepted.append(values)
            continue
        rejected.append((name, line, reason, values))

    def total(items):
        return sum((Decimal(v[a]) for v in items if len(v) == len(header) and AMOUNT.fullmatch(v[a])), Decimal(0))

    totals = {
        "input": total(r[2] for r in rows),
        "accepted": total(accepted),
        "rejected": total(r[3] for r in rejected),
    }
    summary = {
        "rows": {"input": len(rows), "accepted": len(accepted), "rejected": len(rejected)},
        "reasons": dict(sorted(Counter(r[2] for r in rejected).items())),
        "totals": {name: str(value) for name, value in totals.items()},
        "reconciled": len(rows) == len(accepted) + len(rejected)
        and totals["input"] == totals["accepted"] + totals["rejected"],
    }
    return accepted, rejected, summary


def write_outputs(folder, header, accepted, rejected, summary):
    folder.mkdir(parents=True, exist_ok=True)
    with open(folder / "clean.csv", "w", encoding="utf-8", newline="") as f:
        csv.writer(f).writerows([header, *accepted])
    with open(folder / "rejected.csv", "w", encoding="utf-8", newline="") as f:
        csv.writer(f).writerows([["file", "line", "reason", *header], *([n, i, r, *v] for n, i, r, v in rejected)])
    (folder / "summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("files", nargs="+", help="CSV files with the same header")
    p.add_argument("--key", required=True, help="column that identifies a row")
    p.add_argument("--amount", required=True, help="numeric column to reconcile")
    p.add_argument("--required", nargs="*", default=[], help="other columns that cannot be empty")
    p.add_argument("--delimiter", default=",")
    p.add_argument("--out", type=Path, default=Path("output"))
    o = p.parse_args(argv)
    try:
        targets = {(o.out / name).resolve() for name in OUTPUTS}
        if targets & {Path(f).resolve() for f in o.files}:
            raise InputError("the output would overwrite an input file")
        if len(o.delimiter) != 1:
            raise InputError("the delimiter must be one character")
        header, rows = read_rows(o.files, o.delimiter)
        accepted, rejected, summary = reconcile(header, rows, o.key, o.amount, o.required)
        write_outputs(o.out, header, accepted, rejected, summary)
    except (InputError, OSError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    return 0 if summary["reconciled"] else 1


if __name__ == "__main__":
    sys.exit(main())
