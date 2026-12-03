# Capstone Deliverables Manifest

This manifest maps the submission requirements directly to repository paths and identifies the one large artifact that must remain local rather than being committed to Git.

## 1. Code & Analysis

| Checklist item | Required artifact | Status / notes |
|---|---|---|
| One-command orchestrator | `main.py`, `scripts/pipeline_runner.py` | Runs input preflight, regression tests, raw profiling, cleaning, validation, EDA/statistics, chart and report generation, notebook execution, and final checks in a single run. |
| Pipeline configuration | `config/pipeline.json` | Central configuration for source/target paths, chunk size, test execution, notebook timeout, log path and resource-sampling interval. |
| Jupyter Notebook | `notebooks/capstone-eda.ipynb` | The orchestrator restarts and executes this notebook after regenerating the current analysis artifacts. A successful run saves execution counts, result tables, 13 generated chart outputs, statistical results and interpretations after each A–H section; the final checker rejects a notebook without those outputs. |
| Reusable cleaning script | `scripts/data_cleaning.py` | Modular, chunk-based cleaning and transformation pipeline with configurable input, output, profile, and chunk size. |
| Cleaned dataset | `data/processed/ecommerce-transactions-cleaned.csv` | Generated locally by the cleaning script. Intentionally excluded from Git because it is a large transaction-level export; include the local file in the final submission through the approved submission channel. |

## 2. Documentation

| Checklist item | Required artifact | Required length |
|---|---|---:|
| Data Cleaning Report | `reports/data-cleaning-report.pdf` | 2–3 pages |
| Exploratory Data Analysis Report | `reports/eda-report.pdf` | 5–7 pages |
| Executive Summary | `reports/executive-summary.pdf` | 1 page |

The one-command runner regenerates the PDFs, executes and saves the notebook, then checks the final page counts. Full row-level cleaning decisions and rationales remain available in `data/processed/cleaning_decision_log.csv`.

## 3. Visualizations

The EDA script generates 13 publication-ready PNG charts, grouped under `visualizations/`:

- `return_analysis/`: category and state return rates, return reasons, seller-rating association.
- `delivery_analysis/`: delivery duration by buyer state.
- `payment_analysis/`: payment-mode distribution, including Unknown.
- `regional_analysis/`: revenue by state.
- `category_analysis/`: revenue by product category.
- `customer_analysis/`: historical customer-revenue (CLV proxy) by segment.
- `time_series/`: monthly and annual revenue, monthly seasonality, weekday/weekend AOV.

See `visualizations/README.md` for the chart index. Delivery within seven days is a proxy only; the source has no promised delivery date or SLA.

## 4. Code Quality & Reproducibility

- The supported submission command is `python main.py --input data/raw/ecommerce-transactions-raw.csv`; no manual stage-to-stage intervention is required.
- `execution_summary.json` records raw/cleaned rows, data-quality pass status, generated reports/charts, notebook execution/table/chart counts, stage timings, total runtime and peak process-tree resident memory.
- `logs/pipeline-*.log` captures timestamped stage events and child-process output.
- The runner executes the notebook with a fresh kernel and saves code-cell execution counts, rendered result tables and generated chart outputs; errors, missing charts/tables or a non-passing validation block successful completion.
- The CI workflow compiles the Python entrypoint/scripts/tests, validates notebook JSON and runs the cleaning plus runner preflight tests.
- Cleaning is chunk-based and does not require loading the full raw source into memory at once.
- File paths are documented and exposed as command-line arguments where appropriate.
- The EDA sampling operation uses a fixed `random_state=42`; cleaning and audit transformations are deterministic.
- Scripts validate required inputs, raise clear file/validation errors, and preserve audit outputs for edge cases.
- Regression tests are in `tests/test_cleaning_pipeline.py` and `tests/test_pipeline_runner.py` (eight tests total).
- The output validator checks schema, transaction uniqueness, arithmetic/ranges, chronology, flags, and reconciliation.
- Dependencies, including JupyterLab for notebook execution, are listed in `requirements.txt`.

Run the complete submission build from the repository root:

