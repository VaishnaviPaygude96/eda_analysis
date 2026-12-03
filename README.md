<div align="center">

<h1>INDIAN E-COMMERCE ANALYTICS</h1>
<p><strong>From 2 million transactions to decision-ready business intelligence.</strong></p>
<p>A reproducible EDA and data-quality workspace for exploring transaction health, returns, regional performance, customer behaviour and revenue trends across Indian e-commerce.</p>

<p>
  <a href="https://github.com/Er-Ishan-Srivastav/EDA-Capstone-Indian-E-Commerce-Transaction-Analysis/actions/workflows/cleaning-regression.yml"><img src="https://img.shields.io/github/actions/workflow/status/Er-Ishan-Srivastav/EDA-Capstone-Indian-E-Commerce-Transaction-Analysis/cleaning-regression.yml?branch=main&label=CI%20checks&style=for-the-badge" alt="CI checks"></a>
  <img src="https://img.shields.io/badge/Python-3.10%2B-3776AB?style=for-the-badge&logo=python&logoColor=white" alt="Python 3.10+">
  <img src="https://img.shields.io/badge/Notebook-Executed-8A5CF6?style=for-the-badge&logo=jupyter&logoColor=white" alt="Executed notebook">
  <img src="https://img.shields.io/badge/Pipeline-Reproducible-16A34A?style=for-the-badge" alt="Reproducible pipeline">
</p>

<p>
  <a href="#dashboard">Dashboard</a> ·
  <a href="#key-findings">Key findings</a> ·
  <a href="#pipeline">Pipeline</a> ·
  <a href="#quick-start">Quick start</a> ·
  <a href="#deliverables">Deliverables</a> ·
  <a href="#measurement-guardrails">Methodology</a>
</p>

</div>

---

## Executive dashboard

The final published run processed the supplied source dataset and rebuilt the notebook, analytical outputs, visualizations and reports. The figures below are taken from the committed execution summary and analysis metrics.

<table>
  <tr>
    <td width="25%" align="center">
      <h2>2.03M</h2>
      <sub>RAW TRANSACTIONS</sub>
    </td>
    <td width="25%" align="center">
      <h2>2.00M</h2>
      <sub>CLEAN TRANSACTIONS</sub>
    </td>
    <td width="25%" align="center">
      <h2>481.9K</h2>
      <sub>UNIQUE CUSTOMERS</sub>
    </td>
    <td width="25%" align="center">
      <h2>15.03%</h2>
      <sub>RETURN RATE</sub>
    </td>
  </tr>
  <tr>
    <td width="25%" align="center">
      <h2>₹11.72B</h2>
      <sub>CATEGORY-GST REVENUE</sub>
    </td>
    <td width="25%" align="center">
      <h2>32 / 32</h2>
      <sub>QUALITY CHECKS PASSED</sub>
    </td>
    <td width="25%" align="center">
      <h2>13</h2>
      <sub>CHART EXPORTS</sub>
    </td>
    <td width="25%" align="center">
      <h2>4.52 min</h2>
      <sub>END-TO-END RUNTIME</sub>
    </td>
  </tr>
</table>

<p align="center"><sub>Analysis period: 01 Jan 2022 – 31 Dec 2024 · 30,000 duplicate transaction IDs removed · 44 business-question IDs covered · 5 recommendation scenarios</sub></p>

<p align="center">
  <img src="https://img.shields.io/badge/Notebook%20execution-24%2F24%20cells-success?style=flat-square" alt="24 of 24 notebook code cells executed">
  <img src="https://img.shields.io/badge/Notebook%20outputs-48%20tables-blue?style=flat-square" alt="48 HTML tables">
  <img src="https://img.shields.io/badge/Notebook%20charts-13-blueviolet?style=flat-square" alt="13 embedded charts">
  <img src="https://img.shields.io/badge/Deliverables-47%2F47%20passed-success?style=flat-square" alt="47 of 47 deliverable checks passed">
  <img src="https://img.shields.io/badge/Execution%20errors-0-success?style=flat-square" alt="Zero notebook execution errors">
