-- RLS na camada de dados (Unity Catalog), não na UI.
-- Admin vê tudo. Manager/employee veem apenas o departamento em user_access.

CREATE OR REPLACE FUNCTION financial_analytics.finance.fn_rls_department(department STRING)
RETURNS BOOLEAN
RETURN
  is_account_group_member('finance-admin')
  OR EXISTS (
    SELECT 1
    FROM financial_analytics.finance.user_access ua
    WHERE lower(ua.user_email) IN (lower(session_user()), lower(current_user()))
      AND (
        ua.access_level = 'ALL'
        OR ua.allowed_department = department
      )
  );

ALTER TABLE financial_analytics.finance.transactions
SET ROW FILTER financial_analytics.finance.fn_rls_department ON (department);

ALTER TABLE financial_analytics.finance.predictions
SET ROW FILTER financial_analytics.finance.fn_rls_department ON (department);
