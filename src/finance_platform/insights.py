"""Insights mensais derivados de agregações reais — números nunca são inventados."""

from __future__ import annotations

from datetime import datetime, timezone

import pandas as pd

from finance_platform.features import aggregate_monthly
from finance_platform.schema import coerce_transactions


def _month_totals(monthly: pd.DataFrame, month_start: pd.Timestamp) -> pd.DataFrame:
    return monthly.loc[monthly["month_start"] == month_start].copy()


def compute_monthly_facts(
    transactions: pd.DataFrame,
    predictions: pd.DataFrame | None = None,
) -> dict:
    tx = coerce_transactions(transactions)
    monthly = aggregate_monthly(tx)
    if monthly.empty:
        return {"error": "sem_dados"}

    months = sorted(monthly["month_start"].unique())
    current = months[-1]
    previous = months[-2] if len(months) > 1 else None

    current_rows = _month_totals(monthly, current)
    current_total = float(current_rows["amount"].sum())
    previous_total = float(_month_totals(monthly, previous)["amount"].sum()) if previous is not None else None
    mom = None
    if previous_total:
        mom = (current_total - previous_total) / previous_total

    by_cat = current_rows.groupby("category", as_index=False)["amount"].sum()
    by_dept = current_rows.groupby("department", as_index=False)["amount"].sum()

    growth_cat = None
    growth_dept = None
    if previous is not None:
        prev_cat = _month_totals(monthly, previous).groupby("category")["amount"].sum()
        prev_dept = _month_totals(monthly, previous).groupby("department")["amount"].sum()
        cat_growth = []
        for _, row in by_cat.iterrows():
            base = float(prev_cat.get(row["category"], 0.0))
            if base > 0:
                cat_growth.append((row["category"], (row["amount"] - base) / base, float(row["amount"])))
        dept_growth = []
        for _, row in by_dept.iterrows():
            base = float(prev_dept.get(row["department"], 0.0))
            if base > 0:
                dept_growth.append((row["department"], (row["amount"] - base) / base, float(row["amount"])))
        growth_cat = max(cat_growth, key=lambda x: x[1]) if cat_growth else None
        growth_dept = max(dept_growth, key=lambda x: x[1]) if dept_growth else None

    forecast_gap = None
    if predictions is not None and not predictions.empty:
        pred = predictions.copy()
        pred["target_month"] = pred["target_month"].astype(str)
        current_key = pd.Timestamp(current).strftime("%Y-%m")
        matched = pred.loc[pred["target_month"] == current_key]
        if not matched.empty:
            predicted_total = float(matched["predicted_amount"].sum())
            forecast_gap = {
                "predicted_total": round(predicted_total, 2),
                "actual_total": round(current_total, 2),
                "difference": round(current_total - predicted_total, 2),
                "difference_pct": round((current_total - predicted_total) / predicted_total, 4)
                if predicted_total
                else None,
            }

    monthly_mean = monthly.groupby(["department", "category"])["amount"].transform("mean")
    monthly_std = monthly.groupby(["department", "category"])["amount"].transform("std").fillna(0)
    flagged = monthly.assign(z=((monthly["amount"] - monthly_mean) / monthly_std.replace(0, pd.NA)))
    anomalies = flagged.loc[
        (flagged["month_start"] == current) & (flagged["z"].abs() >= 2)
    ][["department", "category", "amount", "z"]]

    return {
        "current_month": pd.Timestamp(current).strftime("%Y-%m"),
        "previous_month": pd.Timestamp(previous).strftime("%Y-%m") if previous is not None else None,
        "current_total": round(current_total, 2),
        "previous_total": round(previous_total, 2) if previous_total is not None else None,
        "mom_change_pct": round(mom, 4) if mom is not None else None,
        "top_category": {
            "name": str(by_cat.sort_values("amount", ascending=False).iloc[0]["category"]),
            "amount": round(float(by_cat["amount"].max()), 2),
        },
        "top_department": {
            "name": str(by_dept.sort_values("amount", ascending=False).iloc[0]["department"]),
            "amount": round(float(by_dept["amount"].max()), 2),
        },
        "fastest_growing_category": {
            "name": growth_cat[0],
            "change_pct": round(growth_cat[1], 4),
            "amount": round(growth_cat[2], 2),
        }
        if growth_cat
        else None,
        "fastest_growing_department": {
            "name": growth_dept[0],
            "change_pct": round(growth_dept[1], 4),
            "amount": round(growth_dept[2], 2),
        }
        if growth_dept
        else None,
        "forecast_gap": forecast_gap,
        "anomalies": [
            {
                "department": str(r.department),
                "category": str(r.category),
                "amount": round(float(r.amount), 2),
                "zscore": round(float(r.z), 2),
            }
            for r in anomalies.itertuples()
        ],
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }


def facts_to_bullets(facts: dict) -> list[str]:
    if facts.get("error"):
        return ["Não há dados suficientes para gerar insights."]
    bullets: list[str] = []
    month = facts["current_month"]
    bullets.append(f"Despesas totais de {month}: R$ {facts['current_total']:,.2f}.")
    if facts.get("mom_change_pct") is not None:
        pct = facts["mom_change_pct"] * 100
        direction = "aumentaram" if pct >= 0 else "caíram"
        bullets.append(f"As despesas {direction} {abs(pct):.1f}% em relação a {facts['previous_month']}.")
    top_c = facts["top_category"]
    bullets.append(f"Maior categoria: {top_c['name']} (R$ {top_c['amount']:,.2f}).")
    top_d = facts["top_department"]
    bullets.append(f"Maior departamento: {top_d['name']} (R$ {top_d['amount']:,.2f}).")
    if facts.get("fastest_growing_category"):
        g = facts["fastest_growing_category"]
        bullets.append(
            f"{g['name']} teve o maior crescimento entre categorias ({g['change_pct']*100:.1f}%)."
        )
    if facts.get("fastest_growing_department"):
        g = facts["fastest_growing_department"]
        bullets.append(
            f"{g['name']} teve o maior crescimento entre departamentos ({g['change_pct']*100:.1f}%)."
        )
    if facts.get("forecast_gap"):
        gap = facts["forecast_gap"]
        bullets.append(
            f"Previsto vs realizado: previsto R$ {gap['predicted_total']:,.2f}, "
            f"realizado R$ {gap['actual_total']:,.2f}, diferença R$ {gap['difference']:,.2f}."
        )
    if facts.get("anomalies"):
        a = facts["anomalies"][0]
        bullets.append(
            f"Anomalia: {a['department']}/{a['category']} em R$ {a['amount']:,.2f} (z={a['zscore']})."
        )
    return bullets
