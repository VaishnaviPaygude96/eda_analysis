#!/usr/bin/env python3
"""One-command capstone pipeline, including executed notebook generation."""
from __future__ import annotations
import argparse
import csv
import json
import logging
import os
import platform
import subprocess
import sys
import threading
import time
from datetime import datetime
from pathlib import Path

import psutil
import nbformat
from nbclient import NotebookClient

ROOT = Path(__file__).resolve().parents[1]


def safe_console_text(value, encoding=None):
    """Render text safely on legacy Windows consoles without losing log output."""
    encoding = encoding or getattr(sys.stdout, "encoding", None) or "utf-8"
    return str(value).encode(encoding, errors="backslashreplace").decode(encoding)


class MemorySampler:
    def __init__(self, interval=0.5):
        self.interval = max(0.1, float(interval))
        self.root = psutil.Process(os.getpid())
        self.peak = 0
        self.stop_event = threading.Event()
        self.thread = threading.Thread(target=self.sample, daemon=True)

    def sample(self):
        while not self.stop_event.is_set():
            total = 0
            try:
                for proc in [self.root, *self.root.children(recursive=True)]:
                    try:
                        total += proc.memory_info().rss
                    except (psutil.NoSuchProcess, psutil.AccessDenied):
                        pass
                self.peak = max(self.peak, total)
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                pass
            self.stop_event.wait(self.interval)

    def start(self):
        self.thread.start()

    def close(self):
        self.stop_event.set()
        self.thread.join(timeout=2)

    @property
    def peak_mib(self):
        return round(self.peak / (1024 ** 2), 2)


def resolve(root, value):
    path = Path(value).expanduser()
    return (path if path.is_absolute() else root / path).resolve()


def check_input(path):
    if not path.is_file():
        raise FileNotFoundError(
            f"Raw CSV not found: {path}. Put it at data/raw/ecommerce-transactions-raw.csv "
            "or pass --input <file>."
        )
    if path.stat().st_size == 0:
        raise ValueError(f"Raw CSV is empty: {path}")
    try:
        with path.open("r", encoding="utf-8-sig", newline="") as handle:
            header = next(csv.reader(handle))
    except Exception as exc:
        raise ValueError(f"Unable to read CSV header: {exc}") from exc
    required = {"transaction_id", "user_id", "product_price", "final_price", "transaction_date", "return_flag"}
    missing = sorted(required - set(header))
    if missing:
        raise ValueError("Missing required columns: " + ", ".join(missing))
    return {
        "path": str(path),
        "size_bytes": path.stat().st_size,
        "size_mib": round(path.stat().st_size / (1024 ** 2), 2),
        "column_count": len(header),
        "required_columns_present": True
    }


