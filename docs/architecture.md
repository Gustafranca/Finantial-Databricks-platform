# Arquitetura

```
CSV mensal → Volume UC → Job de ingestão → Delta (transactions)
        → Feature engineering temporal → XGBoost → MLflow / UC Model Registry
        → gate de promoção (alias production) → predictions (lote, com histórico)
        → Databricks App → Insights / SQL read-only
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
| Training | `notebooks/05_train.py` + MLflow (local: `jobs/run_step.py --step train`) |
| Promotion | `notebooks/06_evaluate_promote.py` (baseline + produção) |
| Inference | `notebooks/07_predict.py` escreve Delta em lote |
| Application | Streamlit consulta Delta e o endpoint LLM |