</p>

> **Revenue metric note:** ₹11.72B is the category-specific inferred-GST total. The assignment-defined flat 18% calculation used for regional revenue and AOV comparisons is maintained separately; its total is approximately ₹12.30B. These are different calculation bases and should not be compared as though they were the same metric.

## Dashboard <a id="dashboard"></a>

A compact visual tour of the generated analytical views. Every chart is also available as a version-controlled PNG under the visualizations directory.

<table>
  <tr>
    <td width="50%">
      <strong>01 · Returns by category</strong><br>
      <a href="visualizations/return_analysis/01_return_rate_by_category.png"><img src="visualizations/return_analysis/01_return_rate_by_category.png" alt="Return rate by category" width="100%"></a>
    </td>
    <td width="50%">
      <strong>02 · Revenue by state</strong><br>
      <a href="visualizations/regional_analysis/06_revenue_by_state.png"><img src="visualizations/regional_analysis/06_revenue_by_state.png" alt="Revenue by state" width="100%"></a>
    </td>
  </tr>
  <tr>
    <td width="50%">
      <strong>03 · Monthly revenue trend</strong><br>
      <a href="visualizations/time_series/09_monthly_revenue.png"><img src="visualizations/time_series/09_monthly_revenue.png" alt="Monthly revenue trend" width="100%"></a>
    </td>
    <td width="50%">
      <strong>04 · Payment-mode mix</strong><br>
      <a href="visualizations/payment_analysis/05_payment_mode_mix.png"><img src="visualizations/payment_analysis/05_payment_mode_mix.png" alt="Payment mode mix" width="100%"></a>
    </td>
  </tr>
</table>

**Explore all 13 charts:** [Visualization index](visualizations/README.md) · [Return analysis](visualizations/return_analysis/) · [Delivery analysis](visualizations/delivery_analysis/) · [Regional analysis](visualizations/regional_analysis/) · [Category analysis](visualizations/category_analysis/) · [Customer analysis](visualizations/customer_analysis/) · [Time series](visualizations/time_series/)

## Key findings <a id="key-findings"></a>

| Business lens | Observed result | Interpretation |
|---|---:|---|
| Returns | 300,549 returned transactions; 15.03% return rate | Returns are a material operational and financial metric in the cleaned transaction base. |
| Category focus | Electronics has the highest observed category return rate (15.15%) | A sensible pilot area for SKU and seller-level investigation; category-level differences were not statistically significant (χ² p = 0.286). |
| Delivery visibility | 21.60% of delivery dates are missing | Missing event timestamps limit delivery-performance measurement. |
| Seven-day delivery | 38.51% | This is a descriptive proxy, not contractual on-time performance. |
| Seller ratings | Point-biserial r = -0.0001; p = 0.873 | No measurable linear association with the return label in this dataset. |
| Return timing | Median 16 days; 90th percentile 28 days | Descriptive timing only; it does not establish an optimal return window. |

### Decision themes

1. **Reduce avoidable returns:** investigate high-return Electronics SKUs, listings, packaging and seller cohorts; validate improvements through controlled measurement.
2. **Test payment nudges:** evaluate targeted COD-to-UPI incentives while monitoring conversion, cancellations and return guardrails.
3. **Run regional growth experiments:** test localized assortment and acquisition interventions in lower-revenue states before scaling.

The five recommendation scenarios are illustrative estimates with explicit assumptions, not forecasts or realized savings. Overlapping scenarios must not be added together.

## What this project does

