-- Grupos conceituais (criar no Account Console se ainda não existirem):
--   finance-admin    acesso completo
--   finance-manager  despesas do departamento mapeado
--   finance-employee dados mascarados / escopo restrito
--
-- Least privilege. Sem grants em catalogos alheios.

GRANT USE CATALOG ON CATALOG financial_analytics TO `finance-admin`;
GRANT USE CATALOG ON CATALOG financial_analytics TO `finance-manager`;
GRANT USE CATALOG ON CATALOG financial_analytics TO `finance-employee`;

GRANT USE SCHEMA ON SCHEMA financial_analytics.finance TO `finance-admin`;
GRANT USE SCHEMA ON SCHEMA financial_analytics.finance TO `finance-manager`;
GRANT USE SCHEMA ON SCHEMA financial_analytics.finance TO `finance-employee`;

GRANT ALL PRIVILEGES ON SCHEMA financial_analytics.finance TO `finance-admin`;

GRANT SELECT ON TABLE financial_analytics.finance.transactions TO `finance-manager`;
GRANT SELECT ON TABLE financial_analytics.finance.predictions TO `finance-manager`;
GRANT SELECT ON TABLE financial_analytics.finance.monthly_insights TO `finance-manager`;
GRANT SELECT ON TABLE financial_analytics.finance.model_metrics TO `finance-manager`;

GRANT SELECT ON TABLE financial_analytics.finance.transactions TO `finance-employee`;
GRANT SELECT ON TABLE financial_analytics.finance.predictions TO `finance-employee`;
GRANT SELECT ON TABLE financial_analytics.finance.monthly_insights TO `finance-employee`;

GRANT READ VOLUME ON VOLUME financial_analytics.finance.finance_raw TO `finance-admin`;
GRANT WRITE VOLUME ON VOLUME financial_analytics.finance.finance_raw TO `finance-admin`;

-- App service principal precisa SELECT nas tabelas e CAN USE no warehouse.
-- Substitua <app-sp> pelo application-id do Databricks App após o deploy.
-- GRANT SELECT ON SCHEMA financial_analytics.finance TO `<app-sp>`;
