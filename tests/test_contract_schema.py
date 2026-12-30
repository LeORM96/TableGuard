"""Check the editor schema and fictional fixtures against the engine."""
import copy
import io
import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

from tableguard.engine import COLUMN_KEYS, TOP_KEYS, TYPES, ContractError, load_contract

try:
    from jsonschema import Draft202012Validator
except ImportError:
    Draft202012Validator = None

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = ROOT / "schemas" / "contract-v1.schema.json"
FIXTURES = Path(__file__).with_name("data") / "contracts"
# Include ECMAScript/Python whitespace differences and ordinary blank/nonblank cases.
NONBLANK_CASES = (
    ("", False), (" ", False), ("\t\r\n", False),
    ("\u001c", False), ("\u0085", False), ("\u00a0", False),
    ("\u3000", False), ("\u001c\u0085\u3000", False),
    ("\ufeff", True), ("\u200b", True), ("\u180e", True),
    ("\u001c\ufeff\u0085", True), ("\u3000demo\t", True),
    ("\U0001f600", True),
)


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def contract_with_nonblank_values(value):
    return {
        "version": 1,
        "columns": [
            {"name": "record_id", "type": "string"},
            {"name": value, "type": "string", "enum": [value]},
        ],
        "unique_keys": [[value]],
    }


class ContractSchemaTests(unittest.TestCase):
    def test_nonblank_pattern_matches_python_strip(self):
        pattern = re.compile(read_json(SCHEMA)["$defs"]["nonblank"]["pattern"])
        # Check every code point, including whitespace ranges and adjacent values.
        for codepoint in range(0x110000):
            value = chr(codepoint)
            if bool(pattern.search(value)) != bool(value.strip()):
                self.fail(f"Nonblank pattern disagrees with str.strip() at U+{codepoint:04X}")
        for value, expected in NONBLANK_CASES:
            with self.subTest(value=repr(value)):
                self.assertEqual(bool(pattern.search(value)), expected)

    @unittest.skipUnless(shutil.which("node"), "Install optional Node.js for ECMAScript regex validation")
    def test_nonblank_pattern_in_ecmascript(self):
        pattern = read_json(SCHEMA)["$defs"]["nonblank"]["pattern"]
        values = [value for value, _ in NONBLANK_CASES]
        result = subprocess.run(
            [shutil.which("node"), "-e",
             "const {pattern, values} = JSON.parse(require('fs').readFileSync(0, 'utf8'));"
             "const regex = new RegExp(pattern);"
             "console.log(JSON.stringify(values.map(value => regex.test(value))));"],
            input=json.dumps({"pattern": pattern, "values": values}),
            capture_output=True, text=True, encoding="utf-8", check=True, timeout=30,
        )
        self.assertEqual(json.loads(result.stdout), [expected for _, expected in NONBLANK_CASES])

    def test_engine_nonblank_values(self):
        for value, expected in NONBLANK_CASES:
            with self.subTest(value=repr(value)):
                contract = io.StringIO(json.dumps(contract_with_nonblank_values(value)))
                if expected:
                    load_contract(contract)
                else:
                    with self.assertRaises(ContractError):
                        load_contract(contract)

    def test_schema_options_match_engine(self):
        schema = read_json(SCHEMA)
        column = schema["$defs"]["column"]
        self.assertEqual(set(schema["properties"]), TOP_KEYS)
        self.assertEqual(set(column["properties"]), COLUMN_KEYS)
        self.assertEqual(set(column["properties"]["type"]["enum"]), TYPES)
        self.assertFalse(schema["additionalProperties"])
        self.assertFalse(column["additionalProperties"])

    def test_engine_fixture_expectations(self):
        for path in (ROOT / "examples" / "orders.contract.json", FIXTURES / "schema-valid.json"):
            with self.subTest(path=path.name), path.open(encoding="utf-8") as stream:
                load_contract(stream)
        with (FIXTURES / "schema-invalid.json").open(encoding="utf-8") as stream:
            with self.assertRaises(ContractError):
                load_contract(stream)


@unittest.skipIf(Draft202012Validator is None, "Install optional jsonschema for schema validation")
class Draft202012Tests(unittest.TestCase):
    def setUp(self):
        schema = read_json(SCHEMA)
        Draft202012Validator.check_schema(schema)
        self.validator = Draft202012Validator(schema)

    def test_valid_examples(self):
        for path in (ROOT / "examples" / "orders.contract.json", FIXTURES / "schema-valid.json"):
            with self.subTest(path=path.name):
                self.validator.validate(read_json(path))

    def test_nonblank_values(self):
        for value, expected in NONBLANK_CASES:
            with self.subTest(value=repr(value)):
                self.assertEqual(
                    self.validator.is_valid(contract_with_nonblank_values(value)), expected)
                # Isolate the other uses of the shared definition from column-name rejection.
                for change in ({"unique_keys": [[value]]},
                               {"columns": [{"name": "record_id", "type": "string", "enum": [value]}]}):
                    contract = {"version": 1, "columns": [{"name": "record_id", "type": "string"}]}
                    contract.update(change)
                    self.assertEqual(self.validator.is_valid(contract), expected)

    def test_rejects_invalid_fixture(self):
        self.assertFalse(self.validator.is_valid(read_json(FIXTURES / "schema-invalid.json")))

    def test_rejects_structural_mistakes(self):
        valid = {"version": 1, "columns": [{"name": "demo", "type": "string"}]}
        root_changes = [
            {"version": True}, {"version": 2}, {"columns": []}, {"columns": {}},
            {"allow_extra_columns": 1}, {"extra": True}, {"unique_keys": [[]]},
            {"unique_keys": [["demo", "demo"]]}, {"unique_keys": ["demo"]},
        ]
        for change in root_changes:
            with self.subTest(change=change):
                self.assertFalse(self.validator.is_valid(dict(valid, **change)))

        column_changes = [
            {"name": "  "}, {"name": 5}, {"type": "float"}, {"nullable": 0},
            {"required_column": "yes"}, {"enum": []}, {"enum": ["   "]},
            {"enum": [1]}, {"min_length": -1}, {"max_length": 1048577},
            {"min_length": 1.5}, {"min": 1}, {"unexpected": True},
            {"type": "integer", "min": "1"}, {"type": "number", "max": True},
            {"type": "date", "min_length": 2},
        ]
        for change in column_changes:
            with self.subTest(change=change):
                modified = copy.deepcopy(valid)
                modified["columns"][0].update(change)
                self.assertFalse(self.validator.is_valid(modified))

    def test_cross_field_rules_remain_engine_checks(self):
        row = {"name": "demo", "type": "integer", "min": 4, "max": 1}
        reversed_range = {"version": 1, "columns": [row]}
        self.validator.validate(reversed_range)
        with self.assertRaises(ContractError):
            load_contract(io.StringIO(json.dumps(reversed_range)))
