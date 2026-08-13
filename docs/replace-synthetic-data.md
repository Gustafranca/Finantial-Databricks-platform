# Como substituir dados sintéticos por dados reais

A arquitetura não muda. O gerador é apenas a Task 1 do workflow.

1. Desligue ou pause a task `generate_csv` no job `finance-monthly-pipeline`.
2. Publique os CSVs reais no volume:
   `/Volumes/financial_analytics/finance/finance_raw/YYYY-MM.csv`
3. Mantenha o contrato de colunas:
   `transaction_id,date,employee_id,department,category,vendor,amount,payment_method,cost_center`
4. Se o arquivo real tiver colunas extras, ignore-as na ingestão; se faltar coluna, o registro vai para `ingestion_errors`.
5. Rode a partir de `ingest_csv`. A idempotência usa SHA-256 do arquivo + `transaction_id`.
6. Retrene o modelo no ciclo mensal seguinte. O App e o Serving continuam iguais.

Mapeamento sugerido a partir de ERP/cartão corporativo:

| Origem típica | Coluna destino |
|---|---|
| document_number / invoice_id | transaction_id |
| posting_date | date |
| employee_code | employee_id |
| cost_center_dept | department |
| gl_account / expense_type | category |
| supplier_name | vendor |
| net_amount | amount |
| payment_type | payment_method |
| cost_center | cost_center |
