# Governança Unity Catalog

| Objeto | Owner sugerido | Classificação |
|---|---|---|
| catalog `financial_analytics` | finance-admin | interno |
| schema `finance` | finance-admin | interno |
| `transactions` | finance-admin | PII em `employee_id`, `payment_method`, `vendor` |
| `predictions` | finance-admin | interno |
| `model_metrics` | finance-admin | interno |
| `audit` | finance-admin | operacional |
| volume `finance_raw` | finance-admin | landing |

## Grupos

| Grupo | Dados | Colunas sensíveis |
|---|---|---|
| finance-admin | todas as linhas | originais |
| finance-manager | departamento em `user_access` | originais |
| finance-employee | departamento em `user_access` | mascaradas |

Regras de linha e máscara estão em `sql/security/`. Não replicar no Python do App.

## Grupos de workspace vs conta

`databricks groups create` cria **WorkspaceGroup**. `GRANT ... TO \`finance-admin\`` e
`is_account_group_member('finance-admin')` exigem grupos de **Account Console**.

Enquanto os account groups não existirem:

- RLS continua válido via `user_access` + `session_user()`
- masks usam `is_account_group_member`; sem o grupo de conta, o valor cai na máscara
- o owner do catalog tem grant direto; os demais usuários entram via grupos ou `user_access`

Passo manual: Account Console → Groups → criar `finance-admin`, `finance-manager`,
`finance-employee` e sincronizar com o Entra ID.
