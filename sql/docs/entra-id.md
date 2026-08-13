# Microsoft Entra ID e MFA

O App **não** implementa login próprio. A identidade é a do Databricks.

## O que o administrador precisa fazer (manual)

1. No Azure Portal, configure o Databricks como enterprise application (SSO SAML ou OIDC).
2. Habilite Microsoft Authenticator na Conditional Access do Entra ID (MFA).
3. Sincronize usuários e grupos para o Databricks Account Console.
4. Crie os grupos de conta:
   - `finance-admin`
   - `finance-manager`
   - `finance-employee`
5. Atribua usuários aos grupos. Managers de um departamento entram em `finance-manager`
   e devem ter linha em `financial_analytics.finance.user_access`.
6. No Databricks App, use **User authorization** (on-behalf-of) para que SELECT
   respeite RLS e masks do usuário, não do service principal do App.

## O que este repositório já faz

- Sem username/password, JWT próprio ou tabela de senhas.
- RLS e column masking no Unity Catalog.
- O App lê `DATABRICKS_USER` injetado pelo runtime do Databricks Apps.
