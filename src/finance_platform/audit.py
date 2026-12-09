"""Observabilidade do pipeline — tabela finance.audit."""

from __future__ import annotations

from contextlib import contextmanager
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any, Iterator
from uuid import uuid4

import pandas as pd

from finance_platform.config import Settings, get_settings


@dataclass
class AuditRecord:
    execution_id: str
    pipeline_name: str
    task_name: str
    execution_time: str
    status: str
    records_processed: int
    model_version: str | None
    error_message: str | None
    extra: str | None = None


def new_execution_id() -> str:
    return str(uuid4())


def build_audit(
    pipeline_name: str,
    task_name: str,
    status: str,
    records_processed: int = 0,
    model_version: str | None = None,
    error_message: str | None = None,
    execution_id: str | None = None,
    extra: str | None = None,
) -> AuditRecord:
    return AuditRecord(
        execution_id=execution_id or new_execution_id(),
        pipeline_name=pipeline_name,
        task_name=task_name,
        execution_time=datetime.now(timezone.utc).isoformat(),
        status=status,
        records_processed=records_processed,
        model_version=model_version,
        error_message=error_message,
        extra=extra,
    )


def persist_audit(record: AuditRecord, settings: Settings | None = None) -> None:
    settings = settings or get_settings()
    try:
        from pyspark.sql import SparkSession
    except ImportError:
        print(f"audit_local {asdict(record)}")
        return
    from finance_platform.delta import append

    spark = SparkSession.builder.getOrCreate()
    append(spark, pd.DataFrame([asdict(record)]), settings.table("audit"))


def run_audited(task_name: str, fn, *args: Any, pipeline_name: str = "finance-monthly", **kwargs: Any):
    execution_id = kwargs.pop("execution_id", new_execution_id())
    try:
        result = fn(*args, **kwargs)
        count = getattr(result, "__len__", lambda: 0)()
        persist_audit(
            build_audit(
                pipeline_name=pipeline_name,
                task_name=task_name,
                status="SUCCESS",
                records_processed=count if isinstance(count, int) else 0,
                execution_id=execution_id,
            )
        )
        return result
    except Exception as exc:
        persist_audit(
            build_audit(
                pipeline_name=pipeline_name,
                task_name=task_name,
                status="FAILED",
                error_message=str(exc),
                execution_id=execution_id,
            )
        )
        raise


@dataclass
class AuditContext:
    """Preenchido pela task durante a execução; gravado ao final (sucesso ou falha)."""

    records_processed: int = 0
    model_version: str | None = None
    extra: str | None = None
    status: str = "SUCCESS"
    details: dict[str, Any] = field(default_factory=dict)


@contextmanager
def audited(
    task_name: str,
    pipeline_name: str = "finance-monthly",
    settings: Settings | None = None,
) -> Iterator[AuditContext]:
    """Grava uma linha em finance.audit com SUCCESS, o status escolhido, ou FAILED + erro.

    with audited("train_model") as audit:
        ...
        audit.records_processed = n
    """
    ctx = AuditContext()
    try:
        yield ctx
    except Exception as exc:
        persist_audit(
            build_audit(
                pipeline_name=pipeline_name,
                task_name=task_name,
                status="FAILED",
                records_processed=ctx.records_processed,
                model_version=ctx.model_version,
                error_message=f"{type(exc).__name__}: {exc}"[:2000],
                extra=ctx.extra,
            ),
            settings,
        )
        raise
    persist_audit(
        build_audit(
            pipeline_name=pipeline_name,
            task_name=task_name,
            status=ctx.status,
            records_processed=ctx.records_processed,
            model_version=ctx.model_version,
            extra=ctx.extra,
        ),
        settings,
    )
