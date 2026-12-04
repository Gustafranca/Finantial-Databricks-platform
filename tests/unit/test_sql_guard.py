import pytest

from finance_platform.sql_guard import UnsafeSQLError, sanitize_sql


@pytest.mark.unit
@pytest.mark.parametrize(
    "sql",
    [
        "DROP TABLE financial_analytics.finance.transactions",
        "DELETE FROM financial_analytics.finance.transactions",
        "UPDATE financial_analytics.finance.transactions SET amount = 0",
        "INSERT INTO financial_analytics.finance.transactions VALUES (1)",
        "ALTER TABLE financial_analytics.finance.transactions ADD COLUMN x INT",
        "TRUNCATE TABLE financial_analytics.finance.transactions",
        "SELECT 1; DROP TABLE t",
    ],
)
def test_blocks_destructive_sql(sql: str):
    with pytest.raises(UnsafeSQLError):
        sanitize_sql(sql)


@pytest.mark.unit
def test_allows_select():
    cleaned = sanitize_sql(
        "SELECT department, sum(amount) FROM financial_analytics.finance.transactions GROUP BY 1",
        allowed_tables=("financial_analytics.finance.transactions",),
    )
    assert cleaned.upper().startswith("SELECT")


@pytest.mark.unit
def test_rejects_unknown_table():
    with pytest.raises(UnsafeSQLError):
        sanitize_sql(
            "SELECT * FROM hive_metastore.default.secret",
            allowed_tables=("financial_analytics.finance.transactions",),
        )


ALLOWED = (
    "financial_analytics.finance.transactions",
    "financial_analytics.finance.predictions",
)
NS = ("financial_analytics", "finance")


@pytest.mark.unit
@pytest.mark.parametrize(
    "sql",
    [
        # mesmo nome de tabela em outro catálogo/schema
        "SELECT * FROM other_catalog.hr.transactions",
        # segunda tabela num join com vírgula
        "SELECT * FROM transactions t, financial_analytics.finance.user_access u",
        # tabela proibida escondida numa subconsulta
        "SELECT * FROM (SELECT * FROM financial_analytics.finance.user_access) x",
        # funções com custo/efeito colateral
        "SELECT ai_query('databricks-llama-4-maverick', vendor) FROM transactions",
        "SELECT http_request('https://example.com')",
        "SELECT * FROM read_files('/Volumes/financial_analytics/finance/finance_raw')",
        "SHOW TABLES",
    ],
)
def test_blocks_bypasses(sql: str):
    with pytest.raises(UnsafeSQLError):
        sanitize_sql(sql, allowed_tables=ALLOWED, default_namespace=NS)


@pytest.mark.unit
def test_allows_harmless_functions_and_qualifies_short_names():
    out = sanitize_sql(
        "WITH m AS (SELECT replace(vendor, 'a', 'b') v, amount FROM transactions) "
        "SELECT v, sum(amount) FROM m GROUP BY v",
        allowed_tables=ALLOWED,
        default_namespace=NS,
    )
    assert "financial_analytics.finance.transactions" in out
    assert out.rstrip().upper().endswith("LIMIT 1000")
