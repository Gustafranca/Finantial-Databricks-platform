"""Escrita em Delta respeitando o schema da tabela (DDL é a fonte da verdade).

pandas guarda datas como texto ISO ou datetime; sem conversão, um append com
`overwriteSchema` trocaria TIMESTAMP por STRING. Aqui cada coluna é convertida
para o tipo da tabela de destino e colunas desconhecidas fazem a escrita falhar.
"""

from __future__ import annotations

import pandas as pd


def typed_frame(spark, frame: pd.DataFrame, table_name: str, drop_unknown: bool = False):
    """DataFrame Spark com as colunas e tipos exatos de `table_name`."""
    from pyspark.sql import functions as F

    target = spark.table(table_name).schema
    unknown = set(frame.columns) - {f.name for f in target.fields}
    if unknown and not drop_unknown:
        raise ValueError(f"colunas fora do schema de {table_name}: {sorted(unknown)}")
    from pyspark.sql.types import IntegralType, StringType, StructField, StructType

    names = [f.name for f in target.fields]
    rows = [
        [_as_text(record.get(name)) for name in names]
        for record in frame.to_dict(orient="records")
    ]
    # tudo como texto no pandas -> Spark; o cast abaixo aplica o tipo da tabela
    as_text = StructType([StructField(name, StringType(), True) for name in names])
    sdf = spark.createDataFrame(rows, schema=as_text)
    columns = []
    for f in target.fields:
        col = F.col(f.name)
        if isinstance(f.dataType, IntegralType):
            col = col.cast("double")  # "12.0" (int com NaN no pandas) -> 12
        columns.append(col.cast(f.dataType).alias(f.name))
    return sdf.select(columns)


def _as_text(value) -> str | None:
    if value is None:
        return None
    try:
        if pd.isna(value):
            return None
    except (TypeError, ValueError):
        pass
    if hasattr(value, "isoformat"):
        return value.isoformat()
    return str(value)


def append(spark, frame: pd.DataFrame, table_name: str, drop_unknown: bool = False) -> int:
    if frame.empty:
        return 0
    typed_frame(spark, frame, table_name, drop_unknown).write.mode("append").saveAsTable(table_name)
    return len(frame)


def replace_where(spark, frame: pd.DataFrame, table_name: str, column: str) -> int:
    """Substitui só as linhas com os mesmos valores de `column` (ex.: target_month)."""
    if frame.empty:
        return 0
    values = sorted({str(v) for v in frame[column].dropna()})
    spark.sql(f"DELETE FROM {table_name} WHERE {column} IN ({', '.join(_quote(v) for v in values)})")
    return append(spark, frame, table_name)


def _quote(value: str) -> str:
    return "'" + value.replace("\\", "\\\\").replace("'", "\\'") + "'"


def monthly_spend(spark, transactions_table: str) -> pd.DataFrame:
    """Agregação mensal feita no Spark: só ~48 séries x N meses chegam ao driver."""
    return spark.sql(
        f"""
        SELECT date_trunc('MONTH', date) AS month_start, department, category,
               CAST(sum(amount) AS DOUBLE) AS amount
        FROM {transactions_table}
        WHERE date IS NOT NULL AND amount IS NOT NULL
          AND department IS NOT NULL AND category IS NOT NULL
        GROUP BY ALL
        """
    ).toPandas()
