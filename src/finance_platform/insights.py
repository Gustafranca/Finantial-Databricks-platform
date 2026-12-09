"""Insights mensais derivados de agregações reais — números nunca são inventados."""

from __future__ import annotations

from datetime import datetime, timezone

import pandas as pd

from finance_platform.features import aggregate_monthly
from finance_platform.schema import coerce_transactions


def _month_totals(monthly: pd.DataFrame, month_start: pd.Timestamp) -> pd.DataFrame:
    return monthly.loc[monthly["month_start"] == month_start].copy()


def latest_predictions(predictions: pd.DataFrame | None) -> pd.DataFrame:
    """Uma previsão por mês-alvo/série: a gerada por último (re-execuções substituem)."""
    if predictions is None or predictions.empty:
        return pd.DataFrame(columns=["target_month", "department", "category", "predicted_amount"])
    pred = predictions.copy()
    pred["target_month"] = pred["target_month"].astype(str)
    pred["predicted_amount"] = pd.to_numeric(pred["predicted_amount"], errors="coerce")
    if "generated_at" in pred.columns:
        pred["generated_at"] = pd.to_datetime(pred["generated_at"], errors="coerce")
        newest = pred.groupby("target_month")["generated_at"].transform("max")
        pred = pred.loc[pred["generated_at"].eq(newest) | newest.isna()]
    return pred.reset_index(drop=True)


def compute_monthly_facts(
    transactions: pd.DataFrame | None,
    predictions: pd.DataFrame | None = None,
    monthly: pd.DataFrame | None = None,
) -> dict:
    """Fatos do último mês. Aceita transações brutas ou agregados mensais."""
    if monthly is None:
        monthly = aggregate_monthly(coerce_transactions(transactions))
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
    pred = latest_predictions(predictions)
    if not pred.empty:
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

    # z-score do mês atual contra o histórico ANTERIOR (o próprio mês não entra na média)
    history = monthly.loc[monthly["month_start"] < current]
    stats = history.groupby(["department", "category"])["amount"].agg(["mean", "std"]).reset_index()
    flagged = current_rows.merge(stats, on=["department", "category"], how="inner")
    flagged = flagged.loc[flagged["std"].fillna(0) > 0]
    flagged = flagged.assign(z=(flagged["amount"] - flagged["mean"]) / flagged["std"])
    anomalies = flagged.loc[flagged["z"].abs() >= 2].sort_values("z", key=abs, ascending=False)[
        ["department", "category", "amount", "z"]
    ]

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


def _records(frame: pd.DataFrame, money_cols: tuple[str, ...] = ("amount",), limit: int | None = None) -> list[dict]:
    work = frame.head(limit) if limit is not None else frame
    rows: list[dict] = []
    for rec in work.to_dict(orient="records"):
        out: dict = {}
        for key, value in rec.items():
            if key in money_cols or key.endswith("_amount") or key in {"current", "previous", "predicted_amount"}:
                out[key] = None if pd.isna(value) else round(float(value), 2)
            elif key == "mom_pct" and value is not None and not pd.isna(value):
                out[key] = round(float(value), 4)
            elif hasattr(value, "strftime"):
                out[key] = value.strftime("%Y-%m") if key in {"month", "month_start", "target_month"} else str(value)
            else:
                out[key] = None if pd.isna(value) else value
        rows.append(out)
    return rows


def _mom_breakdown(transactions: pd.DataFrame, column: str) -> list[dict]:
    work = transactions.copy()
    work["month"] = pd.to_datetime(work["date"]).dt.to_period("M")
    months = sorted(work["month"].unique())
    if not months:
        return []
    current = months[-1]
    previous = months[-2] if len(months) > 1 else None
    now = work.loc[work["month"] == current].groupby(column)["amount"].sum()
    prev = (
        work.loc[work["month"] == previous].groupby(column)["amount"].sum()
        if previous is not None
        else pd.Series(dtype=float)
    )
    rows: list[dict] = []
    for key, value in now.items():
        base = float(prev.get(key, 0.0)) if previous is not None else None
        rows.append(
            {
                column: str(key),
                "current": round(float(value), 2),
                "previous": round(base, 2) if base is not None else None,
                "mom_pct": round((float(value) - base) / base, 4) if base else None,
            }
        )
    return sorted(rows, key=lambda item: item["current"], reverse=True)


