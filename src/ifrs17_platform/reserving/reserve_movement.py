"""Analyse des mouvements de réserves entre deux arrêtés consécutifs.

Réserves = Chain-Ladder sur payés, NON actualisées (identité exacte). Triangle
d'ouverture = triangle de clôture privé de sa dernière diagonale, de sa
dernière survenance et de son dernier lag (donc 9 lags à l'ouverture si 10 à la
clôture : la dernière survenance mature n'est pas attendue à payer au lag 10).

Pour chaque survenance antérieure i (observée à l'ouverture) :
  attendu_i     = paiement de la période prévu par le modèle d'ouverture
  expérience_i  = effet sur la réserve de l'écart payé réel / payé attendu, les
                  facteurs d'ouverture restant inchangés :
                  latest_clôture x (CDF_ouv - 1) - (réserve_ouv - attendu)
  hypothèses_i  = effet de la mise à jour des facteurs :
                  réserve_clôture - latest_clôture x (CDF_ouv - 1)
Identité : clôture = ouverture - attendu + expérience + hypothèses + nouvelle survenance.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from ifrs17_platform.reserving.chain_ladder import chain_ladder, latest_diagonal


@dataclass(frozen=True)
class MovementResult:
    by_accident_year: pd.DataFrame   # une ligne par survenance antérieure
    new_year_reserve: float          # réserve de clôture de la dernière survenance
    totals: pd.Series                # ouverture, attendu, expérience, hypothèses, nouvelle, clôture

    @property
    def identity_gap(self) -> float:
        t = self.totals
        return float(t["closing"] - (t["opening"] + t["expected_release"]
                     + t["experience"] + t["assumptions"] + t["new_year"]))


def opening_triangle(tri_close: pd.DataFrame) -> pd.DataFrame:
    """Triangle tel qu'il était observé un an plus tôt."""
    n = tri_close.shape[0]
    if tri_close.shape != (n, n) or n < 4:
        raise ValueError("Triangle carré d'au moins 4 survenances requis.")
    op = tri_close.iloc[:-1, :-1].copy()
    for i in range(1, n - 1):
        op.iloc[i, n - i - 1] = np.nan
    return op


def reserve_movement(
    tri_close: pd.DataFrame,
    method: str = "volume",
    tail: float = 1.0,
    floor: float | None = None,
    n_years: int | None = None,
) -> MovementResult:
    tri_open = opening_triangle(tri_close)
    op = chain_ladder(tri_open, method, tail, floor, n_years)
    cl = chain_ladder(tri_close, method, tail, floor, n_years)
    latest_op, lag_op = latest_diagonal(tri_open)
    cols = list(tri_close.columns)

    rows = {}
    for ay in tri_open.index:
        lag = lag_op[ay]
        nxt = cols[cols.index(lag) + 1]
        latest_close = tri_close.loc[ay, nxt]
        in_model = nxt in tri_open.columns
        proj_next = op.projected.loc[ay, nxt] if in_model else latest_op[ay] * tail
        expected = proj_next - latest_op[ay] if in_model else op.reserve[ay]
        cdf_next = op.cdf[nxt] if in_model else tail

        reserve_open = op.reserve[ay]
        reserve_open_assump = latest_close * (cdf_next - 1.0)
        rows[ay] = {
            "reserve_open": reserve_open,
            "expected_paid": expected,
            "actual_paid": latest_close - latest_op[ay],
            "experience": reserve_open_assump - (reserve_open - expected),
            "assumptions": cl.reserve[ay] - reserve_open_assump,
            "reserve_close": cl.reserve[ay],
        }
    table = pd.DataFrame(rows).T
    new_year = float(cl.reserve.iloc[-1])
    totals = pd.Series({
        "opening": table["reserve_open"].sum(),
        "expected_release": -table["expected_paid"].sum(),
        "experience": table["experience"].sum(),
        "assumptions": table["assumptions"].sum(),
        "new_year": new_year,
        "closing": float(cl.reserve.sum()),
    })
    return MovementResult(table, new_year, totals)