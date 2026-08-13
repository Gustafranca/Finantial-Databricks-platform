"""Observabilidade do pipeline — tabela finance.audit."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from typing import Any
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
    spark = SparkSession.builder.getOrCreate()
    spark.createDataFrame(pd.DataFrame([asdict(record)])).write.mode("append").saveAsTable(
        settings.table("audit")
    )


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
