"""Run the synthetic PASS and COMPETENCES checks before staging a release."""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parents[1]
BACKEND_TESTS = (
    "backend/tests/test_pass_golden.py",
    "backend/tests/test_imt_parser.py",
    "backend/tests/test_integrations.py",
    "backend/tests/test_sync_control.py",
    "backend/tests/test_autonomous_sync_runtime.py",
)
POSTGRES_TEST = "test_partial_competences_restores_both_rankings_without_new_consent"
BACKEND_REQUIRED = {
    ("test_pass_golden", "test_pass_keeps_parent_and_weighted_average_across_pages"),
    ("test_pass_golden", "test_pass_rejects_truncated_report"),
    ("test_imt_parser", "test_competencies_parser_imports_official_titles_and_attempted_credits"),
    ("test_imt_parser", "test_competencies_parser_ignores_rows_hidden_by_the_official_ui"),
    ("test_integrations", "test_competencies_api_uses_csrf_bearer_and_current_student_only"),
    ("test_sync_control", "test_manual_sync_recovers_official_metadata_for_new_ue"),
    ("test_sync_control", "test_partial_official_import_keeps_prior_values_and_reports_source_status"),
    ("test_autonomous_sync_runtime", "test_manual_sync_renews_hub_with_the_consented_credential[False]"),
    ("test_autonomous_sync_runtime", "test_manual_sync_renews_hub_with_the_consented_credential[True]"),
}
POSTGRES_REQUIRED = {
    ("test_leaderboard_partial_sync", f"{POSTGRES_TEST}[{variant}]")
    for variant in ("worker", "legacy-repair")
}


def tests_passed(report: Path, required: set[tuple[str, str]]) -> bool:
    try:
        cases = ElementTree.parse(report).findall(".//testcase")
    except (OSError, ElementTree.ParseError):
        return False
    observed = {
        (case.get("classname", "").rsplit(".", 1)[-1], case.get("name", "")) for case in cases
    }
    return required <= observed and all(
        case.find(status) is None for case in cases for status in ("failure", "error", "skipped")
    )


def main() -> int:
    environment = os.environ.copy()
    environment["PYTHONPATH"] = str(ROOT / "backend")
    environment["PYTEST_ADDOPTS"] = ""
    environment["PYTHONDONTWRITEBYTECODE"] = "1"
    pytest_options = ("-o", "addopts=", "-q")
    checks = (
        (
            "PASS and COMPETENCES",
            ("-m", "pytest", *pytest_options, "-p", "no:cacheprovider", *BACKEND_TESTS),
            BACKEND_REQUIRED,
        ),
        (
            "PostgreSQL ranking",
            ("scripts/test_postgres_local.py", *pytest_options, "-k", POSTGRES_TEST),
            POSTGRES_REQUIRED,
        ),
    )
    with tempfile.TemporaryDirectory(prefix="imtegrale-academic-") as directory:
        for index, (label, arguments, required) in enumerate(checks):
            report = Path(directory) / f"{index}.xml"
            print(f"Academic qualification: {label}", flush=True)
            result = subprocess.run(
                [sys.executable, *arguments, f"--junitxml={report}"], cwd=ROOT, env=environment, check=False
            )
            if result.returncode:
                print(f"Academic qualification failed: {label} ({result.returncode})", file=sys.stderr)
                return result.returncode if result.returncode > 0 else 128 - result.returncode
            if not tests_passed(report, required):
                print(f"Academic qualification incomplete: {label}", file=sys.stderr)
                return 1
    print("Academic qualification passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