<table>
  <tr>
    <td width="33%" valign="top">
      <h3>Data integrity</h3>
      <ul>
        <li>Raw schema and specification audit</li>
        <li>Chunk-based processing</li>
        <li>Duplicate-key handling</li>
        <li>Missingness and anomaly profiling</li>
        <li>Before/after quality reconciliation</li>
      </ul>
    </td>
    <td width="33%" valign="top">
      <h3>Analytics</h3>
      <ul>
        <li>Business analysis across sections A–H</li>
        <li>44-question coverage register</li>
        <li>Descriptive and inferential statistics</li>
        <li>Regional, category and customer tables</li>
        <li>Five quantified recommendation scenarios</li>
      </ul>
    </td>
    <td width="33%" valign="top">
      <h3>Publishing & control</h3>
      <ul>
        <li>13 publication-ready PNG charts</li>
        <li>Three PDF reports</li>
        <li>Executed Jupyter notebook</li>
        <li>Regression tests and CI checks</li>
        <li>47-point final deliverables gate</li>
      </ul>
    </td>
  </tr>
</table>

## Pipeline <a id="pipeline"></a>

The supported execution path is orchestrated from one entry point. Each stage consumes the prior stage's artifacts, and the final gate prevents a run from being marked successful when required outputs or validations are missing.

<p align="center">
  <strong>INPUT</strong> → <strong>PROFILE</strong> → <strong>CLEAN</strong> → <strong>VALIDATE</strong> → <strong>ANALYZE</strong> → <strong>VISUALIZE</strong> → <strong>REPORT</strong> → <strong>EXECUTE NOTEBOOK</strong> → <strong>FINAL CHECK</strong>
</p>

| Stage | What happens | Main output |
|---|---|---|
| 01 · Preflight | Checks input path, required columns and run configuration | Input validation |
| 02 · Profile | Audits source schema, missingness, duplicates, ranges and anomalies | Raw-data audit and field profile |
| 03 · Clean | Processes the source in chunks, applies documented transformations and records decisions | Cleaned transaction export and cleaning profile |
| 04 · Validate | Checks schema, uniqueness, ranges, chronology, flags and reconciliations | Validation report |
| 05 · Analyze | Builds A–H business-question outputs, metrics and statistical tests | Analysis tables, metrics and recommendations |
| 06 · Visualize & report | Exports 13 charts and three PDF reports | PNG and PDF deliverables |
| 07 · Execute | Restarts the notebook kernel and runs every cell against the newly generated outputs | Saved, executed notebook |
| 08 · Quality gate | Checks notebook outputs, charts, tables, reports and question coverage | Final deliverables validation |

### Run evidence

The committed run recorded:

- **Status:** SUCCESS
- **Raw / cleaned rows:** 2,030,000 / 2,000,000
- **Data-quality checks:** 32 / 32 passed
- **Notebook:** 24 / 24 code cells executed, 87 output objects, 48 HTML tables, 13 embedded charts, 0 errors
- **Deliverables gate:** 47 / 47 passed
- **Runtime:** 271.061 seconds (4.52 minutes)
- **Peak process-tree memory:** 2,516.22 MiB

See [execution_summary.json](execution_summary.json) for the recorded run metadata and [validation_report.json](data/processed/validation_report.json) for individual validation results (generated locally from the raw dataset).

## Quick start <a id="quick-start"></a>

### 1. Clone the repository

<pre><code>git clone https://github.com/Er-Ishan-Srivastav/EDA-Capstone-Indian-E-Commerce-Transaction-Analysis.git
cd EDA-Capstone-Indian-E-Commerce-Transaction-Analysis</code></pre>

### 2. Create an environment and install dependencies

Python 3.10+ is recommended. The committed final execution was completed using Python 3.14.7 on Windows 11.

<pre><code>python -m venv .venv

# Windows
.venv\Scripts\activate

# macOS / Linux
source .venv/bin/activate

python -m pip install --upgrade pip
python -m pip install -r requirements.txt</code></pre>

### 3. Provide the source dataset

Place the supplied CSV at:

<pre><code>data/raw/ecommerce-transactions-raw.csv</code></pre>

The raw source file is intentionally excluded from Git. The final cleaned transaction-level CSV is also excluded because of its size. The dataset must be supplied separately through the approved submission or access-controlled channel.

