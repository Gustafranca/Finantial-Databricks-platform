-- RLS usa session_user() / current_user().
-- Substitua os placeholders pelos e-mails e IDs do seu workspace
-- (owner + service principal do Databricks App).

DELETE FROM financial_analytics.finance.user_access
WHERE user_email IN (
  'owner@example.com',
  '<app-sp-client-id>',
  '<app-sp-name>',
  '<app-sp-id>'
);

INSERT INTO financial_analytics.finance.user_access (user_email, access_level, allowed_department)
VALUES
  ('owner@example.com', 'ALL', NULL),
  ('<app-sp-client-id>', 'ALL', NULL),
  ('<app-sp-name>', 'ALL', NULL),
  ('<app-sp-id>', 'ALL', NULL);
