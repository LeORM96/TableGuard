"""Portable pre-import gate example; no import or network calls are performed."""
import argparse
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", type=Path, help="CSV to check")
    parser.add_argument("--contract", type=Path, required=True)
    parser.add_argument("--report", type=Path, help="New local JSON report path (optional)")
    parser.add_argument("--max-rows", type=int, help="Optional TableGuard row limit")
    args = parser.parse_args()

    try:
        command = [
            sys.executable, "-m", "tableguard", str(args.csv.resolve()),
            "--contract", str(args.contract.resolve()), "--max-samples", "0",
        ]
        if args.max_rows is not None:
            command.extend(["--max-rows", str(args.max_rows)])
        result = subprocess.run(
            command, cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
        )
        report = json.loads(result.stdout)
    except (OSError, RuntimeError, UnicodeError, json.JSONDecodeError):
        print("STOP: no usable report (operational error)", file=sys.stderr)
        return 2

    if (
        not isinstance(report, dict)
        or type(report.get("report_version")) is not int
        or report["report_version"] != 1
        or type(report.get("violation_count")) is not int
        or report["violation_count"] < 0
    ):
        print("STOP: unsupported report", file=sys.stderr)
        return 2

    if args.report:
        try:
            # Exclusive creation avoids accidentally replacing an earlier diagnosis.
            with args.report.open("x", encoding="utf-8") as stream:
                json.dump(report, stream, indent=2)
                stream.write("\n")
        except OSError:
            print("STOP: unable to save a new local report", file=sys.stderr)
            return 2

    if (
        result.returncode == 0
        and report.get("status") == "passed"
        and report.get("complete") is True
        and report.get("violation_count") == 0
    ):
        print("CONTINUE: complete, clean export (simulated import)")
        # In a real pipeline, run the next import step only here.
        return 0

    if result.returncode == 1 and report.get("status") == "failed":
        if report.get("complete") is True:
            print("STOP: contract violations", file=sys.stderr)
        else:
            print("STOP: contract violations, incomplete scan", file=sys.stderr)
        return 1

    print("STOP: operational error or incomplete/invalid result", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
