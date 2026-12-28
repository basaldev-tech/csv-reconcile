# csv-reconcile

Merges several CSV files into one, sets the bad rows aside with a reason, and proves that the totals still match.

> **ES:** une varias planillas CSV, separa las filas con problemas indicando el motivo y comprueba que los totales cuadren. No modifica los originales ni inventa datos faltantes.

## Try it

Python 3.10 or later. Nothing to install.

```
python csv_reconcile.py sample/january.csv sample/february.csv sample/march.csv --key order_id --amount amount --required store
```

| | Rows | Amount |
|---|---:|---:|
| Input | 14 | 1355.75 |
| Accepted | 8 | 910.75 |
| Rejected | 6 | 445.00 |

It writes three files to `output/`:

- `clean.csv`: the accepted rows.
- `rejected.csv`: every rejected row with its file, line and reason.
- `summary.json`: row counts, reasons and control totals.

## Rules

| Reason | What happened |
|---|---|
| `exact_duplicate` | The same row appears again. The first one is kept. |
| `conflicting_key` | The same ID has different data. All of its rows are rejected, because the tool cannot know which is right. |
| `missing:<column>` | A required value is empty. It is never filled in. |
| `invalid_amount` | Not a plain number, such as `12.5O` or `1,5`. It is never guessed. |
| `wrong_column_count` | The row has more or fewer values than the header. |

Amounts use exact decimals. If headers differ or a file is not valid UTF-8, the tool stops and writes nothing.

## Tests

```
python -m unittest -v
```

## Limits

- Reads CSV, not `.xlsx`.
- Amounts must use a dot for decimals and no thousands separator.
- Amounts that are not valid numbers appear in `rejected.csv` but cannot be added to the totals.
- Loads all rows into memory, so it is not meant for very large files.

All sample data is fictional. Built with AI assistance and checked with the tests above.
