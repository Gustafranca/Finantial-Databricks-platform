"""Contrato de dados compartilhado entre gerador, ingestão, ML e App."""

from __future__ import annotations

from typing import Final

import pandas as pd

TRANSACTION_COLUMNS: Final[list[str]] = [
    "transaction_id",
    "date",
    "employee_id",
    "department",
    "category",
    "vendor",
    "amount",
    "payment_method",
    "cost_center",
]

TRANSACTION_DTYPES: Final[dict[str, str]] = {
    "transaction_id": "string",
    "date": "datetime64[ns]",
    "employee_id": "string",
    "department": "string",
    "category": "string",
    "vendor": "string",
    "amount": "float64",
    "payment_method": "string",
    "cost_center": "string",
}

DEPARTMENTS: Final[tuple[str, ...]] = (
    "TI",
    "RH",
    "Financeiro",
    "Comercial",
    "Operacoes",
    "Marketing",
)

CATEGORIES: Final[tuple[str, ...]] = (
    "Infraestrutura",
    "Software",
    "Viagens",
    "Alimentacao",
    "Treinamento",
    "Equipamentos",
    "Consultoria",
    "Marketing Digital",
)

PAYMENT_METHODS: Final[tuple[str, ...]] = (
    "Cartao Corporativo",
    "Transferencia",
    "Boleto",
    "Debito",
)

VENDORS_BY_CATEGORY: Final[dict[str, tuple[str, ...]]] = {
    "Infraestrutura": ("AWS Cloud", "Azure Infra", "Equinix DC", "Cisco Systems"),
    "Software": ("Microsoft 365", "Salesforce", "Atlassian", "JetBrains"),
    "Viagens": ("LATAM Airlines", "Airbnb for Work", "Localiza", "Hotelaria BR"),
    "Alimentacao": ("Sodexo", "iFood Beneficios", "Restaurante Central"),
    "Treinamento": ("Alura Empresas", "Coursera Business", "DataCamp"),
    "Equipamentos": ("Dell Technologies", "Lenovo", "Apple Business"),
    "Consultoria": ("Accenture", "Thoughtworks", "McKinsey Digital"),
    "Marketing Digital": ("Google Ads", "Meta Business", "LinkedIn Ads"),
}

DEPARTMENT_CATEGORY_WEIGHTS: Final[dict[str, dict[str, float]]] = {
    "TI": {
        "Infraestrutura": 0.38,
        "Software": 0.28,
        "Equipamentos": 0.14,
        "Consultoria": 0.10,
        "Treinamento": 0.06,
        "Viagens": 0.02,
        "Alimentacao": 0.01,
        "Marketing Digital": 0.01,
    },
    "RH": {
        "Treinamento": 0.30,
        "Alimentacao": 0.25,
        "Consultoria": 0.15,
        "Software": 0.12,
        "Viagens": 0.08,
        "Equipamentos": 0.05,
        "Infraestrutura": 0.03,
        "Marketing Digital": 0.02,
    },
    "Financeiro": {
        "Software": 0.28,
        "Consultoria": 0.22,
        "Treinamento": 0.12,
        "Infraestrutura": 0.10,
        "Viagens": 0.10,
        "Alimentacao": 0.08,
        "Equipamentos": 0.07,
        "Marketing Digital": 0.03,
    },
    "Comercial": {
        "Viagens": 0.32,
        "Alimentacao": 0.18,
        "Marketing Digital": 0.16,
        "Software": 0.12,
        "Treinamento": 0.08,
        "Consultoria": 0.07,
        "Equipamentos": 0.05,
        "Infraestrutura": 0.02,
    },
    "Operacoes": {
        "Equipamentos": 0.26,
        "Infraestrutura": 0.22,
        "Alimentacao": 0.16,
        "Consultoria": 0.12,
        "Software": 0.10,
        "Viagens": 0.08,
        "Treinamento": 0.05,
        "Marketing Digital": 0.01,
    },
    "Marketing": {
        "Marketing Digital": 0.48,
        "Consultoria": 0.14,
        "Software": 0.12,
        "Viagens": 0.10,
        "Alimentacao": 0.06,
        "Treinamento": 0.05,
        "Equipamentos": 0.03,
        "Infraestrutura": 0.02,
    },
}

CATEGORY_BASE_AMOUNT: Final[dict[str, tuple[float, float]]] = {
    "Infraestrutura": (4200.0, 0.22),
    "Software": (1800.0, 0.18),
    "Viagens": (2400.0, 0.35),
    "Alimentacao": (180.0, 0.25),
    "Treinamento": (950.0, 0.30),
    "Equipamentos": (3200.0, 0.40),
    "Consultoria": (7800.0, 0.28),
    "Marketing Digital": (3600.0, 0.32),
}


def empty_transactions() -> pd.DataFrame:
    frame = pd.DataFrame({col: pd.Series(dtype=TRANSACTION_DTYPES[col]) for col in TRANSACTION_COLUMNS})
    return frame


def coerce_transactions(frame: pd.DataFrame) -> pd.DataFrame:
    out = frame.copy()
    for col in TRANSACTION_COLUMNS:
        if col not in out.columns:
            out[col] = pd.NA
    out = out[TRANSACTION_COLUMNS]
    out["date"] = pd.to_datetime(out["date"], errors="coerce")
    out["amount"] = pd.to_numeric(out["amount"], errors="coerce")
    for col in TRANSACTION_COLUMNS:
        if col not in {"date", "amount"}:
            out[col] = out[col].astype("string")
    return out
