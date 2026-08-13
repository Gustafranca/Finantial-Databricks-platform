"""Gerador de despesas sintéticas com sazonalidade, tendência e outliers."""

from __future__ import annotations

import argparse
from calendar import monthrange
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

from finance_platform.schema import (
    CATEGORIES,
    CATEGORY_BASE_AMOUNT,
    DEPARTMENT_CATEGORY_WEIGHTS,
    DEPARTMENTS,
    PAYMENT_METHODS,
    TRANSACTION_COLUMNS,
    VENDORS_BY_CATEGORY,
)

MONTHLY_GROWTH = 0.008
OUTLIER_RATE = 0.02
OUTLIER_MULTIPLIER_RANGE = (3.0, 8.0)

SEASONALITY: dict[str, dict[int, float]] = {
    "Viagens": {1: 0.65, 2: 0.75, 3: 1.05, 4: 1.15, 5: 1.10, 6: 1.25, 7: 1.35, 8: 1.05, 9: 1.10, 10: 1.20, 11: 1.15, 12: 0.70},
    "Marketing Digital": {1: 0.80, 2: 0.85, 3: 0.95, 4: 1.00, 5: 1.05, 6: 1.05, 7: 0.95, 8: 1.00, 9: 1.10, 10: 1.25, 11: 1.70, 12: 1.85},
    "Alimentacao": {1: 0.90, 2: 0.95, 3: 1.00, 4: 1.00, 5: 1.05, 6: 1.05, 7: 1.10, 8: 1.05, 9: 1.00, 10: 1.00, 11: 1.05, 12: 0.85},
    "Treinamento": {1: 1.20, 2: 1.25, 3: 1.15, 4: 1.00, 5: 0.90, 6: 0.80, 7: 0.70, 8: 0.85, 9: 1.10, 10: 1.15, 11: 1.05, 12: 0.60},
    "Infraestrutura": {m: 1.0 + 0.02 * ((m % 3) - 1) for m in range(1, 13)},
    "Software": {m: 1.0 for m in range(1, 13)},
    "Equipamentos": {1: 1.40, 2: 0.90, 3: 0.95, 4: 1.00, 5: 1.05, 6: 1.10, 7: 0.85, 8: 0.90, 9: 1.05, 10: 1.10, 11: 1.00, 12: 0.80},
    "Consultoria": {1: 0.90, 2: 0.95, 3: 1.10, 4: 1.15, 5: 1.10, 6: 1.05, 7: 0.85, 8: 0.90, 9: 1.10, 10: 1.15, 11: 1.05, 12: 0.75},
}

DEPARTMENT_HEADCOUNT = {
    "TI": 28,
    "RH": 14,
    "Financeiro": 16,
    "Comercial": 24,
    "Operacoes": 22,
    "Marketing": 16,
}


def _month_range(start: date, end: date) -> list[date]:
    months: list[date] = []
    current = date(start.year, start.month, 1)
    last = date(end.year, end.month, 1)
    while current <= last:
        months.append(current)
        if current.month == 12:
            current = date(current.year + 1, 1, 1)
        else:
            current = date(current.year, current.month + 1, 1)
    return months


def _employees() -> dict[str, list[str]]:
    employees: dict[str, list[str]] = {}
    offset = 1
    for dept, count in DEPARTMENT_HEADCOUNT.items():
        employees[dept] = [f"EMP-{i:04d}" for i in range(offset, offset + count)]
        offset += count
    return employees


def _pick(rng: np.random.Generator, items: list[str], weights: list[float] | None = None) -> str:
    if weights is None:
        return items[int(rng.integers(0, len(items)))]
    probs = np.array(weights, dtype=float)
    probs = probs / probs.sum()
    return items[int(rng.choice(len(items), p=probs))]


def generate_month(
    year: int,
    month: int,
    n_transactions: int,
    rng: np.random.Generator,
    employees: dict[str, list[str]],
    trend_index: int,
) -> pd.DataFrame:
    days = monthrange(year, month)[1]
    trend = (1 + MONTHLY_GROWTH) ** trend_index
    rows: list[dict[str, object]] = []

    for seq in range(1, n_transactions + 1):
        department = DEPARTMENTS[int(rng.choice(len(DEPARTMENTS), p=[0.22, 0.12, 0.14, 0.20, 0.18, 0.14]))]
        weights = DEPARTMENT_CATEGORY_WEIGHTS[department]
        category = _pick(rng, list(weights), list(weights.values()))
        vendor = _pick(rng, list(VENDORS_BY_CATEGORY[category]))
        employee_id = _pick(rng, employees[department])
        payment_method = _pick(rng, list(PAYMENT_METHODS), [0.45, 0.30, 0.18, 0.07])
        base, sigma = CATEGORY_BASE_AMOUNT[category]
        seasonal = SEASONALITY.get(category, {}).get(month, 1.0)
        amount = float(rng.lognormal(mean=np.log(base * seasonal * trend), sigma=sigma))
        if rng.random() < OUTLIER_RATE:
            amount *= float(rng.uniform(*OUTLIER_MULTIPLIER_RANGE))
        amount = round(max(amount, 10.0), 2)
        day = int(rng.integers(1, days + 1))
        rows.append(
            {
                "transaction_id": f"TXN-{year}{month:02d}-{seq:05d}",
                "date": date(year, month, day).isoformat(),
                "employee_id": employee_id,
                "department": department,
                "category": category,
                "vendor": vendor,
                "amount": amount,
                "payment_method": payment_method,
                "cost_center": f"CC-{department[:3].upper()}-{employee_id[-2:]}",
            }
        )

    return pd.DataFrame(rows, columns=TRANSACTION_COLUMNS)


def generate_dataset(
    start: date,
    end: date,
    rows_per_month: int = 450,
    seed: int = 42,
) -> dict[str, pd.DataFrame]:
    rng = np.random.default_rng(seed)
    employees = _employees()
    months = _month_range(start, end)
    result: dict[str, pd.DataFrame] = {}
    for idx, month_start in enumerate(months):
        jitter = int(rng.integers(-40, 41))
        n_rows = max(80, rows_per_month + jitter)
        frame = generate_month(
            month_start.year,
            month_start.month,
            n_rows,
            rng,
            employees,
            trend_index=idx,
        )
        result[month_start.strftime("%Y-%m")] = frame
    return result


def write_monthly_csvs(dataset: dict[str, pd.DataFrame], output_dir: Path) -> list[Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    for period, frame in dataset.items():
        path = output_dir / f"{period}.csv"
        frame.to_csv(path, index=False)
        written.append(path)
    return written


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Gera CSVs mensais sintéticos de despesas.")
    parser.add_argument("--start", default="2024-01", help="YYYY-MM inicial")
    parser.add_argument("--end", default="2026-07", help="YYYY-MM final")
    parser.add_argument("--rows-per-month", type=int, default=450)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--output", default="data/output")
    return parser.parse_args(argv)


def _parse_ym(value: str) -> date:
    year, month = value.split("-")
    return date(int(year), int(month), 1)


def main(argv: list[str] | None = None) -> list[Path]:
    args = parse_args(argv)
    dataset = generate_dataset(
        start=_parse_ym(args.start),
        end=_parse_ym(args.end),
        rows_per_month=args.rows_per_month,
        seed=args.seed,
    )
    paths = write_monthly_csvs(dataset, Path(args.output))
    print(f"Wrote {len(paths)} monthly CSV files to {args.output}")
    return paths


if __name__ == "__main__":
    main()