```bash
python -m pip install -r requirements.txt
python main.py --input data/raw/ecommerce-transactions-raw.csv
```

For notebook-only inspection after a successful run, open `notebooks/capstone-eda.ipynb` and inspect the saved outputs. To rebuild interactively, use **Kernel → Restart Kernel and Run All**.

The regression suite currently contains eight tests covering cleaning rules, shared date parsing, configuration and input preflight. CI compiles the Python entrypoint/scripts/tests and validates notebook JSON before running the tests. The full dataset output-validation report is regenerated locally after the cleaned export is rebuilt; the deliverables checker requires every reported validation check to pass.

## 5. Repository

The repository contains the required folders and supporting files:

```text
.
├── .gitignore
├── README.md
├── DELIVERABLES.md
├── main.py
├── execution_summary.json
├── config/
│   └── pipeline.json
├── requirements.txt
├── data/
│   ├── raw/                 # supplied source CSV; excluded from Git
│   ├── processed/           # local cleaned export and audit artifacts
│   └── analysis/            # generated business-question summaries
├── notebooks/
│   └── capstone-eda.ipynb
├── reports/
│   ├── data-cleaning-report.pdf
│   ├── eda-report.pdf
│   └── executive-summary.pdf
├── scripts/
│   ├── pipeline_runner.py
│   ├── check_deliverables.py
│   ├── date_utils.py
│   ├── audit_dataset_spec.py
│   ├── data_cleaning.py
│   ├── validate_outputs.py
│   ├── eda_analysis.py
│   └── build_reports.py
├── tests/
│   ├── test_cleaning_pipeline.py
│   └── test_pipeline_runner.py
└── visualizations/
```

`.gitignore` excludes `data/raw/`, the large cleaned transaction CSV, compressed CSV exports, Parquet/Feather files, and local runtime artifacts. Small aggregated analysis tables, report PDFs, code, and documentation remain version-controlled.

## 6. Required execution order

Run these commands from the repository root after placing the supplied raw CSV at `data/raw/ecommerce-transactions-raw.csv`:

```bash
python scripts/audit_dataset_spec.py --input data/raw/ecommerce-transactions-raw.csv
python -m unittest discover -s tests -v
python scripts/data_cleaning.py --input data/raw/ecommerce-transactions-raw.csv --output data/processed/ecommerce-transactions-cleaned.csv --profile data/processed/cleaning_profile.json
python scripts/validate_outputs.py
python scripts/eda_analysis.py --cleaned data/processed/ecommerce-transactions-cleaned.csv --profile data/processed/cleaning_profile.json --outdir .
python scripts/build_reports.py
python scripts/check_deliverables.py
```

Alternatively, open `notebooks/capstone-eda.ipynb` in JupyterLab and run all cells. The notebook executes the same ordered pipeline by default. Set `RUN_PIPELINE = False` only when inspecting already-generated outputs.

## 7. Measurement boundaries

Every brief question remains represented in the coverage register. The pipeline reports a supported measure, a clearly labelled proxy/scenario, or a specific unavailable-data reason. Examples of unavailable measures include contractual on-time delivery (no promised date/SLA), actual market penetration (no population denominator), gross profit (no cost-of-goods field), actual distance (no route/km field), festival attribution (no campaign/festival calendar), delay root cause (no carrier/exception reason), and negative-shipping refund classification (no linked adjustment ID).

Regional revenue and AOV use the assignment's required formula `final_price × quantity × 1.18` as the primary D1/D2 measure. The overall and category-level revenue measures use the cleaner's category-specific inferred GST convention; regional outputs retain those GST-based figures as a separately labelled comparison. The recommendation register contains five quantified scenarios, while the one-page executive summary presents the top three. The Better Price Found impact is estimated using category-average refund per return because reason-specific refund totals are unavailable. The portfolio-wide one-percentage-point return-reduction scenario overlaps category-level return scenarios and must not be added to them. Historical three-year customer revenue is labelled a historical CLV proxy, and the 20% COD shift is a cost-avoidance scenario rather than realized savings.
