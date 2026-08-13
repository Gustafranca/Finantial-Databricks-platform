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
