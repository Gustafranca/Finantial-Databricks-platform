-- Column masking: employee_id, payment_method e vendor são sensíveis.
-- Mesmo modelo de permissão do row filter (02): grupos de conta OU a tabela user_access.
--   * finance-admin / finance-manager            -> valor original
--   * user_access.access_level = 'ALL'           -> valor original
--   * demais (ex.: escopo de um departamento)    -> máscara
-- Antes, as máscaras olhavam só os grupos e o RLS só a user_access: quem estava na
-- user_access com ALL via todas as linhas, mas com fornecedor e pagamento mascarados.

CREATE OR REPLACE FUNCTION financial_analytics.finance.fn_can_see_sensitive()
RETURNS BOOLEAN
RETURN
  is_account_group_member('finance-admin')
  OR is_account_group_member('finance-manager')
  OR EXISTS (
    SELECT 1
    FROM financial_analytics.finance.user_access ua
    WHERE lower(ua.user_email) IN (lower(session_user()), lower(current_user()))
      AND ua.access_level = 'ALL'
  );

CREATE OR REPLACE FUNCTION financial_analytics.finance.mask_employee_id(value STRING)
RETURNS STRING
RETURN CASE
  WHEN financial_analytics.finance.fn_can_see_sensitive() THEN value
  ELSE concat(left(value, 4), '****')
END;

CREATE OR REPLACE FUNCTION financial_analytics.finance.mask_payment_method(value STRING)
RETURNS STRING
RETURN CASE
  WHEN financial_analytics.finance.fn_can_see_sensitive() THEN value
  ELSE 'REDACTED'
END;

CREATE OR REPLACE FUNCTION financial_analytics.finance.mask_vendor(value STRING)
RETURNS STRING
RETURN CASE
  WHEN financial_analytics.finance.fn_can_see_sensitive() THEN value
  ELSE 'VENDOR-****'
END;

ALTER TABLE financial_analytics.finance.transactions
ALTER COLUMN employee_id SET MASK financial_analytics.finance.mask_employee_id;

ALTER TABLE financial_analytics.finance.transactions
ALTER COLUMN payment_method SET MASK financial_analytics.finance.mask_payment_method;

ALTER TABLE financial_analytics.finance.transactions
ALTER COLUMN vendor SET MASK financial_analytics.finance.mask_vendor;
