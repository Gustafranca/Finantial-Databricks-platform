"""Guarda de SQL: somente leitura. Bloqueia DML/DDL destrutivo."""

from __future__ import annotations

import re

FORBIDDEN = (
    "DROP",
    "DELETE",
    "UPDATE",
    "INSERT",
    "ALTER",
    "TRUNCATE",
    "MERGE",
    "CREATE",
    "REPLACE",
    "GRANT",
    "REVOKE",
    "COPY",
    "PUT",
    "REMOVE",
    "MSCK",
    "VACUUM",
    "OPTIMIZE",
    "RESTORE",
    "UNDROP",
    "CALL",
    "EXECUTE",
)

_COMMENT = re.compile(r"(--.*?$)|(/\*.*?\*/)", re.MULTILINE | re.DOTALL)
_MULTI = re.compile(r";")


class UnsafeSQLError(ValueError):
    pass


def sanitize_sql(sql: str, allowed_tables: tuple[str, ...] | None = None) -> str:
    if not sql or not sql.strip():
        raise UnsafeSQLError("SQL vazio")

    cleaned = _COMMENT.sub(" ", sql).strip()
    if _MULTI.search(cleaned.rstrip(";")):
        raise UnsafeSQLError("múltiplas statements não são permitidas")

    cleaned = cleaned.rstrip(";").strip()
    tokens = re.findall(r"[A-Za-z_]+", cleaned.upper())
    if not tokens:
        raise UnsafeSQLError("SQL inválido")
    if tokens[0] not in {"SELECT", "WITH", "DESCRIBE", "SHOW", "EXPLAIN"}:
        raise UnsafeSQLError("somente SELECT/WITH/DESCRIBE/SHOW/EXPLAIN são permitidos")

    for token in tokens:
        if token in FORBIDDEN:
            raise UnsafeSQLError(f"operação proibida: {token}")

    if allowed_tables:
        referenced = set(re.findall(r"\b(?:FROM|JOIN)\s+([A-Za-z0-9_.`]+)", cleaned, flags=re.I))
        normalized = {t.replace("`", "").lower() for t in referenced}
        allowed = {t.lower() for t in allowed_tables}
        unknown = {t for t in normalized if t not in allowed and not any(t.endswith(f".{a.split('.')[-1]}") for a in allowed)}
        # permite nomes curtos se o sufixo estiver na allowlist
        still_bad = []
        for table in normalized:
            ok = any(table == a or table.endswith("." + a.split(".")[-1]) or a.endswith("." + table) for a in allowed)
            if not ok:
                still_bad.append(table)
        if still_bad:
            raise UnsafeSQLError(f"tabela não permitida: {', '.join(sorted(still_bad))}")

    return cleaned
