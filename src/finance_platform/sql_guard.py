"""Guarda de SQL do chat: somente leitura, tabelas permitidas, sem funções perigosas.

O limite real de acesso são os grants do Unity Catalog (o App consulta com a identidade do
usuário). Esta guarda é a segunda camada: faz o parse do SQL (sqlglot, dialeto Databricks)
em vez de procurar palavras, então:
- só aceita UMA instrução SELECT (CTEs e UNION incluídos);
- confere TODA referência de tabela, inclusive joins com vírgula e subconsultas, contra a
  allowlist com nome completo (catalog.schema.tabela);
- recusa funções que leem arquivos, chamam rede ou LLMs (custo e exfiltração);
- devolve o SQL regenerado a partir da árvore validada, com LIMIT.
"""

from __future__ import annotations

import logging

import sqlglot
from sqlglot import exp
from sqlglot.errors import ParseError

DIALECT = "databricks"
logging.getLogger("sqlglot").setLevel(logging.ERROR)
DEFAULT_MAX_ROWS = 1000

FORBIDDEN_NODES = (
    exp.Insert,
    exp.Update,
    exp.Delete,
    exp.Merge,
    exp.Create,
    exp.Drop,
    exp.Alter,
    exp.Command,
    exp.Set,
    exp.Use,
)

# funções com efeito colateral, custo por chamada ou acesso fora das tabelas
FORBIDDEN_FUNCTION_PREFIXES = ("ai_", "vector_search", "read_", "http_", "remote_", "secret")
FORBIDDEN_FUNCTIONS = {"java_method", "reflect", "try_reflect", "current_metastore", "sleep"}


class UnsafeSQLError(ValueError):
    pass


def _function_name(node: exp.Expression) -> str:
    if isinstance(node, exp.Anonymous):
        return str(node.this).lower()
    return (node.sql_name() if hasattr(node, "sql_name") else type(node).__name__).lower()


def _full_name(table: exp.Table, default_namespace: tuple[str, str] | None) -> str:
    parts = [p.name for p in (table.args.get("catalog"), table.args.get("db")) if p is not None]
    if len(parts) < 2 and default_namespace:
        parts = list(default_namespace)[: 2 - len(parts)] + parts
    return ".".join([*parts, table.name]).lower()


def sanitize_sql(
    sql: str,
    allowed_tables: tuple[str, ...] | None = None,
    default_namespace: tuple[str, str] | None = None,
    max_rows: int = DEFAULT_MAX_ROWS,
) -> str:
    """Valida e devolve o SQL seguro para executar. Lança UnsafeSQLError se recusar.

    allowed_tables: nomes completos (catalog.schema.tabela). Nomes curtos só valem se
    default_namespace=(catalog, schema) for informado.
    """
    if not sql or not sql.strip():
        raise UnsafeSQLError("SQL vazio")
    try:
        statements = [s for s in sqlglot.parse(sql, read=DIALECT) if s is not None]
    except ParseError as exc:
        raise UnsafeSQLError(f"SQL inválido: {str(exc).splitlines()[0]}") from exc
    if len(statements) != 1:
        raise UnsafeSQLError("múltiplas statements não são permitidas")
    tree = statements[0]

    if not isinstance(tree, exp.Query):
        raise UnsafeSQLError("somente consultas SELECT são permitidas")
    for node in tree.walk():
        if isinstance(node, FORBIDDEN_NODES):
            raise UnsafeSQLError(f"operação proibida: {type(node).__name__.upper()}")
        if isinstance(node, exp.Func):
            name = _function_name(node)
            if name in FORBIDDEN_FUNCTIONS or name.startswith(FORBIDDEN_FUNCTION_PREFIXES):
                raise UnsafeSQLError(f"função não permitida: {name}")

    cte_names = {cte.alias_or_name.lower() for cte in tree.find_all(exp.CTE)}
    allowed = set()
    for name in allowed_tables or ():
        name = name.replace("`", "").lower()
        if name.count(".") == 2:
            allowed.add(name)
        elif default_namespace:
            allowed.add(".".join([*default_namespace, name]).lower())
    for table in tree.find_all(exp.Table):
        if not isinstance(table.this, exp.Identifier):
            raise UnsafeSQLError("funções de tabela não são permitidas")
        if not table.args.get("db") and table.name.lower() in cte_names:
            continue
        full = _full_name(table, default_namespace)
        if allowed_tables is not None and full not in allowed:
            raise UnsafeSQLError(f"tabela não permitida: {full}")
        # o SQL executado usa sempre o nome completo que foi validado
        if full.count(".") == 2:
            catalog, db, _ = full.split(".")
            table.set("catalog", exp.to_identifier(catalog))
            table.set("db", exp.to_identifier(db))

    limited = exp.select("*").from_(tree.subquery("q")).limit(max_rows)
    return limited.sql(dialect=DIALECT)
