# Financial Analytics — Databricks Apps

Enterprise expense analytics platform: monthly data ingestion, Delta Lake, XGBoost, MLflow, Model Serving, Databricks App (Streamlit), and Unity Catalog governance.

Corporate identity management through Microsoft Entra ID + MFA. No custom authentication implemented within the App.

## 1. Overview

Synthetic monthly CSV (replaceable with real data) → UC Volume → Batch Job → `transactions` → Time-based features → XGBoost → MLflow → Predictions → App + Read-only AI.

## 2. Architecture

See [docs/](docs/README.md): [architecture](docs/architecture.md), [folder structure](docs/estrutura.md).

Pipeline: `CSV → Volume → Idempotent Ingestion → Delta → ML → Serving → App`.

## 3. Technologies

Databricks, Unity Catalog, Delta Lake, PySpark, XGBoost, MLflow, Model Serving, Databricks Apps, Streamlit, Entra ID, Docker, pytest, Databricks Asset Bundles.

Out of scope: Kubernetes, PostgreSQL, Airflow, React, custom authentication.

## 4. Prerequisites

- Databricks Workspace with Unity Catalog enabled
- Authenticated Databricks CLI (`databricks auth login`)
- Python 3.11+
- SQL Warehouse (ID configured through `DATABRICKS_WAREHOUSE_ID` / `BUNDLE_VAR_warehouse_id`)
- Permissions to create catalogs, schemas, volumes, jobs, and apps

## 5. Databricks Configuration

```bash
cp .env.example .env
# Fill in DATABRICKS_HOST, DATABRICKS_WAREHOUSE_ID, and BUNDLE_VAR_warehouse_id
set -a && source .env && set +a
databricks auth login --host "$DATABRICKS_HOST"
databricks bundle validate
databricks bundle deploy -t dev
```

## 6. Unity Catalog

```sql
-- sql/schemas/01_create_catalog.sql
-- sql/tables/01_create_tables.sql
```

Objects: `financial_analytics.finance.{transactions,predictions,model_metrics,audit,ingestion_errors,file_ingestions,monthly_insights,user_access}`.

## 7. Volume

`/Volumes/financial_analytics/finance/finance_raw/YYYY-MM.csv`

The official data source after ingestion is the Delta table `transactions`, not the CSV file.

## 8. Git

```bash
git init
git add .
git commit -m "Initial financial analytics platform"
# Create the repository on GitHub and then:
git remote add origin git@github.com:<org>/finatial_databricks_apps.git
git push -u origin main
```

Do not commit `.env`, `prompt-app.txt`, tokens, or `~/.databrickscfg`.

## 9. Workflows

Job `finance-monthly-pipeline` (DAB `resources/job.yml`):

1. `should_generate` → `generate_csv` — synthetic data, only when `generate_synthetic=true` (dev). In prod the real CSVs land in the Volume.
2. `validate_data` — quality gate **before** anything is written: validates only new files and fails if the invalid rate exceeds 5%.
3. `ingest_csv` — idempotent MERGE into `transactions`, then checks the table is not empty.
4. `feature_engineering` — monthly sums in Spark, complete calendar (a month with no spend = 0), lag features.
5. `train_model` — XGBoost with a temporal split; registers a new UC version and records metrics plus the naive baseline.
6. `evaluate_promote` — moves the `production` alias only if the version beats the baseline and does not degrade production.
7. `generate_predictions` — next-month forecast with the production version; keeps history (replaces only the same target month).
8. `update_ai_insights` — the month's facts, including forecast vs actual.

Every task writes `SUCCESS`, `SKIPPED` or `FAILED` (with the error) to `finance.audit`.
Suggested schedule: 2nd day of each month at 07:00 AM America/Sao_Paulo (paused by default). Retries enabled for critical tasks.

```bash
databricks bundle run finance_monthly_pipeline -t dev
```

## 10. MLflow

Experiment: `/Shared/financial-analytics/expense-forecast`

Unity Catalog model: `financial_analytics.finance.expense_forecast`

Metrics: MAE, RMSE, R² and `baseline_mae` (the naive "same as last month" forecast). `model_version` is always the Unity Catalog version. Production alias: `production`, moved only by the promotion gate.

## 11. Inference

Predictions are batch (task `generate_predictions`) and the App reads them straight from the `predictions` table.
There is no active Model Serving endpoint. If you need real-time predictions, create one from
`resources/serving-endpoint.json`, serving the `production` alias.

The App does not load `.pkl` or `.joblib` model files.

## 12. Databricks App

```bash
databricks bundle deploy -t dev
databricks bundle run finance_app -t dev
```

Pages: Dashboard (Painel), Monthly Insights, Ask Your Data.

The App uses **user authorization** (`user_api_scopes: [sql]`): every query runs as the person
who opened the App, so Unity Catalog row filters and column masks apply per user.
The header shows which identity the queries run as.

## 13. Microsoft Entra ID

Manual administrator setup instructions: [docs/entra-id.md](docs/entra-id.md).

## 14. MFA

Microsoft Authenticator through Conditional Access in Entra ID. MFA is not implemented as an App-level authentication code.

## 15. Permissions

Groups: `finance-admin`, `finance-manager`, `finance-employee`.

RLS and data masking: `sql/security/`. User-to-access mapping is stored in `user_access`.

## 16. Local Execution

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev,app]"
export PYTHONPATH=src FINANCE_LOCAL_MODE=true
python -m finance_platform.generate --output data/output --start 2024-01 --end 2026-07
python -m finance_platform.ingest --input data/output
python jobs/run_step.py --step ingest --input data/output
python jobs/run_step.py --step train
python jobs/run_step.py --step predict
python jobs/run_step.py --step insights
streamlit run app/app.py
```

Docker (Python, tests, and local App only — does not emulate Spark or MLflow):

```bash
docker compose run --rm tests
docker compose up finance-dev
```

## 17. Deployment

```bash
databricks bundle deploy -t dev
databricks bundle run finance_monthly_pipeline -t dev
databricks bundle run finance_app -t dev
```

## 18. Tests

```bash
pytest -m unit
pytest -m e2e
FINANCE_RUN_INTEGRATION=1 pytest -m integration
```

## 19. Troubleshooting

| Symptom | Action |
|---|---|
| Databricks MCP error | Run `databricks auth login` and reload MCP |
| Invalid Profile | Run the same command above |
| Quality gate failed | Check `ingestion_errors` |
| MLflow experiment missing | Create `/Shared/financial-analytics` |
| App has no data | Run ingestion and check the App service principal grants |
| AI SQL query blocked | Expected behavior for DML/DDL operations |
| RLS not working | Groups must be **account groups** |

## Real Data

[docs/replace-synthetic-data.md](docs/replace-synthetic-data.md)
