"""Construction de triangles de développement à partir du format long."""
from __future__ import annotations

import pandas as pd


def to_triangle(
    df: pd.DataFrame,
    entity_code: int,
    value: str = "paid",
    valuation_year: int | None = None,
) -> pd.DataFrame:
    """Triangle (lignes = survenance, colonnes = lag) pour une entité.

    Si valuation_year est fourni, seules les cellules observées
    (année calendaire <= valuation_year) sont conservées ; le reste est NaN.
    """
    sub = df[df["entity_code"] == entity_code]
    if sub.empty:
        raise ValueError(f"Entité {entity_code} absente des données.")
    if valuation_year is not None:
        sub = sub[sub["calendar_year"] <= valuation_year]
    tri = sub.pivot(index="accident_year", columns="dev_lag", values=value)
    return tri.sort_index().sort_index(axis=1)


def is_cumulative_monotone(tri: pd.DataFrame) -> bool:
    """Vrai si chaque ligne est croissante (attendu pour des payés cumulés)."""
    diffs = tri.diff(axis=1).iloc[:, 1:]
    return bool((diffs.dropna(how="all").fillna(0) >= -1e-9).all().all())

def premium_by_accident_year(df: pd.DataFrame, entity_code: int) -> pd.Series:
    """Prime nette acquise par année de survenance (valeur au premier lag)."""
    sub = df[(df["entity_code"] == entity_code) & (df["dev_lag"] == df["dev_lag"].min())]
    if sub.empty:
        raise ValueError(f"Entité {entity_code} absente des données.")
    return sub.set_index("accident_year")["premium_net"].sort_index()