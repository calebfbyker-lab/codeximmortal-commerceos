import copy
import json
import unittest
from pathlib import Path
from jsonschema import Draft202012Validator, FormatChecker

ROOT = Path(__file__).resolve().parents[2]

class AdaptedContracts(unittest.TestCase):
    pass

def materialize(case):
    name = case["schema"]
    value = json.loads((ROOT / "contracts" / "examples" / (name + ".json")).read_text())
    mutation = case["mutation"]
    if mutation == "none":
        return value
    if mutation == "unknown_field":
        value["unexpected"] = True
    elif mutation == "missing_version":
        value.pop("schema_version")
    elif mutation == "unsafe_state":
        if name == "offer": value["approval_reference"] = None
        elif name == "order": value["payment_verification"] = None
        elif name == "entitlement": value["jobs_reserved"] = -1
        elif name == "job": value["status"] = "delivered"
        elif name == "readiness-evidence": value["status"] = "passed"
        elif name == "governance-compatibility": value["governance_reference"]["executed"] = True
        else: raise ValueError("Unknown schema for mutation")
    elif mutation == "premature_receipt" and name == "job":
        value["receipt"] = {"receipt_id": "fixture-receipt", "job_id": value["job_id"], "release_commit": value["release_commit"], "delivered_at": value["created_at"], "artifacts": [{"artifact_id": "fixture-artifact", "sha256": "0" * 64, "size_bytes": 1, "media_type": "application/json", "expires_at": "2026-10-10T22:52:00Z"}]}
    else:
        raise ValueError("Unknown mutation")
    return value

def make_test(case):
    def test(self):
        schema = json.loads((ROOT / "contracts" / (case["schema"] + ".schema.json")).read_text())
        Draft202012Validator.check_schema(schema)
        errors = list(Draft202012Validator(schema, format_checker=FormatChecker()).iter_errors(materialize(case)))
        self.assertEqual(not errors, case["expected_valid"], str(errors))
    return test

cases = json.loads((ROOT / "tests" / "contracts" / "adapted-cases.json").read_text())
if len(cases) != 25:
    raise ValueError("Expected 25 contract cases")
for index, case in enumerate(cases):
    setattr(AdaptedContracts, "test_%02d_%s_%s" % (index, case["schema"].replace("-", "_"), case["mutation"]), make_test(case))

if __name__ == "__main__":
    unittest.main()
