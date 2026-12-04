-- Quem vê o quê. RLS (02) e máscaras (03) usam session_user()/current_user().
--   access_level = 'ALL'  -> todas as linhas, sem máscara
--   access_level = 'DEPT' -> só allowed_department, com máscara nas colunas sensíveis
--
-- O App consulta com a identidade de quem o abriu (user_api_scopes: [sql]), então o
-- service principal do App NÃO precisa estar aqui. Coloque aqui as pessoas (ou use os
-- grupos finance-admin / finance-manager) e o service principal que roda o JOB em prod.

DELETE FROM financial_analytics.finance.user_access
WHERE user_email IN ('owner@example.com', 'manager.ti@example.com');

INSERT INTO financial_analytics.finance.user_access (user_email, access_level, allowed_department)
VALUES
  ('owner@example.com', 'ALL', NULL),
  ('manager.ti@example.com', 'DEPT', 'TI');
