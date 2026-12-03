"""Consolidation groupe : total, sous-totaux par devise, sensibilité au change."""
from __future__ import annotations

import pandas as pd


def consolidate(df_rep: pd.DataFrame, columns: list[str]) -> pd.Series:
    """Total groupe = somme des montants convertis (colonnes c_rep)."""
    return pd.Series({c: df_rep[f"{c}_rep"].sum() for c in columns})


def by_currency(df_rep: pd.DataFrame, column: str) -> pd.DataFrame:
    """Montant local, montant converti et poids dans le groupe, par devise."""
    g = df_rep.groupby("currency").agg(
        local=(column, "sum"), reporting=(f"{column}_rep", "sum"), n_entities=(column, "size")
    )
    g["share_pct"] = 100 * g["reporting"] / g["reporting"].sum()
    return g


def fx_sensitivity(
    df_rep: pd.DataFrame, column: str, reporting_currency: str, shock: float = 0.10
) -> pd.Series:
    """Variation du total groupe si une devise perd `shock` (ex. 10 %) face à la
    devise de reporting. Effet de conversion seul : les montants locaux sont inchangés.
    La devise de reporting elle-même est exclue (sans objet)."""
    by_ccy = df_rep.groupby("currency")[f"{column}_rep"].sum()
    by_ccy = by_ccy.drop(reporting_currency, errors="ignore")
    return -shock * by_ccy