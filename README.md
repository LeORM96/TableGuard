# TableGuard

**Fail a bad CSV before it becomes a bad dashboard.**

TableGuard is a small, offline CSV quality gate for analysts, ETL jobs and teams sharing tabular exports. It validates against a versioned, reviewable JSON contract and emits JSON diagnostics containing positions and counts rather than raw cell values. Use it before importing an export into Power BI, Tableau, a database or an automated report.

It uses the Python standard library only at runtime; no API keys, network calls, accounts or file uploads. It reports errors rather than trying to guess or rewrite your data.

## Quick start

Requires Python 3.11 or newer. No installation needed when running from the repository root:

```sh
git clone https://github.com/LeORM96/TableGuard.git
cd TableGuard
python -m tableguard examples/orders.good.csv --contract examples/orders.contract.json
python -m tableguard examples/orders.bad.csv --contract examples/orders.contract.json
```

The good fixture passes (3 records, zero violations). The deliberately broken fictional order export fails with 9 violations in 4 of 5 records: impossible calendar date, quantity and amount below minimum, unknown status, invalid boolean, duplicate order ID, fractional integer, non-finite amount, and blank ID.

### Installation into a virtual environment (optional)

```sh
python -m venv .venv
# Linux/macOS: source .venv/bin/activate
# Windows PowerShell: .venv\Scripts\Activate.ps1
python -m pip install .
tableguard --help
```

This package is not published to PyPI; install from the source checkout. No third-party runtime dependencies. Installing from source may fetch build tooling if absent.

## Example JSON contract

```json
{
  "version": 1,
  "allow_extra_columns": false,
  "columns": [
    {"name": "order_id", "type": "string", "min_length": 4},
    {"name": "fulfilled_on", "type": "date", "nullable": true},
    {"name": "units", "type": "integer", "min": 1},
    {"name": "total", "type": "number", "min": 0},
    {"name": "status", "type": "string", "enum": ["pending", "paid", "cancelled"]},
    {"name": "note", "type": "string", "required_column": false, "nullable": true}
  ],
  "unique_keys": [["order_id"]]
}
```

| Option | Meaning |
| --- | --- |
| `version` | Exactly integer 1. Unsupported/unknown options are errors. |
| `columns` | Array of 1–1024 unique column definitions. Header names are matched exactly, order independent. |
| `allow_extra_columns` | Default false; if true, additional nonblank, unique header names are ignored. |
| `type` | `string`, `integer`, `number`, `boolean`, `date`. |
| `nullable` | Default false. Empty or whitespace-only cells count as blank. Nullable blank cells skip other value rules. |
| `required_column` | Default true. A false value allows the entire column to be absent. When present, its values are still checked. |
| `min`, `max` | Inclusive JSON numeric bounds on integer/number columns. Exact decimal comparisons, not float rounding. |
| `enum` | Exact case-sensitive allowed raw nonblank strings, including on typed columns. |
| `min_length`, `max_length` | Inclusive character-count limits for strings, including whitespace. |
| `unique_keys` | Lists of one or more distinct required, nonnullable columns. Duplicate composite raw keys are reported. |

Dates must be real Gregorian calendar dates in YYYY-MM-DD form. Numeric syntax uses ASCII digits; integers have optional sign but no decimal or exponent; number allows finite decimal/scientific notation with up to 512 characters and bounded exponents. Booleans are exactly `true` or `false`. Nonblank values are not trimmed. Uniqueness is exact raw-key equality, so `01` and `1` are distinct even for integer keys. Invalid key values are skipped in uniqueness checks; their own validation errors remain. One row can have multiple violations.

CSV must be UTF-8 (BOM allowed), with a header and standard double-quote escaping. Comma is default; `--delimiter ";"`, tab (literal tab), and pipe also work. Quoted multiline fields are supported. Blank records and width mismatches are reported rather than silently ignored.

### Editor-assisted contract authoring

Use the [Draft 2020-12 contract schema](schemas/contract-v1.schema.json) for completion and structural checks before running TableGuard. For example, in VS Code open the repository as a workspace and add this association to your local workspace settings (it applies to files ending in `.contract.json`):

```json
{
  "json.schemas": [
    {"fileMatch": ["*.contract.json"], "url": "./schemas/contract-v1.schema.json"}
  ]
}
```

Do not add a `$schema` property inside a contract: the Python engine rejects unknown contract properties. Use an editor-side association so the saved contract stays valid.

