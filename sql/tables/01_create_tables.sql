-- Tabelas Delta governadas. Sem medalhão: CSV já chega estruturado.
-- RAW FILE -> transactions -> analytics/ML

CREATE TABLE IF NOT EXISTS financial_analytics.finance.transactions (
  transaction_id STRING NOT NULL,
  date DATE NOT NULL,
  employee_id STRING,
  department STRING,
  category STRING,
  vendor STRING,
  amount DOUBLE,
  payment_method STRING,
  cost_center STRING,
  source_file STRING,
  ingested_at TIMESTAMP
)
USING DELTA
COMMENT 'Despesas empresariais ingeridas. PK lógica: transaction_id'
TBLPROPERTIES ('quality' = 'internal', 'pii' = 'employee_id');

CREATE TABLE IF NOT EXISTS financial_analytics.finance.predictions (
  prediction_date DATE,
  target_month STRING,
  department STRING,
  category STRING,
  predicted_amount DOUBLE,
  model_version STRING COMMENT 'Versão do modelo no Unity Catalog',
  generated_at TIMESTAMP
)
USING DELTA
COMMENT 'Histórico de previsões mensais por departamento e categoria. Uma geração por target_month.';

CREATE TABLE IF NOT EXISTS financial_analytics.finance.model_metrics (
  generated_at TIMESTAMP,
  model_version STRING COMMENT 'Versão do modelo no Unity Catalog',
  mae DOUBLE,
  rmse DOUBLE,
  r2 DOUBLE,
  train_rows INT,
  valid_rows INT,
  run_id STRING COMMENT 'MLflow run',
  baseline_mae DOUBLE COMMENT 'MAE do baseline ingênuo (mês anterior) na mesma validação'
)
USING DELTA
COMMENT 'Métricas de avaliação por versão do modelo';

CREATE TABLE IF NOT EXISTS financial_analytics.finance.audit (
  execution_id STRING,
  pipeline_name STRING,
  task_name STRING,
  execution_time TIMESTAMP,
  status STRING,
  records_processed BIGINT,
  model_version STRING,
  error_message STRING,
  extra STRING
)
USING DELTA
COMMENT 'Observabilidade das execuções do pipeline mensal';

CREATE TABLE IF NOT EXISTS financial_analytics.finance.ingestion_errors (
  transaction_id STRING,
  date DATE,
  employee_id STRING,
  department STRING,
  category STRING,
  vendor STRING,
  amount DOUBLE,
  payment_method STRING,
  cost_center STRING,
  error_reason STRING,
  source_file STRING,
  fingerprint STRING
)
USING DELTA
COMMENT 'Registros rejeitados na validação de ingestão';

CREATE TABLE IF NOT EXISTS financial_analytics.finance.file_ingestions (
  source_file STRING,
  fingerprint STRING,
  skipped BOOLEAN,
  records_read BIGINT,
  records_valid BIGINT,
  records_invalid BIGINT,
  records_duplicate BIGINT,
  records_inserted BIGINT,
  ingested_at TIMESTAMP
)
USING DELTA
COMMENT 'Controle de idempotência por hash SHA-256 do CSV';

CREATE TABLE IF NOT EXISTS financial_analytics.finance.monthly_insights (
  insight_month STRING,
  facts_json STRING,
  bullets STRING,
  generated_at TIMESTAMP,
  model_version STRING COMMENT 'Versão do modelo no Unity Catalog'
)
USING DELTA
COMMENT 'Insights do mês derivados de agregações reais. Uma linha por insight_month.';

CREATE TABLE IF NOT EXISTS financial_analytics.finance.user_access (
  user_email STRING NOT NULL,
  access_level STRING NOT NULL,
  allowed_department STRING
)
USING DELTA
COMMENT 'Mapeamento usuário → escopo RLS (ALL ou departamento)';
