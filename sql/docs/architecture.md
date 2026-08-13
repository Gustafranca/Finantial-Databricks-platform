# Arquitetura

```
CSV mensal → Volume UC → Job de ingestão → Delta (transactions)
        → Feature engineering temporal → XGBoost → MLflow / UC Model Registry
        → Model Serving → predictions → Databricks App → Insights / SQL read-only
```

Identidade:

```
Usuário → Microsoft Entra ID → MFA (Authenticator) → Databricks → App
       → User Authorization → Unity Catalog (RBAC + RLS + masks)
```

Não há banco PostgreSQL, frontend React, Airflow ou autenticação própria.

## Por que não Bronze/Silver/Gold

O CSV já chega estruturado com o contrato final. A única transformação é validação
e rejeição de inválidos. Medalhão artificial aumentaria custo sem ganho.

## Separação

| Camada | Responsável |
|---|---|
| Training | `jobs/run_step.py --step train` + MLflow |
| Inference | Model Serving / `predict` escreve Delta |
| Application | Streamlit consulta Delta e o endpoint LLM |
