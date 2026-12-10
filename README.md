# Financial Analytics Platform on Databricks

[![CI](https://github.com/Gustafranca/Finantial-Databricks-platform/actions/workflows/ci.yml/badge.svg)](https://github.com/Gustafranca/Finantial-Databricks-platform/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/Python-3.11-3776AB?logo=python&logoColor=white)
![Databricks](https://img.shields.io/badge/Databricks-Asset_Bundles-FF3621?logo=databricks&logoColor=white)
![MLflow](https://img.shields.io/badge/MLflow-Unity_Catalog-0194E2?logo=mlflow&logoColor=white)

End-to-end platform for corporate expense analytics: a monthly pipeline ingests expense files into Delta Lake, trains an XGBoost forecast, promotes it only when it beats a baseline, and serves the results in a Databricks App with an **AI assistant that answers questions in plain language**, without ever bypassing Unity Catalog row-level security.

Everything is deployed as code with **Databricks Asset Bundles** and tested in CI.

<!-- Add a screenshot or GIF of the App here, e.g.:
![Finance Insights App](docs/img/app.png)
-->

## Highlights

- **AI assistant over governed data.** The LLM either answers from pre-computed aggregates or writes read-only SQL. A SQL guard blocks anything that isn't `SELECT`/`WITH`, restricts the allowed tables and caps rows. Failed queries are retried once with the error as feedback.
- **Per-user security.** The App runs queries with the identity of whoever opened it (*user authorization*), so Unity Catalog row filters and column masks apply to the AI assistant too.
- **Model promotion gate.** A new model version only takes the `production` alias if it beats the naive "same as last month" baseline and doesn't degrade the current production model.
- **Reliable pipeline.** Quality gate before any write, idempotent `MERGE` ingestion, typed Delta writes, and an audit row (`SUCCESS` / `SKIPPED` / `FAILED`) for every task.
- **Tested.** Unit and end-to-end tests run locally and in GitHub Actions (ruff + pytest with coverage), plus `databricks bundle validate`.

## Architecture

```mermaid
flowchart LR
    CSV[Monthly CSV] --> VOL[UC Volume]
    VOL --> VAL[Quality gate]
    VAL --> ING[Idempotent MERGE]
    ING --> TX[(transactions)]
    TX --> FEAT[Features]
    FEAT --> TRAIN[XGBoost + MLflow]
    TRAIN --> GATE{Beats baseline?}
    GATE -- yes --> PROD[alias: production]
    PROD --> PRED[(predictions)]
    PRED --> INS[(monthly_insights)]
    TX & PRED & INS --> APP[Databricks App]
    APP <--> LLM[LLM endpoint]
```

```
User → Microsoft Entra ID + MFA → Databricks → App
     → user authorization → Unity Catalog (RBAC + row filters + column masks)
```

**Why no bronze/silver/gold?** The CSV already arrives with its final contract; the only transformation is validation and rejecting invalid rows. A medallion architecture here would add cost without benefit. More in [docs/architecture.md](docs/architecture.md).

## Tech stack

Databricks · Unity Catalog · Delta Lake · PySpark · XGBoost · MLflow · Databricks Apps (Streamlit) · Foundation Model APIs · Databricks Asset Bundles · Microsoft Entra ID · Docker · pytest · GitHub Actions

## The AI assistant

Page **"Pergunte aos dados"** (Ask your data) in the App:

1. The question is sent to the LLM together with a JSON of aggregates already computed from the user's data (totals, month-over-month changes, forecast vs actual, anomalies).
2. The model replies with a plan in JSON: `{"mode": "answer"}` when the aggregates are enough, or `{"mode": "sql"}` when the question needs a specific cut (a given day, vendor, employee…).
3. Generated SQL goes through the guard in [`sql_guard.py`](src/finance_platform/sql_guard.py): read-only, allowed tables only, fully qualified names, max 1,000 rows.
4. The query runs **as the user**, and the LLM explains the result without inventing numbers outside it.
5. If the SQL is blocked or fails, the model gets the error and tries again; if it still fails, a deterministic answer computed from the data is shown.

The monthly insights page uses the LLM only to rewrite pre-computed facts as an executive summary, copying the numbers verbatim.

Default model: `databricks-meta-llama-3-3-70b-instruct` (bundle variable `llm_endpoint`).

## Pipeline

Job `finance-monthly-pipeline` ([`resources/job.yml`](resources/job.yml)):

| # | Task | What it does |
|---|---|---|
| 1 | `should_generate` → `generate_csv` | Synthetic data, only when `generate_synthetic=true` (dev). In prod, real CSVs land in the Volume. |
| 2 | `validate_data` | Quality gate **before** any write: validates only new files and fails if more than 5% of rows are invalid. |
| 3 | `ingest_csv` | Idempotent `MERGE` into `transactions`, then checks the table isn't empty. |
| 4 | `feature_engineering` | Monthly sums in Spark, complete calendar (month with no spend = 0), lag features. |
| 5 | `train_model` | XGBoost with a temporal split; registers a new UC version with metrics and the naive baseline. |
| 6 | `evaluate_promote` | Moves the `production` alias only if the new version wins. |
| 7 | `generate_predictions` | Next-month forecast with the production version, keeping history. |
| 8 | `update_ai_insights` | The month's facts, including forecast vs actual. |

Schedule: 2nd day of each month, 07:00 America/Sao_Paulo (paused by default). Critical tasks have retries; failures email the job owner.

## Machine learning

- **Experiment:** `/Shared/financial-analytics/expense-forecast`
- **Model:** `financial_analytics.finance.expense_forecast` (Unity Catalog)
- **Metrics:** MAE, RMSE, R² and `baseline_mae`
- **Inference:** batch. The App reads the `predictions` table and never loads model files. For real-time inference, create an endpoint from [`resources/serving-endpoint.json`](resources/serving-endpoint.json) serving the `production` alias.

## Governance

- **Groups:** `finance-admin`, `finance-manager`, `finance-employee` (must be *account* groups).
- **Row-level security and column masking:** [`sql/security/`](sql/security/), with user-to-scope mapping in the `user_access` table.
- **Identity:** Microsoft Entra ID with MFA through Conditional Access; the App has no custom login. Setup: [docs/entra-id.md](docs/entra-id.md).

Unity Catalog objects: `financial_analytics.finance.{transactions, predictions, model_metrics, monthly_insights, audit, ingestion_errors, file_ingestions, user_access}`.

## Getting started

### Run locally (no Databricks needed)

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev,app]"
export PYTHONPATH=src FINANCE_LOCAL_MODE=true
python -m finance_platform.generate --output data/output --start 2024-01 --end 2026-07
python jobs/run_step.py --step ingest --input data/output
python jobs/run_step.py --step train
python jobs/run_step.py --step predict
python jobs/run_step.py --step insights
streamlit run app/app.py
```

In local mode the LLM and the SQL warehouse are disabled; the assistant falls back to answers computed from the data.

With Docker (Python, tests and the App only; no Spark or MLflow emulation):

```bash
docker compose run --rm tests
docker compose up finance-dev
```

### Deploy to Databricks

Prerequisites: a workspace with Unity Catalog, a SQL warehouse, Python 3.11+, and permission to create catalogs, schemas, volumes, jobs and apps.

```bash
cp .env.example .env   # fill in DATABRICKS_HOST and the warehouse ID
set -a && source .env && set +a
databricks auth login --host "$DATABRICKS_HOST"

databricks bundle validate
databricks bundle deploy -t dev
databricks bundle run finance_monthly_pipeline -t dev
databricks bundle run finance_app -t dev
```

Create the catalog and tables first with [`sql/schemas/`](sql/schemas/) and [`sql/tables/`](sql/tables/). To use real data instead of the synthetic generator, see [docs/replace-synthetic-data.md](docs/replace-synthetic-data.md).

## Tests

```bash
pytest -m unit
pytest -m e2e
FINANCE_RUN_INTEGRATION=1 pytest -m integration   # needs a workspace
```

## Project structure

```
app/            Databricks App (Streamlit): views, components, AI and SQL services
src/            finance_platform package: ingestion, validation, features, training, insights, SQL guard
notebooks/      One notebook per job task
resources/      Bundle resources: job, app, serving
sql/            Catalog, tables, security (RLS, masks) and migrations
tests/          unit, e2e and integration tests
docs/           Architecture, governance and identity
```

## Troubleshooting

| Symptom | Fix |
|---|---|
| `Invalid profile` / authentication errors | Run `databricks auth login` again |
| Quality gate failed | Check the `ingestion_errors` table |
| MLflow experiment missing | Create the `/Shared/financial-analytics` folder |
| App shows no data | Run the pipeline and check your grants / `user_access` row |
| AI query blocked | Expected for anything other than `SELECT` / `WITH` |
| Row filters not applied | Groups must be **account groups**, not workspace-local |
