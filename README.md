# Financial Analytics — Databricks Apps

Plataforma de análise de despesas empresariais: ingestão mensal, Delta Lake, XGBoost, MLflow, Model Serving, Databricks App (Streamlit) e governança no Unity Catalog.

Identidade corporativa via Microsoft Entra ID + MFA. Sem autenticação própria no App.

## 1. Visão geral

CSV mensal sintético (substituível por dados reais) → Volume UC → Job batch → `transactions` → features temporais → XGBoost → MLflow → previsões → App + IA somente leitura.

## 2. Arquitetura

Ver [docs/](docs/README.md): [arquitetura](docs/architecture.md), [estrutura das pastas](docs/estrutura.md).

Fluxo: `CSV → Volume → Ingestão idempotente → Delta → ML → Serving → App`.

## 3. Tecnologias

Databricks, Unity Catalog, Delta Lake, PySpark, XGBoost, MLflow, Model Serving, Databricks Apps, Streamlit, Entra ID, Docker, pytest, Databricks Asset Bundles.

Fora de escopo: Kubernetes, PostgreSQL, Airflow, React, auth customizada.

## 4. Pré-requisitos

- Workspace Databricks com Unity Catalog
- Databricks CLI autenticada (`databricks auth login`)
- Python 3.11+
- SQL Warehouse (ID em `DATABRICKS_WAREHOUSE_ID` / `BUNDLE_VAR_warehouse_id`)
- Permissão para criar catalog/schema/volume/job/app

## 5. Configuração do Databricks

```bash
cp .env.example .env
# preencha DATABRICKS_HOST, DATABRICKS_WAREHOUSE_ID e BUNDLE_VAR_warehouse_id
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

Objetos: `financial_analytics.finance.{transactions,predictions,model_metrics,audit,ingestion_errors,file_ingestions,monthly_insights,user_access}`.

## 7. Volume

`/Volumes/financial_analytics/finance/finance_raw/YYYY-MM.csv`

Fonte oficial após ingestão: tabela Delta `transactions`, não o CSV.

## 8. Git

```bash
git init
git add .
git commit -m "Initial financial analytics platform"
# crie o repositório no GitHub e:
git remote add origin git@github.com:<org>/finatial_databricks_apps.git
git push -u origin main
```

Não commitar `.env`, `prompt-app.txt`, tokens ou `~/.databrickscfg`.

## 9. Workflows

Job `finance-monthly-pipeline` (DAB `resources/job.yml`):

1. generate_csv
2. ingest_csv
3. validate_data
4. update_delta
5. feature_engineering
6. train_model
7. evaluate_model
8. register_model
9. generate_predictions
10. update_ai_insights

Schedule sugerido: dia 2 às 07:00 America/Sao_Paulo (pausado por padrão). Retries nas tasks críticas.

```bash
databricks bundle run finance_monthly_pipeline -t dev
```

## 10. MLflow

Experimento: `/Shared/financial-analytics/expense-forecast`

Modelo UC: `financial_analytics.finance.expense_forecast`

Métricas: MAE, RMSE, R². Alias sugerido: `production`.

## 11. Model Serving

Após o primeiro treino:

```bash
databricks serving-endpoints create --json @resources/serving-endpoint.json
```

O App não carrega `.pkl`/`.joblib`.

## 12. Databricks App

```bash
databricks bundle deploy -t dev
databricks bundle run finance_app -t dev
```

Páginas: Dashboard, Insights do mês, Pergunte aos dados.

## 13. Microsoft Entra ID

Passos manuais do administrador: [docs/entra-id.md](docs/entra-id.md).

## 14. MFA

Microsoft Authenticator via Conditional Access no Entra ID. Não é código do App.

## 15. Permissões

Grupos: `finance-admin`, `finance-manager`, `finance-employee`.

RLS e masks: `sql/security/`. Mapeamento em `user_access`.

## 16. Execução local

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

Docker (somente Python, testes e App local — sem emular Spark/MLflow):

```bash
docker compose run --rm tests
docker compose up finance-dev
```

## 17. Deploy

```bash
databricks bundle deploy -t dev
databricks bundle run finance_monthly_pipeline -t dev
databricks bundle run finance_app -t dev
```

## 18. Testes

```bash
pytest -m unit
pytest -m e2e
FINANCE_RUN_INTEGRATION=1 pytest -m integration
```

## 19. Troubleshooting

| Sintoma | Ação |
|---|---|
| MCP Databricks em error | `databricks auth login` e recarregar MCP |
| Profile Invalid | mesmo comando acima |
| Quality gate failed | ver `ingestion_errors` |
| MLflow experiment missing | criar `/Shared/financial-analytics` |
| App sem dados | rodar ingestão; conferir grants do App SP |
| SQL da IA bloqueado | esperado para DML/DDL |
| RLS sem efeito | grupos precisam ser **account groups** |

## Dados reais

[docs/replace-synthetic-data.md](docs/replace-synthetic-data.md)