class Runner:
    def __init__(self, args):
        self.args = args
        self.config_path = resolve(ROOT, args.config)
        self.config = json.loads(self.config_path.read_text(encoding="utf-8"))
        self.paths = self.config["paths"]
        self.options = self.config.get("pipeline", {})
        self.raw = resolve(ROOT, args.input or self.paths["raw_csv"])
        self.cleaned = resolve(ROOT, self.paths["cleaned_csv"])
        self.profile = resolve(ROOT, self.paths["cleaning_profile"])
        self.processed = resolve(ROOT, self.paths["processed_dir"])
        self.notebook = resolve(ROOT, self.paths["notebook"])
        self.log_dir = resolve(ROOT, self.paths["log_dir"])
        self.summary_path = resolve(ROOT, self.paths["execution_summary"])
        self.chunksize = int(self.options.get("chunksize", 100000))
        self.timeout = int(self.options.get("notebook_timeout_seconds", 3600))
        self.stage_times = {}
        self.start_time = datetime.now().astimezone()
        self.clock = time.perf_counter()
        self.sampler = MemorySampler(self.config.get("runtime", {}).get("resource_sample_interval_seconds", 0.5))
        self.log_dir.mkdir(parents=True, exist_ok=True)
        self.processed.mkdir(parents=True, exist_ok=True)
        self.log_path = self.log_dir / f"pipeline-{datetime.now().strftime('%Y%m%d-%H%M%S')}.log"
        self.logger = logging.getLogger("capstone.pipeline")
        self.logger.setLevel(logging.INFO)
        self.logger.handlers.clear()
        fmt = logging.Formatter("%(asctime)s | %(levelname)s | %(message)s")
        for handler in [logging.FileHandler(self.log_path, encoding="utf-8"), logging.StreamHandler(sys.stdout)]:
            handler.setFormatter(fmt)
            self.logger.addHandler(handler)
        self.logger.propagate = False
        self.input_info = {}
        self.notebook_stats = {}

    def stage(self, label, action):
        self.logger.info("========== %s: START =========", label)
        start = time.perf_counter()
        result = action()
        seconds = round(time.perf_counter() - start, 3)
        self.stage_times[label] = seconds
        self.logger.info("========== %s: PASS (%.3f seconds) =========", label, seconds)
        return result

    def command(self, label, arguments):
        cmd = [sys.executable, "-u", *map(str, arguments)]
        self.logger.info("COMMAND: %s", subprocess.list2cmdline(cmd))
        child_env = os.environ.copy()
        # Child scripts may emit ₹ and other Unicode characters. Force a
        # consistent UTF-8 subprocess stream, then escape only characters that
        # the parent Windows console cannot represent.
        child_env["PYTHONIOENCODING"] = "utf-8"
        process = subprocess.Popen(
            cmd, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True, encoding="utf-8", errors="replace", bufsize=1,
            env=child_env
        )
        assert process.stdout is not None
        for line in process.stdout:
            safe_line = safe_console_text(line)
            print(safe_line, end="", flush=True)
            self.logger.info("[%s] %s", label, safe_line.rstrip())
        code = process.wait()
        if code != 0:
            raise RuntimeError(f"{label} failed with exit code {code}. Review {self.log_path}")
        return code

    def execute_notebook(self):
        if not self.notebook.is_file():
            raise FileNotFoundError(f"Notebook not found: {self.notebook}")
        nb = nbformat.read(self.notebook, as_version=4)
        code_cells = [cell for cell in nb.cells if cell.cell_type == "code"]
        if not code_cells:
            raise RuntimeError("Notebook has no executable code cells.")
        # Give both the notebook kernel and its root-discovery cell an explicit
        # repository location. The process cwd is also passed to execute() below.
        old_skip = os.environ.get("CAPSTONE_SKIP_PIPELINE")
        old_root = os.environ.get("CAPSTONE_REPO_ROOT")
        os.environ["CAPSTONE_SKIP_PIPELINE"] = "1"
        os.environ["CAPSTONE_REPO_ROOT"] = str(ROOT)
        try:
            kernel_name = nb.metadata.get("kernelspec", {}).get("name", "python3")
            client = NotebookClient(
                nb, timeout=self.timeout, kernel_name=kernel_name,
                resources={"metadata": {"path": str(ROOT)}},
                allow_errors=False
            )
            result = client.execute(cwd=str(ROOT))
        finally:
            if old_skip is None:
                os.environ.pop("CAPSTONE_SKIP_PIPELINE", None)
            else:
                os.environ["CAPSTONE_SKIP_PIPELINE"] = old_skip
            if old_root is None:
                os.environ.pop("CAPSTONE_REPO_ROOT", None)
            else:
                os.environ["CAPSTONE_REPO_ROOT"] = old_root

        errors, executed, images, tables, output_count = [], 0, 0, 0, 0
        for number, cell in enumerate(result.cells):
            if cell.cell_type != "code":
                continue
            if cell.execution_count is not None:
                executed += 1
            if not cell.source.strip():
                errors.append(f"Cell {number} is blank")
            for output in cell.get("outputs", []):
                output_count += 1
                if output.output_type == "error":
                    errors.append(f"Cell {number}: {output.get('ename')} {output.get('evalue')}")
                data = output.get("data", {})
                images += int("image/png" in data)
                html = data.get("text/html", "")
                if isinstance(html, list):
                    html = "".join(html)
                tables += int("<table" in str(html).lower())
        nbformat.write(result, self.notebook)
        if errors:
            raise RuntimeError("Notebook execution failed: " + "; ".join(errors[:8]))
        if executed != len(code_cells):
            raise RuntimeError(f"Notebook executed {executed}/{len(code_cells)} code cells.")
        if images < 13 or tables < 8:
            raise RuntimeError(f"Notebook output check failed: {images} chart outputs, {tables} HTML tables.")
        return {
            "code_cells_executed": executed,
            "code_cells_total": len(code_cells),
            "output_objects": output_count,
            "html_tables": tables,
            "embedded_charts": images,
            "errors": 0
        }

    def make_summary(self, status):
        profile = json.loads(self.profile.read_text(encoding="utf-8"))
        validation = json.loads((self.processed / "validation_report.json").read_text(encoding="utf-8"))
        metrics = json.loads((ROOT / "metrics.json").read_text(encoding="utf-8"))
        recs = json.loads((ROOT / "recommendations.json").read_text(encoding="utf-8"))
        elapsed = round(time.perf_counter() - self.clock, 3)
        return {
            "status": status,
            "started_at": self.start_time.isoformat(),
            "completed_at": datetime.now().astimezone().isoformat() if status == "SUCCESS" else None,
            "python_version": platform.python_version(),
            "platform": platform.platform(),
            "input": self.input_info,
            "outputs": {
                "cleaned_dataset": str(self.cleaned),
                "cleaning_profile": str(self.profile),
                "processed_audits": str(self.processed),
                "analysis_tables": str(ROOT / "data" / "analysis"),
                "visualizations": str(ROOT / "visualizations"),
                "reports": str(ROOT / "reports"),
                "executed_notebook": str(self.notebook),
                "metrics": str(ROOT / "metrics.json"),
                "recommendations": str(ROOT / "recommendations.json"),
                "execution_summary": str(self.summary_path)
            },
            "raw_rows": profile.get("row_count_raw"),
            "cleaned_rows": profile.get("rows_written_cleaned"),
            "duplicate_transaction_ids_removed": profile.get("duplicate_transaction_ids_removed"),
            "unique_customers": metrics.get("unique_customers"),
            "return_rate": metrics.get("return_rate"),
            "revenue_incl_gst_total_inr": metrics.get("revenue_incl_gst_total"),
            "validation": {
                "all_checks_passed": validation.get("all_checks_passed"),
                "passed": sum(bool(x) for x in validation.get("checks_passed", {}).values()),
                "total": len(validation.get("checks_passed", {}))
            },
            "recommendation_scenarios": len(recs),
            "chart_files": len(list((ROOT / "visualizations").rglob("*.png"))),
            "reports": [str(p.relative_to(ROOT)) for p in sorted((ROOT / "reports").glob("*.pdf"))],
            "notebook_execution": self.notebook_stats,
            "stage_runtime_seconds": self.stage_times,
            "total_runtime_seconds": elapsed,
            "total_runtime_minutes": round(elapsed / 60, 2),
            "peak_process_tree_rss_mib": self.sampler.peak_mib,
            "execution_log": str(self.log_path),
            "final_deliverables_check": "PASS" if status == "SUCCESS" else "PENDING"
        }

    def run(self):
        self.sampler.start()
        try:
            self.input_info = self.stage("Input validation", lambda: check_input(self.raw))
            if self.chunksize <= 0:
                raise ValueError("Configured chunksize must be positive.")
            if self.options.get("run_regression_tests", True):
                self.stage("Regression tests", lambda: self.command(
                    "Regression tests", ["-m", "unittest", "discover", "-s", "tests", "-v"]
                ))
            self.stage("Raw data profiling", lambda: self.command(
                "Raw data profiling", ["scripts/audit_dataset_spec.py", "--input", self.raw,
                                       "--outdir", self.processed, "--chunksize", self.chunksize]
            ))
            self.stage("Cleaning and transformation", lambda: self.command(
                "Cleaning", ["scripts/data_cleaning.py", "--input", self.raw,
                             "--output", self.cleaned, "--profile", self.profile,
                             "--chunksize", self.chunksize]
            ))
            self.stage("Quality validation", lambda: self.command("Quality validation", ["scripts/validate_outputs.py"]))
            validation = json.loads((self.processed / "validation_report.json").read_text(encoding="utf-8"))
            if not validation.get("all_checks_passed", False):
                failed = [key for key, ok in validation.get("checks_passed", {}).items() if not ok]
                raise RuntimeError("Quality validation failed: " + ", ".join(failed))
            self.stage("EDA and statistical tests", lambda: self.command(
                "EDA", ["scripts/eda_analysis.py", "--cleaned", self.cleaned,
                        "--profile", self.profile, "--outdir", ROOT]
            ))
            self.stage("PDF report generation", lambda: self.command("Reports", ["scripts/build_reports.py"]))
            if not self.options.get("execute_notebook", True):
                raise RuntimeError("Notebook execution is mandatory for a submission-ready pipeline.")
            self.notebook_stats = self.stage("Notebook restart-and-run-all", self.execute_notebook)

            write_json(self.summary_path, self.make_summary("FINAL_VALIDATION_PENDING"))
            self.stage("Final deliverables validation", lambda: self.command(
                "Deliverables", ["scripts/check_deliverables.py"]
            ))
            summary = self.make_summary("SUCCESS")
            write_json(self.summary_path, summary)
            self.logger.info(
                "PIPELINE SUCCESS | rows=%s | charts=%s | notebook cells=%s | %.2f min | peak RSS %.2f MiB",
                summary["cleaned_rows"], summary["chart_files"],
                summary["notebook_execution"]["code_cells_executed"],
                summary["total_runtime_minutes"], summary["peak_process_tree_rss_mib"]
            )
            print("\nCAPSTONE PIPELINE: SUCCESS")
            print(json.dumps(summary, indent=2, ensure_ascii=False))
            return summary
        except Exception:
            self.logger.exception("PIPELINE FAILED")
            # Preserve a diagnostic summary when the data/EDA stages completed
            # but a later stage (for example notebook execution) failed.
            summary_inputs = [
                self.profile,
                self.processed / "validation_report.json",
                ROOT / "metrics.json",
                ROOT / "recommendations.json",
            ]
            if all(path.is_file() for path in summary_inputs):
                try:
                    write_json(self.summary_path, self.make_summary("FAILED"))
                except Exception:
                    self.logger.exception("Could not write failure execution summary")
            raise
        finally:
            self.sampler.close()
            for handler in list(self.logger.handlers):
                handler.flush()
                handler.close()
                self.logger.removeHandler(handler)


def write_json(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(json.dumps(obj, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
    temp.replace(path)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Run the complete EDA capstone pipeline.")
    parser.add_argument("--input", help="Raw CSV path. Overrides config/pipeline.json.")
    parser.add_argument("--config", default="config/pipeline.json", help="Pipeline configuration file.")
    args = parser.parse_args(argv)
    try:
        runner = Runner(args)
        runner.run()
        return 0
    except Exception as exc:
        print(f"\nCAPSTONE PIPELINE: FAILED\n{exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