def build_chat_context(
    transactions: pd.DataFrame,
    predictions: pd.DataFrame | None = None,
) -> dict:
    """Agregações compactas para o LLM — nunca o dataset bruto."""
    tx = coerce_transactions(transactions)
    tx = tx.dropna(subset=["date", "amount"])
    if tx.empty:
        return {"error": "sem_dados"}

    facts = compute_monthly_facts(tx, predictions)
    facts.pop("generated_at", None)
    if facts.get("anomalies"):
        facts["anomalies"] = facts["anomalies"][:8]

    dates = pd.to_datetime(tx["date"])
    monthly = aggregate_monthly(tx)
    month_period = dates.dt.to_period("M")
    current_month = sorted(month_period.unique())[-1]
    current_tx = tx.loc[month_period == current_month]

    monthly_totals = (
        monthly.groupby("month_start", as_index=False)["amount"]
        .sum()
        .assign(month=lambda frame: pd.to_datetime(frame["month_start"]).dt.strftime("%Y-%m"))
        [["month", "amount"]]
    )
    top_vendors = (
        current_tx.groupby("vendor", as_index=False)["amount"].sum().sort_values("amount", ascending=False)
    )
    top_pairs = (
        current_tx.groupby(["department", "category"], as_index=False)["amount"]
        .sum()
        .sort_values("amount", ascending=False)
    )
    payments = (
        current_tx.groupby("payment_method", as_index=False)["amount"]
        .sum()
        .sort_values("amount", ascending=False)
    )

    pred_rows: list[dict] = []
    pred = latest_predictions(predictions)
    if not pred.empty:
        grouped = (
            pred.dropna(subset=["predicted_amount"])
            .groupby(["target_month", "department"], as_index=False)["predicted_amount"]
            .sum()
            .sort_values(["target_month", "predicted_amount"], ascending=[True, False])
        )
        pred_rows = _records(grouped, money_cols=("predicted_amount",), limit=48)

    return {
        "n_transactions": int(len(tx)),
        "date_min": dates.min().strftime("%Y-%m-%d"),
        "date_max": dates.max().strftime("%Y-%m-%d"),
        "current_month": str(current_month),
        "departments": sorted(tx["department"].dropna().astype(str).unique().tolist()),
        "categories": sorted(tx["category"].dropna().astype(str).unique().tolist()),
        "facts": facts,
        "by_department": _mom_breakdown(tx, "department"),
        "by_category": _mom_breakdown(tx, "category"),
        "monthly_totals": _records(monthly_totals),
        "top_vendors_current_month": _records(top_vendors, limit=15),
        "top_department_category_current_month": _records(top_pairs, limit=20),
        "payment_methods_current_month": _records(payments),
        "predictions_by_department": pred_rows,
    }


def brl(value: float) -> str:
    """R$ no formato brasileiro: R$ 938.631,88."""
    return "R$ " + f"{value:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def pct(fraction: float, signed: bool = False) -> str:
    """Fração -> porcentagem brasileira: 0.979 -> 97,9%."""
    text = f"{fraction * 100:+.1f}%" if signed else f"{abs(fraction) * 100:.1f}%"
    return text.replace(".", ",")


def facts_to_bullets(facts: dict) -> list[str]:
    """Frases prontas, com números já formatados. São elas que vão para o LLM redigir:
    o modelo nunca recebe frações cruas para converter (antes escrevia "-0,0049%" para -0,5%)."""
    if facts.get("error"):
        return ["Não há dados suficientes para gerar insights."]
    bullets: list[str] = []
    month = facts["current_month"]
    bullets.append(f"Despesas totais de {month}: {brl(facts['current_total'])}.")
    if facts.get("mom_change_pct") is not None:
        direction = "aumentaram" if facts["mom_change_pct"] >= 0 else "caíram"
        bullets.append(
            f"As despesas {direction} {pct(facts['mom_change_pct'])} "
            f"em relação a {facts['previous_month']}."
        )
    top_c = facts["top_category"]
    bullets.append(f"Maior categoria: {top_c['name']} ({brl(top_c['amount'])}).")
    top_d = facts["top_department"]
    bullets.append(f"Maior departamento: {top_d['name']} ({brl(top_d['amount'])}).")
    if facts.get("fastest_growing_category"):
        g = facts["fastest_growing_category"]
        bullets.append(
            f"{g['name']} teve o maior crescimento entre categorias ({pct(g['change_pct'], True)})."
        )
    if facts.get("fastest_growing_department"):
        g = facts["fastest_growing_department"]
        bullets.append(
            f"{g['name']} teve o maior crescimento entre departamentos "
            f"({pct(g['change_pct'], True)})."
        )
    if facts.get("forecast_gap"):
        gap = facts["forecast_gap"]
        bullets.append(
            f"Previsto vs realizado: previsto {brl(gap['predicted_total'])}, "
            f"realizado {brl(gap['actual_total'])}, diferença {brl(gap['difference'])}."
        )
    if facts.get("anomalies"):
        a = facts["anomalies"][0]
        z = f"{abs(a['zscore']):.1f}".replace(".", ",")
        side = "acima" if a["zscore"] > 0 else "abaixo"
        bullets.append(
            f"Fora do padrão: {a['department']}/{a['category']} com {brl(a['amount'])}, "
            f"{z} desvios-padrão {side} da média histórica."
        )
    return bullets
