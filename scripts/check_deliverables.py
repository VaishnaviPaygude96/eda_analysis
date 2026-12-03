#!/usr/bin/env python3
"""Verify the required capstone submission artifacts and PDF page limits."""
from __future__ import annotations

import json
import sys
from pathlib import Path

# Avoid UnicodeEncodeError on Windows consoles using legacy code pages such as
# cp1252 (the recommendation register includes the rupee symbol).
for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(errors="backslashreplace")

try:
    from pypdf import PdfReader
except ImportError as exc:
    raise SystemExit(
        "Missing dependency 'pypdf'. Run: python -m pip install -r requirements.txt"
    ) from exc

ROOT = Path(__file__).resolve().parents[1]
checks: list[tuple[str, bool, str]] = []


def record(label: str, passed: bool, detail: str) -> None:
    checks.append((label, bool(passed), detail))


required_files = [
    "README.md",
    ".gitignore",
    "requirements.txt",
    "DELIVERABLES.md",
    "main.py",
    "config/pipeline.json",
    "execution_summary.json",
    "notebooks/capstone-eda.ipynb",
    "scripts/pipeline_runner.py",
    "scripts/data_cleaning.py",
    "scripts/date_utils.py",
    "scripts/eda_analysis.py",
    "scripts/validate_outputs.py",
    "scripts/build_reports.py",
    "scripts/check_deliverables.py",
    "recommendations.json",
    "metrics.json",
    "data/analysis/business_question_coverage.csv",
    "data/processed/validation_report.json",
    "data/processed/cleaning_profile.json",
    "data/processed/dataset_spec_audit.json",
    "data/processed/dataset_description_claim_audit.csv",
    "data/processed/dataset_field_profile.csv",
    "data/processed/cleaning_decision_log.csv",
    "data/processed/data_quality_before_after.csv",
    "data/processed/data_quality_outliers_before_after.csv",
    "data/processed/ecommerce-transactions-cleaned.csv",
    "reports/data-cleaning-report.pdf",
    "reports/eda-report.pdf",
    "reports/executive-summary.pdf",
]
for relative in required_files:
    path = ROOT / relative
    record(f"File: {relative}", path.is_file(), "present" if path.is_file() else "missing")

required_dirs = ["data", "notebooks", "reports", "visualizations", "scripts"]
for relative in required_dirs:
    path = ROOT / relative
    record(f"Folder: /{relative}", path.is_dir(), "present" if path.is_dir() else "missing")

# The mission requires five to ten quantified recommendations.
recommendations_path = ROOT / "recommendations.json"
if recommendations_path.is_file():
    try:
        recommendations = json.loads(recommendations_path.read_text(encoding="utf-8"))
        valid_count = isinstance(recommendations, list) and 5 <= len(recommendations) <= 10
        quantified = (
            valid_count
            and all(
                all(key in item and str(item[key]).strip() for key in
                    ("recommendation", "evidence", "action", "impact_label"))
                and "₹" in str(item["impact_label"])
                for item in recommendations
            )
        )
        record(
            "Recommendations: 5–10 quantified scenarios",
            quantified,
            f"{len(recommendations)} scenario(s); each must include evidence, action and a ₹ impact"
            if isinstance(recommendations, list) else "recommendations.json must contain a list",
        )
    except (OSError, json.JSONDecodeError) as exc:
        record("Recommendations: valid JSON", False, str(exc))
else:
    record("Recommendations: 5–10 quantified scenarios", False, "recommendations.json is missing")

# Validate all 44 business-question mappings.
coverage_path = ROOT / "data/analysis/business_question_coverage.csv"
if coverage_path.is_file():
    try:
        import pandas as pd
        coverage = pd.read_csv(coverage_path)
        ids = coverage["question_id"].astype("string")
        unique_complete = len(coverage) == 44 and ids.nunique() == 44 and ids.notna().all()
        record("Business-question coverage: A–H", unique_complete,
               f"{len(coverage)} question rows; expected 44 unique question IDs")
    except Exception as exc:
        record("Business-question coverage: A–H", False, str(exc))
