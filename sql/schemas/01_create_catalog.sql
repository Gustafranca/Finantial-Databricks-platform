-- Catalog e schema governados. Owner: workspace admins / finance-admin.
CREATE CATALOG IF NOT EXISTS financial_analytics
COMMENT 'Plataforma de análise de despesas empresariais';

CREATE SCHEMA IF NOT EXISTS financial_analytics.finance
COMMENT 'Transações, previsões, métricas, auditoria e volume raw';

CREATE VOLUME IF NOT EXISTS financial_analytics.finance.finance_raw
COMMENT 'CSV mensais de despesas (landing). Após ingestão, Delta é a fonte oficial.';