### 4. Execute the complete pipeline

<pre><code>python main.py --input data/raw/ecommerce-transactions-raw.csv</code></pre>

The runner regenerates the audit, cleaned data, validation outputs, A–H analyses, charts, reports and executed notebook. A successful run ends with a passing final deliverables check.

To use an alternate configuration:

<pre><code>python main.py --config config/pipeline.json --input data/raw/ecommerce-transactions-raw.csv</code></pre>

### 5. Inspect the results

- Open [the executed notebook](notebooks/capstone-eda.ipynb) for the full analytical walkthrough.
- Review [metrics.json](metrics.json) and [recommendations.json](recommendations.json) for machine-readable summaries.
- Review the three PDF reports in the [reports directory](reports/).
- Inspect [DELIVERABLES.md](DELIVERABLES.md) for the submission manifest.
- Review timestamped pipeline logs under <strong>logs/</strong> after a local run.

## Deliverables <a id="deliverables"></a>

| Artifact | Purpose | Link |
|---|---|---|
| Executed notebook | End-to-end EDA, tables, charts, statistical results and interpretations | [capstone-eda.ipynb](notebooks/capstone-eda.ipynb) |
| Executive summary | One-page overview of the principal results | [PDF](reports/executive-summary.pdf) |
| EDA report | Analytical findings and visual summaries | [PDF](reports/eda-report.pdf) |
| Data-cleaning report | Cleaning decisions and quality outcomes | [PDF](reports/data-cleaning-report.pdf) |
| Metrics | Aggregated project metrics and statistical results | [metrics.json](metrics.json) |
| Recommendations | Five prioritized, quantified scenarios | [recommendations.json](recommendations.json) |
| Deliverables manifest | Artifact inventory and submission notes | [DELIVERABLES.md](DELIVERABLES.md) |
| Execution summary | Latest committed pipeline-run metadata | [execution_summary.json](execution_summary.json) |

The cleaned transaction-level CSV is generated locally at <strong>data/processed/ecommerce-transactions-cleaned.csv</strong> and is not tracked in this repository.

## Technology

<p>
  <img src="https://img.shields.io/badge/Python-3776AB?style=flat-square&logo=python&logoColor=white" alt="Python">
  <img src="https://img.shields.io/badge/Pandas-150458?style=flat-square&logo=pandas&logoColor=white" alt="Pandas">
  <img src="https://img.shields.io/badge/NumPy-013243?style=flat-square&logo=numpy&logoColor=white" alt="NumPy">
  <img src="https://img.shields.io/badge/Jupyter-F37626?style=flat-square&logo=jupyter&logoColor=white" alt="Jupyter">
  <img src="https://img.shields.io/badge/Matplotlib-11557C?style=flat-square" alt="Matplotlib">
  <img src="https://img.shields.io/badge/GitHub%20Actions-2088FF?style=flat-square&logo=githubactions&logoColor=white" alt="GitHub Actions">
</p>

- **Core:** Python, pandas, NumPy
- **Analysis & reporting:** statistical testing, Matplotlib, Jupyter, PDF report generation
- **Engineering:** chunked processing, command-line orchestration, JSON configuration, regression tests, GitHub Actions

## Methodology & measurement guardrails <a id="measurement-guardrails"></a>

This project distinguishes observed facts, derived measures, proxies and illustrative scenarios. Where the source does not support a business question, the analysis records the limitation rather than manufacturing a value.

<details>
<summary><strong>Data cleaning and quality decisions</strong></summary>