else:
    record("Business-question coverage: A–H", False, "coverage register is missing")

# Require the latest output-validation report to pass in full.
validation_path = ROOT / "data/processed/validation_report.json"
if validation_path.is_file():
    try:
        validation = json.loads(validation_path.read_text(encoding="utf-8"))
        passed = bool(validation.get("all_checks_passed")) and all(
            validation.get("checks_passed", {}).values()
        )
        record("Cleaned-data validation: all checks", passed,
               f"{sum(validation.get('checks_passed', {}).values())}/"
               f"{len(validation.get('checks_passed', {}))} checks passed")
    except (OSError, json.JSONDecodeError, AttributeError) as exc:
        record("Cleaned-data validation: all checks", False, str(exc))
else:
    record("Cleaned-data validation: all checks", False, "validation_report.json is missing")

# Raw audit and cleaner must agree on chronology counts because both use date_utils.py.
audit_path = ROOT / "data/processed/dataset_spec_audit.json"
profile_path = ROOT / "data/processed/cleaning_profile.json"
if audit_path.is_file() and profile_path.is_file():
    try:
        audit = json.loads(audit_path.read_text(encoding="utf-8"))
        profile = json.loads(profile_path.read_text(encoding="utf-8"))
        audit_anomalies = audit.get("raw_anomalies", {})
        profile_anomalies = profile.get("raw_anomalies", {})
        date_keys = ["delivery_before_transaction", "return_date_before_transaction"]
        comparisons = {
            key: (
                audit_anomalies.get(key),
                profile_anomalies.get(key),
                audit_anomalies.get(key) == profile_anomalies.get(key)
            )
            for key in date_keys
        }
        dates_match = all(
            value[0] is not None and value[1] is not None and value[2]
            for value in comparisons.values()
        )
        details = "; ".join(
            f"{key}: audit={values[0]}, cleaner={values[1]}"
            for key, values in comparisons.items()
        )
        record("Raw date chronology: audit/cleaner counts agree", dates_match, details)
    except (OSError, json.JSONDecodeError, AttributeError) as exc:
        record("Raw date chronology: audit/cleaner counts agree", False, str(exc))
else:
    record("Raw date chronology: audit/cleaner counts agree", False,
           "raw dataset audit or cleaning profile is missing")

# The one-command runner must leave a usable, successful execution summary.
summary_path = ROOT / "execution_summary.json"
if summary_path.is_file():
    try:
        summary = json.loads(summary_path.read_text(encoding="utf-8"))
        runtime_ok = (
            summary.get("status") == "FINAL_VALIDATION_PENDING"
            or summary.get("status") == "SUCCESS"
        ) and summary.get("total_runtime_seconds") is not None
        log_path = ROOT / summary.get("execution_log", "")
        record(
            "Pipeline execution summary and log",
            runtime_ok and bool(summary.get("execution_log")) and log_path.is_file(),
            f"status={summary.get('status')}; runtime={summary.get('total_runtime_seconds')}s; "
            f"log_present={log_path.is_file()}",
        )
    except (OSError, json.JSONDecodeError, TypeError) as exc:
        record("Pipeline execution summary and log", False, str(exc))
else:
    record("Pipeline execution summary and log", False, "execution_summary.json is missing")