The schema checks supported options and structural types (including which column types permit bounds/lengths). Nonblank strings use explicit whitespace ranges matching Python's `str.strip()`, including U+001C–U+001F and U+0085 as whitespace but not U+FEFF, rather than the regular expression engine's own whitespace definition. The schema cannot enforce duplicate column names, references to required nonnullable columns, duplicate composite keys in a different order, or ordering of minimum/maximum values. JSON Schema also treats numerically integral JSON numbers as integers, whereas the engine requires integer literals for version and string lengths; exact numeric limits, duplicate JSON properties, and file resource limits remain engine checks. Always run the actual CLI on the intended CSV even after the editor accepts the schema.

To exercise the optional schema-validator tests, install `jsonschema` in a development environment and run `python -m unittest discover -s tests -v`. It is not a runtime dependency; the standard-library tests still check the schema option names, nonblank pattern and fictional engine fixtures without it. The optional ECMAScript pattern test runs when Node.js is available.

## Automation and report format

```sh
python -m tableguard data.csv --contract contract.json --max-samples 10 > quality-report.json
```

- **0**: complete check, no violations.
- **1**: contract violations. A malformed/incompatible header prevents reliable row checks, so the report has `complete: false`.
- **2**: operational error, malformed CSV, resource limit, unreadable input or invalid contract. Invalid contract/file-opening errors write sanitized diagnostics to stderr instead of a JSON report; in-stream failures produce an incomplete JSON report. Never treat a partial scan as a pass.

A privacy-minimized sample:

```json
{
  "report_version": 1,
  "status": "failed",
  "complete": true,
  "data_rows_scanned": 5,
  "data_rows_with_violations": 4,
  "header_columns": 7,
  "violation_count": 9,
  "counts": {"duplicate_key": 1},
  "samples": [{"code":"duplicate_key","row":3,"key":1,"first_row":1}],
  "samples_omitted": 8
}
```

The snippet abbreviates the counts object; actual reports enumerate every observed violation code. All locations are one-based logical CSV data-record positions (header excluded), actual header column positions or contract column/key positions. A quoted multiline field still belongs to one logical record. Duplicate keys include first occurrence. No values, column names, filenames, enum contents or raw exception messages are printed in normal validation diagnostics. Counts cover all scanned rows; the sample cap (default 20, 0–1000) limits examples only. Set `--max-samples 0` for counts-only reports. Metadata can still be sensitive and should not be shared automatically.

### Run a pre-import gate

See the [reusable Python quality-gate walkthrough](examples/quality-gate/README.md)
for a complete clean/corrupted/incomplete export example that only continues
on exit 0 and a complete passing report, with optional private local diagnostics.

### Repeat the controlled quality-gate experiment

```sh
python examples/generate_orders.py --rows 10000 --output orders.local.csv
python -m tableguard orders.local.csv --contract examples/orders.contract.json
python examples/generate_orders.py --rows 10000 --corrupt --output broken-orders.local.csv
python -m tableguard broken-orders.local.csv --contract examples/orders.contract.json
```

A deterministic synthetic export injects four distinct failures at logical records 2–5 when `--corrupt` is set: duplicate order ID, invalid date, zero quantity, and unknown status. The first run passes; the second reports exactly 4 violations across 4 records. This is a controlled demonstration, not validation on real customer data or proof of adoption.

## Scope and security

- File paths must point to regular local files; CSV size checked before reading (128 MiB), contract size 8 MiB and 2 Mi characters, field size 1 Mi character, up to 1,024 header columns, default 100,000 data records (configurable up to 1 million).
- Retained unique-key values have an approximate 64 MiB storage budget. No claim of hard process memory/time isolation: wide rows and Python object overhead add cost. Don't use as an untrusted multi-tenant service without external resource limits and input isolation. Files must not change during inspection.
- JSON output is intended for automation, not as an anonymization guarantee; counts and row positions may be identifying in context. Avoid placing customer data or reports in public issues. The tool doesn't redact source files, detect business fraud, check foreign keys, or evaluate all possible spreadsheet dialects/formula safety.
- No model or AI inference is performed in the validation engine. Development is AI-agent-assisted, disclosed for transparent attribution.

## Browser evidence demo

The [hosted report replay](https://leorm96.github.io/TableGuard/) displays four actual synthetic CLI reports without uploading or validating files in the browser. Rebuild the page with `python examples/build_demo.py` and verify reproducibility with `python examples/build_demo.py --check`.

## Development

```sh
python -m unittest discover -s tests -v
```

See [roadmap and starter tasks](ROADMAP.md), [contributing](CONTRIBUTING.md), [security scope](SECURITY.md), and [MIT license](LICENSE).