- **Transaction key:** transaction_id is treated as the transaction key; the first non-null occurrence is retained and duplicate counts are recorded.
- **Delivery dates:** missing delivery timestamps are retained with a missing-date flag. Dates earlier than transaction dates are cleared and flagged; they are not silently treated as completed deliveries or non-deliveries.
- **Ratings:** invalid values outside the 1–5 range are treated as invalid. Missing seller and customer ratings are imputed using category/state medians when group support is sufficient, then category and global fallbacks.
- **Payment mode:** missing values remain as Unknown to avoid manufacturing payment choices.
- **Prices and discounts:** discounts outside 0–100% are flagged and repaired using category medians. Final price is recalculated from product price and discount. Negative source product prices are dropped and counted; unresolved negative final prices are removed after recalculation. Zero or missing product prices are repaired from category medians.
- **Returns and refunds:** return metadata on non-returned transactions is cleared while source conflicts are retained as flags. Missing return reasons and dates are not fabricated. For returned transactions only, missing or negative refund amounts use an explicitly assumed full-refund fallback of final_price × quantity; this is not verified settlement data.
- **Shipping:** negative source shipping values are flagged and repaired for fulfilment-cost analysis. Original source values are retained in audit columns; negative shipping is not automatically classified as a refund.
- **GST:** category rates are inferred from valid source-data ratios (5%, 12% or 18%). These are dataset-inferred rates, not independently validated statutory rates.
- **Outliers:** high prices and long sessions are retained with review flags; an extreme value is not automatically assumed to be erroneous or fraudulent.
- **Source conflicts:** return_flag remains the analysis label when order_status conflicts with it. Conflicts are counted rather than silently overwriting one field with another.

</details>

<details>
<summary><strong>Statistical and business interpretation limits</strong></summary>

- **Regional revenue and AOV:** the assignment-defined regional comparison uses final_price × quantity × 1.18. The category-specific inferred-GST revenue calculation is supplementary and separately reported.
- **Delivery:** delivery within seven days is a descriptive proxy. Contractual on-time delivery and on-time SLA by state cannot be calculated because the source has no promised delivery date or SLA field.
- **Profitability:** true gross profit and profit margin cannot be computed because cost-of-goods data is unavailable.
- **Market context:** market penetration and urban/rural comparisons cannot be calculated without the corresponding population or geography attributes.
- **Distance and causality:** delivery distance and delivery-delay root cause are unavailable without route or operational event data.
- **Return window:** return-date percentiles describe observed timing; they do not establish the optimal policy window.
- **Recommendation values:** scenario impacts are illustrative, assumption-driven estimates, not forecasts or realized savings. Portfolio-level and category-level scenarios can overlap and must not be summed.

</details>

## Repository map

<pre><code>.
├── main.py
├── config/
│   └── pipeline.json
├── data/
│   ├── raw/                  # supplied source CSV; not tracked
│   ├── processed/            # audits, profiles and validation outputs
│   └── analysis/             # A–H analytical tables and coverage register
├── notebooks/
│   └── capstone-eda.ipynb
├── reports/                  # three generated PDF reports
├── scripts/                  # audit, cleaning, EDA, validation and reporting
├── tests/                    # cleaning and pipeline regression tests
├── visualizations/            # 13 charts grouped by analytical theme
├── metrics.json
├── recommendations.json
├── execution_summary.json
├── DELIVERABLES.md
└── requirements.txt</code></pre>

## Reproducibility & CI

The GitHub Actions workflow compiles the Python entry point, scripts and tests, validates notebook JSON, and runs the cleaning regression suite. The full data-dependent pipeline is executed locally against the supplied raw CSV using the one-command runner.

- Workflow: [Cleaning regression and syntax checks](.github/workflows/cleaning-regression.yml)
- Tests: [tests/](tests/)
- Pipeline configuration: [config/pipeline.json](config/pipeline.json)
- Logs and run metrics: generated locally on each execution

## Data privacy

The raw source CSV and large cleaned transaction-level export are intentionally excluded from version control. Only code, notebook outputs, aggregated analysis artifacts, reports and small summary files are committed. Share source or row-level data only through approved, access-controlled channels.

---

<div align="center">
  <p><strong>Built as a reproducible analytics deliverable — not just a collection of charts.</strong></p>
  <sub>Indian E-Commerce Transaction Analysis · EDA Capstone</sub>
</div>