# Notebook structure: valid JSON, narrative cells, executable stages, no saved outputs.
notebook_path = ROOT / "notebooks/capstone-eda.ipynb"
if notebook_path.is_file():
    try:
        notebook = json.loads(notebook_path.read_text(encoding="utf-8"))
        cells = notebook.get("cells", [])
        markdown_count = sum(cell.get("cell_type") == "markdown" for cell in cells)
        code_cells = [cell for cell in cells if cell.get("cell_type") == "code"]
        code_sources = "\n".join(
            "".join(cell.get("source", [])) for cell in code_cells
        )
        all_code_executed = all(cell.get("execution_count") is not None for cell in code_cells)
        no_empty_code_cells = all("".join(cell.get("source", [])).strip() for cell in code_cells)
        error_outputs = [
            output for cell in code_cells for output in cell.get("outputs", [])
            if output.get("output_type") == "error"
        ]
        chart_outputs = sum(
            1 for cell in code_cells for output in cell.get("outputs", [])
            if "image/png" in output.get("data", {})
        )
        html_table_outputs = sum(
            1 for cell in code_cells for output in cell.get("outputs", [])
            if "<table" in str(output.get("data", {}).get("text/html", "")).lower()
        )
        interpretation_count = sum(
            cell.get("cell_type") == "markdown"
            and "### Interpretation" in "".join(cell.get("source", []))
            for cell in cells
        )
        required_stages = [
            "audit_dataset_spec.py",
            "unittest",
            "data_cleaning.py",
            "validate_outputs.py",
            "eda_analysis.py",
            "build_reports.py",
        ]
        stages_present = all(stage in code_sources for stage in required_stages)
        narrative_present = markdown_count >= len(code_cells)
        record(
            "Notebook: valid end-to-end structure",
            notebook.get("nbformat") == 4 and bool(code_cells) and narrative_present and stages_present,
            f"{len(cells)} cells; {markdown_count} markdown; {len(code_cells)} code; "
            f"all pipeline stages present={stages_present}",
        )
        record(
            "Notebook: executed with saved outputs",
            all_code_executed and no_empty_code_cells and not error_outputs
            and chart_outputs >= 13 and html_table_outputs >= 8 and interpretation_count >= 8,
            f"executed cells={sum(cell.get('execution_count') is not None for cell in code_cells)}/{len(code_cells)}; "
            f"chart outputs={chart_outputs}; HTML table outputs={html_table_outputs}; "
            f"interpretations={interpretation_count}; errors={len(error_outputs)}",
        )
    except (OSError, json.JSONDecodeError, TypeError) as exc:
        record("Notebook: valid JSON", False, str(exc))

# PDF page counts are part of the explicit submission checklist.
pdf_limits = {
    "reports/data-cleaning-report.pdf": (2, 3),
    "reports/eda-report.pdf": (5, 7),
    "reports/executive-summary.pdf": (1, 1),
}
for relative, (minimum, maximum) in pdf_limits.items():
    path = ROOT / relative
    if not path.is_file():
        continue
    try:
        pages = len(PdfReader(str(path)).pages)
        ok = minimum <= pages <= maximum
        record(
            f"PDF pages: {relative}",
            ok,
            f"{pages} page(s); required {minimum}" + (f"–{maximum}" if maximum != minimum else ""),
        )
    except Exception as exc:  # Surface corrupt/encrypted/unreadable PDF files as a failed check.
        record(f"PDF pages: {relative}", False, f"could not read PDF: {exc}")

# The committed visualization index corresponds to 13 chart assets.
visualization_dir = ROOT / "visualizations"
chart_count = len(list(visualization_dir.rglob("*.png"))) if visualization_dir.is_dir() else 0
record("Visualizations: chart export", chart_count == 13, f"{chart_count} PNG chart(s); expected 13")

# The large source and cleaned transaction exports must remain out of Git.
gitignore_path = ROOT / ".gitignore"
if gitignore_path.is_file():
    ignore_text = gitignore_path.read_text(encoding="utf-8")
    raw_ignored = "/data/raw/" in ignore_text
    cleaned_ignored = "/data/processed/ecommerce-transactions-cleaned.csv" in ignore_text
    record(
        "Git ignore: transaction-level data",
        raw_ignored and cleaned_ignored,
        f"raw directory ignored={raw_ignored}; cleaned export ignored={cleaned_ignored}",
    )

failed = [item for item in checks if not item[1]]
for label, passed, detail in checks:
    print(f"[{'PASS' if passed else 'FAIL'}] {label}: {detail}")

print(f"\nDeliverables check: {len(checks) - len(failed)}/{len(checks)} passed.")
if failed:
    sys.exit(1)
