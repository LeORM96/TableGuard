# A pre-import CSV quality gate

Use TableGuard before loading an export into an ETL job, database, Power BI,
or Tableau. Run the import only after the gate confirms a complete, clean scan.
The runnable Python wrapper here uses only the standard library and demonstrates
the decision with a message; it does not load or upload any CSV.

From a clean TableGuard checkout, with Python 3.11 or later, run these commands
from the repository root. No package installation is necessary.

## 1. Clean fixture: continue

```sh
python examples/quality-gate/gate.py examples/orders.good.csv --contract examples/orders.contract.json
```

Expected exit code **0** and message:

```text
CONTINUE: complete, clean export (simulated import)
```

TableGuard's actual report is `status: "passed"`, `complete: true`,
three scanned records, zero violations. Put the real import (or a
success-dependent workflow job) after this gate, not before it.

## 2. Corrupted fixture: block

```sh
python examples/quality-gate/gate.py examples/orders.bad.csv --contract examples/orders.contract.json
```

Expected exit code **1** and `STOP: contract violations`. The fictional bad
export has nine violations in four of five records. No import runs.

## 3. Operational failure or incomplete scan: block

Use the same clean fixture with a deliberately low scan limit:

```sh
python examples/quality-gate/gate.py examples/orders.good.csv --contract examples/orders.contract.json --max-rows 1
```

Expected exit code **2** and `STOP: operational error or incomplete/invalid result`.
The report has `status: "error"` and `complete: false`; it is not evidence that
the remaining rows are valid. Missing or unreadable files and invalid contracts
can instead produce exit 2 without a JSON report. The gate fails closed in that
case, too. TableGuard may also return exit 1 with an incomplete report (e.g.,
when incompatible headers prevent row validation); that is still a block.

On Linux/macOS, inspect the exit code immediately after each command using
`echo $?`. In Windows PowerShell, use `$LASTEXITCODE`; the same Python
commands work with forward slashes, or use `py -3` if `python` is unavailable.
In automation, use the actual exit code rather than matching console text.
Exit 1 means reject the data; exit 2 means stop and diagnose the operation.
Neither is a reason to import.

## Keep the diagnostic report private

The gate checks the JSON and exit code together. It requests counts-only
diagnostics (`--max-samples 0`) and leaves reports in memory unless asked to
save one. To inspect a fictional failure locally:

```sh
python examples/quality-gate/gate.py examples/orders.bad.csv --contract examples/orders.contract.json --report quality.local.json
```

The gate creates a new file rather than overwriting a prior report. Run again
with a different local filename or remove the old file after reviewing it.
Although `*.local.json` is ignored by Git in this repository, counts and
locations can still be sensitive. On real exports, choose a private output
directory with appropriately restrictive permissions, avoid committing reports
or uploading them as public CI artifacts, and keep their retention limited.
Do not share real source rows, contracts, or diagnostics in public issue
reports. This is a local validation pattern, not a guarantee of anonymization.

For more about report fields, see the [main README](../../README.md#automation-and-report-format).
