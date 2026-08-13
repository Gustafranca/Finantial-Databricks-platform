-- Column masking: employee_id e payment_method são sensíveis.
-- Admin e manager veem valor original. Employee recebe máscara.

CREATE OR REPLACE FUNCTION financial_analytics.finance.mask_employee_id(value STRING)
RETURNS STRING
RETURN CASE
  WHEN is_account_group_member('finance-admin')
    OR is_account_group_member('finance-manager')
  THEN value
  ELSE concat(left(value, 4), '****')
END;

CREATE OR REPLACE FUNCTION financial_analytics.finance.mask_payment_method(value STRING)
RETURNS STRING
RETURN CASE
  WHEN is_account_group_member('finance-admin')
    OR is_account_group_member('finance-manager')
  THEN value
  ELSE 'REDACTED'
END;

CREATE OR REPLACE FUNCTION financial_analytics.finance.mask_vendor(value STRING)
RETURNS STRING
RETURN CASE
  WHEN is_account_group_member('finance-admin')
    OR is_account_group_member('finance-manager')
  THEN value
  ELSE 'VENDOR-****'
END;

ALTER TABLE financial_analytics.finance.transactions
ALTER COLUMN employee_id SET MASK financial_analytics.finance.mask_employee_id;

ALTER TABLE financial_analytics.finance.transactions
ALTER COLUMN payment_method SET MASK financial_analytics.finance.mask_payment_method;

ALTER TABLE financial_analytics.finance.transactions
ALTER COLUMN vendor SET MASK financial_analytics.finance.mask_vendor;
