"""Flux futurs de paiements et actualisation (courbe de taux au comptant)."""
from __future__ import annotations

import numpy as np
import pandas as pd


def future_cash_flows(
    tri: pd.DataFrame, projected: pd.DataFrame, valuation_year: int
) -> pd.DataFrame:
    """Paiements futurs NON actualisés, par survenance et par date de paiement.

    Paiement incrémental = différence entre deux cumuls projetés consécutifs.
    Une cellule (survenance AY, lag L) est réglée durant l'année calendaire
    AY + L - 1 ; hypothèse : paiement en milieu d'année, donc à
    t = (AY + L - 1) - valuation_year - 0.5 années après l'arrêté.

    Retourne un DataFrame : lignes = survenances, colonnes = t (en années).
    """
    incr = projected.diff(axis=1)
    incr.iloc[:, 0] = projected.iloc[:, 0]

    flows: dict[int, dict[float, float]] = {}
    for ay in tri.index:
        for lag in tri.columns:
            if pd.isna(tri.loc[ay, lag]):
                t = (ay + lag - 1) - valuation_year - 0.5
                flows.setdefault(ay, {})[t] = float(incr.loc[ay, lag])

    out = pd.DataFrame(flows).T.reindex(tri.index).fillna(0.0)
    return out.sort_index(axis=1)


def spot_rates_at(times, tenors, spot_rates) -> np.ndarray:
    """Taux au comptant interpolés linéairement ; plats au-delà des extrémités."""
    return np.interp(np.asarray(times, dtype=float), tenors, spot_rates)


def discount_factors(times, tenors, spot_rates) -> pd.Series:
    """Facteurs d'actualisation DF(t) = (1 + r(t))^(-t)."""
    t = np.asarray(times, dtype=float)
    r = spot_rates_at(t, tenors, spot_rates)
    return pd.Series((1.0 + r) ** (-t), index=t, name="discount_factor")