"""Ingestão batch CSV → Delta. Idempotente por fingerprint do arquivo e transaction_id."""

from __future__ import annotations

import argparse
import hashlib
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from finance_platform.config import Settings, get_settings
from finance_platform.schema import TRANSACTION_COLUMNS, coerce_transactions
from finance_platform.validate import drop_duplicates, validate_transactions


@dataclass
class IngestReport:
    source_file: str
    fingerprint: str
    skipped: bool
    records_read: int
    records_valid: int
    records_invalid: int
    records_duplicate: int
    records_inserted: int


def file_fingerprint(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def discover_csv_files(input_dir: Path) -> list[Path]:
    """Apenas YYYY-MM.csv na raiz do volume — ignora _curated e outros."""
    return sorted(
        p
        for p in input_dir.glob("????-??.csv")
        if p.is_file() and not p.name.startswith("_")
    )


def read_csv(path: Path) -> pd.DataFrame:
    return pd.read_csv(path)


def ingest_frame(
    frame: pd.DataFrame,
    existing_ids: set[str],
    source_file: str,
    fingerprint: str,
    already_ingested: bool,
) -> tuple[pd.DataFrame, pd.DataFrame, IngestReport]:
    if already_ingested:
        empty = coerce_transactions(pd.DataFrame())
        return empty, empty, IngestReport(
            source_file=source_file,
            fingerprint=fingerprint,
            skipped=True,
            records_read=len(frame),
            records_valid=0,
            records_invalid=0,
            records_duplicate=0,
            records_inserted=0,
        )

    result = validate_transactions(frame)
    fresh, duplicated = drop_duplicates(result.valid, existing_ids)
    report = IngestReport(
        source_file=source_file,
        fingerprint=fingerprint,
        skipped=False,
        records_read=len(frame),
        records_valid=len(result.valid),
        records_invalid=len(result.invalid),
        records_duplicate=len(duplicated),
        records_inserted=len(fresh),
    )
    inserted = fresh.copy()
    inserted["source_file"] = source_file
    inserted["ingested_at"] = datetime.now(timezone.utc).isoformat()
    errors = result.invalid.copy()
    if not errors.empty:
        errors["source_file"] = source_file
        errors["fingerprint"] = fingerprint
    return inserted, errors, report


def ingest_directory(
    input_dir: Path,
    existing_ids: set[str] | None = None,
    known_fingerprints: set[str] | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame, list[IngestReport]]:
    known_ids = set(existing_ids or set())
    known_fps = set(known_fingerprints or set())
    inserted_parts: list[pd.DataFrame] = []
    error_parts: list[pd.DataFrame] = []
    reports: list[IngestReport] = []

    for path in discover_csv_files(input_dir):
        fingerprint = file_fingerprint(path)
        frame = read_csv(path)
        inserted, errors, report = ingest_frame(
            frame=frame,
            existing_ids=known_ids,
            source_file=path.name,
            fingerprint=fingerprint,
            already_ingested=fingerprint in known_fps,
        )
        reports.append(report)
        if report.skipped:
            continue
        known_fps.add(fingerprint)
        if not inserted.empty:
            known_ids.update(inserted["transaction_id"].astype(str))
            inserted_parts.append(inserted)
        if not errors.empty:
            error_parts.append(errors)

    all_inserted = (
        pd.concat(inserted_parts, ignore_index=True)
        if inserted_parts
        else coerce_transactions(pd.DataFrame())
    )
    all_errors = pd.concat(error_parts, ignore_index=True) if error_parts else pd.DataFrame()
    return all_inserted, all_errors, reports


def _spark_frame(spark, frame: pd.DataFrame):
    work = frame.copy()
    if "date" in work.columns:
        work["date"] = pd.to_datetime(work["date"], errors="coerce")
    if "ingested_at" in work.columns:
        work["ingested_at"] = pd.to_datetime(work["ingested_at"], errors="coerce")
    return spark.createDataFrame(work)


def merge_transactions(spark, inserted: pd.DataFrame, settings: Settings) -> None:
    """MERGE idempotente por transaction_id. Não duplica em reprocessamento."""
    if inserted.empty:
        return
    tx_table = settings.table("transactions")
    staging = _spark_frame(spark, inserted)
    staging.createOrReplaceTempView("_stg_transactions")
    spark.sql(
        f"""
        MERGE INTO {tx_table} AS t
        USING _stg_transactions AS s
        ON t.transaction_id = s.transaction_id
        WHEN NOT MATCHED THEN INSERT *
        """
    )


def persist_on_databricks(
    inserted: pd.DataFrame,
    errors: pd.DataFrame,
    reports: list[IngestReport],
    settings: Settings,
) -> None:
    """Persiste no Unity Catalog com MERGE (transactions) + append (erros/controle)."""
    from pyspark.sql import SparkSession

    spark = SparkSession.builder.getOrCreate()
    merge_transactions(spark, inserted, settings)

    if not errors.empty:
        _spark_frame(spark, errors).write.mode("append").saveAsTable(settings.table("ingestion_errors"))

    meta_rows = [
        {
            "source_file": r.source_file,
            "fingerprint": r.fingerprint,
            "skipped": r.skipped,
            "records_read": r.records_read,
            "records_valid": r.records_valid,
            "records_invalid": r.records_invalid,
            "records_duplicate": r.records_duplicate,
            "records_inserted": r.records_inserted,
            "ingested_at": datetime.now(timezone.utc).isoformat(),
        }
        for r in reports
        if not r.skipped
    ]
    if meta_rows:
        spark.createDataFrame(pd.DataFrame(meta_rows)).write.mode("append").saveAsTable(
            settings.table("file_ingestions")
        )


def load_existing_state(settings: Settings) -> tuple[set[str], set[str]]:
    try:
        from pyspark.sql import SparkSession

        spark = SparkSession.builder.getOrCreate()
        ids: set[str] = set()
        fps: set[str] = set()
        tx = settings.table("transactions")
        files = settings.table("file_ingestions")
        if spark.catalog.tableExists(tx):
            ids = {row.transaction_id for row in spark.table(tx).select("transaction_id").collect()}
        if spark.catalog.tableExists(files):
            fps = {row.fingerprint for row in spark.table(files).select("fingerprint").collect()}
        return ids, fps
    except Exception:
        return set(), set()


def main(argv: list[str] | None = None) -> list[IngestReport]:
    parser = argparse.ArgumentParser(description="Ingere CSVs mensais de forma idempotente.")
    parser.add_argument("--input", default=None, help="Diretório local ou Volume UC")
    parser.add_argument("--persist", action="store_true", help="Grava no Unity Catalog")
    args = parser.parse_args(argv)

    settings = get_settings()
    input_dir = Path(args.input or settings.volume_path)
    existing_ids, known_fps = load_existing_state(settings) if args.persist else (set(), set())
    inserted, errors, reports = ingest_directory(input_dir, existing_ids, known_fps)

    if args.persist:
        persist_on_databricks(inserted, errors, reports, settings)

    for report in reports:
        print(report)
    print(
        f"Inserted={sum(r.records_inserted for r in reports)} "
        f"invalid={sum(r.records_invalid for r in reports)} "
        f"skipped={sum(1 for r in reports if r.skipped)}"
    )
    return reports


if __name__ == "__main__":
    main()
