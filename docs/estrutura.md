# Organização do repositório

A lógica de negócio vive em `src/finance_platform`. Notebooks, Job e App só chamam esse pacote. Não há implementação duplicada de treino ou ingestão.

```
CSV → Volume UC → Job (notebooks) → Delta
                → XGBoost / MLflow UC
                → predictions → App Streamlit
```

## Mapa

| Pasta / arquivo | Função |
|---|---|
| `src/finance_platform/` | Pacote Python: generate, validate, ingest, features, train, predict, insights, sql_guard, config |
| `notebooks/` | Tasks do Job no Databricks (`%run 00_setup` + chama o pacote) |
| `resources/` | Databricks Asset Bundle: Job, App, Model Serving |
| `app/` | Databricks App (Streamlit): dashboard, insights, chat SQL |
| `sql/` | DDL Unity Catalog, RLS, masks, grants |
| `tests/` | Unit, e2e local, integration (workspace) |
| `jobs/` | Runner local (`run_step.py`) — mesmo fluxo sem cluster |
| `ml/` | Wrappers finos que reexportam `finance_platform` |
| `ingestion/` | Wrappers da ingestão/validação |
| `data_generation/` | Wrapper do gerador sintético |
| `data/` | Artefatos locais (gitignored): CSVs e parquets de demo |
| `docs/` | Documentação do projeto (este diretório) |
| `databricks.yml` | Bundle (catalog, schema, warehouse, targets) |

## `src/finance_platform` — o que cada módulo faz

| Módulo | Papel |
|---|---|
| `config.py` | Catalog, schema, nome do modelo UC, warehouse, endpoints (via env) |
| `schema.py` | Contrato das transações (colunas, departamentos, categorias) |
| `generate.py` | CSV sintético mensal |
| `validate.py` | Regras de qualidade; rejeita inválidos |
| `ingest.py` | MERGE idempotente → Delta `transactions` |
| `features.py` | Agregação mensal + lags (sem data leakage) |
| `train.py` | XGBoost, log MLflow, registro UC, alias `@production` |
| `predict.py` | Previsão do próximo mês |
| `evaluate.py` | MAE / RMSE / R² → `model_metrics` |
| `insights.py` | Fatos mensais (números reais, sem invenção) |
| `sql_guard.py` | Bloqueia DML/DDL no chat da App |
| `audit.py` | Trilha em `audit` |

Nome do modelo: `financial_analytics.finance.expense_forecast` (override `MODEL_NAME`).

## `notebooks/` — orquestração no workspace

O Job `finance-monthly-pipeline` (`resources/job.yml`) executa nesta ordem:

| Notebook | Chama | Escreve |
|---|---|---|
| `00_setup` | widgets + `sys.path` | — |
| `01_generate` | `generate` | Volume `finance_raw` |
| `02_ingest` | `ingest` | `transactions` |
| `03_validate` | `validate` | `ingestion_errors` |
| `04_features` | `features` | `monthly_features` |
| `05_train` | `train_model` + `log_to_mlflow` | MLflow + UC model |
| `06_evaluate` | `evaluate` | `model_metrics` |
| `06_register` | `set_production_alias` | alias `@production` |
| `07_predict` | `load_production_model` + `predict` | `predictions` |
| `08_insights` | `insights` | `monthly_insights` |

O modelo **não** é o notebook. O notebook só dispara o código em `src/` no cluster do Job.

## `app/` — interface

| Caminho | Papel |
|---|---|
| `app.py` | Dashboard (KPIs, gráficos, tabelas) |
| `pages/1_Insights.py` | Narrativa do mês |
| `pages/2_AI_Chat.py` | Pergunta → SQL somente leitura |
| `theme.py` | Tokens e CSS Stefanini (dark/light) |
| `static/` | Logos |
| `components/` | filtros, KPIs, charts |
| `services/databricks_client.py` | SQL Warehouse (App) ou parquet (local) |
| `services/ai.py` | LLM + `sql_guard` |
| `app.yaml` | Env da Databricks App |

A App **não treina**. Lê Delta (`transactions`, `predictions`, `monthly_insights`) e, no chat, o endpoint LLM.

## `sql/`

| Pasta | Conteúdo |
|---|---|
| `schemas/` | Catalog / schema |
| `tables/` | Delta: transactions, predictions, metrics, audit, user_access, … |
| `security/` | Grupos, RLS, column masks, seed de `user_access` |

## `resources/` e `tests/`

- `resources/job.yml` — pipeline mensal
- `resources/app.yml` — Databricks App + warehouse + tabelas
- `resources/serving-endpoint.json` — endpoint `expense-forecast` (mesmo modelo UC)
- `tests/unit` — generate, ingest, features, model, sql_guard, insights
- `tests/e2e` — pipeline local em parquet
- `tests/integration` — workspace (opt-in `FINANCE_RUN_INTEGRATION=1`)

## O que não versionar

`.env`, `.venv`, `.databricks/`, `data/local/`, `data/output/`, `prompt-app.txt`. Ver `.gitignore`.
