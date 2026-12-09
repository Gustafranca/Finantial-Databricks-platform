-- Migração única (2026-12): corrige tipos que o overwriteSchema trocou por STRING
-- e prepara o histórico de previsões / gate de promoção.
-- Seguro reexecutar: previsões e insights são regenerados pelo job.

-- 1. predictions: prediction_date/generated_at voltaram a ser DATE/TIMESTAMP.
--    Recriar remove o row filter, então ele é reaplicado logo abaixo.
DROP TABLE IF EXISTS financial_analytics.finance.predictions;
CREATE TABLE financial_analytics.finance.predictions (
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
ALTER TABLE financial_analytics.finance.predictions
SET ROW FILTER financial_analytics.finance.fn_rls_department ON (department);

-- 2. monthly_insights: generated_at TIMESTAMP.
DROP TABLE IF EXISTS financial_analytics.finance.monthly_insights;
CREATE TABLE financial_analytics.finance.monthly_insights (
  insight_month STRING,
  facts_json STRING,
  bullets STRING,
  generated_at TIMESTAMP,
  model_version STRING COMMENT 'Versão do modelo no Unity Catalog'
)
USING DELTA
COMMENT 'Insights do mês derivados de agregações reais. Uma linha por insight_month.';

-- 3. model_metrics: run_id separado da versão + baseline para o gate de promoção.
ALTER TABLE financial_analytics.finance.model_metrics ADD COLUMNS (
  run_id STRING COMMENT 'MLflow run',
  baseline_mae DOUBLE COMMENT 'MAE do baseline ingênuo (mês anterior) na mesma validação'
);
-- linhas antigas gravaram o run_id em model_version
UPDATE financial_analytics.finance.model_metrics
SET run_id = model_version, model_version = NULL
WHERE length(model_version) = 32 AND model_version RLIKE '^[0-9a-f]+$';
