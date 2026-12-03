"""Modèle de Mack (1993) : erreur standard de la réserve Chain-Ladder.

Hypothèses du modèle (distribution-free) :
  E[C(i,j+1) | C(i,j)]   = f_j x C(i,j)
  Var[C(i,j+1) | C(i,j)] = sigma_j^2 x C(i,j)
Cette implémentation : facteurs pondérés par le volume, queue = 1, sans plancher.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd


@dataclass(frozen=True)
class MackResult:
    factors: pd.Series       # facteurs f_j
    sigma2: pd.Series        # variances sigma_j^2 (la dernière est extrapolée)
    ultimate: pd.Series
    reserve: pd.Series       # par survenance
    se: pd.Series            # erreur standard de la réserve, par survenance
    total_reserve: float
    total_se: float          # erreur standard de la réserve totale

    @property
    def total_cv(self) -> float:
        """Coefficient de variation de la réserve totale (se / réserve)."""
        return self.total_se / self.total_reserve if self.total_reserve else float("nan")


def mack(tri: pd.DataFrame, n_years: int | None = None) -> MackResult:
    """Erreur standard de Mack sur un triangle cumulé carré (NaN sous la diagonale).

    n_years : fenêtre (n survenances récentes) pour estimer f_j, sigma_j^2 et le
    volume S_j. Adaptation du modèle original (qui utilise toutes les années) :
    cohérente avec un Chain-Ladder à fenêtre, mais non validée par une référence
    publiée. None = modèle de Mack standard.
    """
    if n_years is not None and n_years < 2:
        raise ValueError("n_years doit valoir au moins 2 pour estimer une variance.")
    n = tri.shape[1]
    if tri.shape[0] != n:
        raise ValueError("Triangle carré requis (autant de survenances que de lags).")
    if n < 4:
        raise ValueError("Au moins 4 périodes de développement sont nécessaires.")

    cols = list(tri.columns)
    f = np.empty(n - 1)
    s2 = np.full(n - 1, np.nan)
    vol = np.empty(n - 1)       # S_j = somme des C(i,j) utilisés pour estimer f_j

    for m, (j, k) in enumerate(zip(cols[:-1], cols[1:])):
        rows = tri.index[tri[j].notna() & tri[k].notna()]
        if n_years is not None:
            rows = rows[-n_years:]
        c_j, c_k = tri.loc[rows, j], tri.loc[rows, k]
        if (c_j <= 0).any():
            raise ValueError(f"Cumuls nuls ou négatifs au lag {j} : Mack non défini.")
        f[m] = c_k.sum() / c_j.sum()
        vol[m] = c_j.sum()
        if len(rows) >= 2:
            s2[m] = (c_j * (c_k / c_j - f[m]) ** 2).sum() / (len(rows) - 1)

    # Dernière variance (une seule observation) : extrapolation de Mack
    a, b = s2[n - 3], s2[n - 4]          # sigma_{n-2}^2 et sigma_{n-3}^2
    s2[n - 2] = min(a * a / b if b > 0 else 0.0, min(a, b))

    # Triangle projeté (queue = 1)
    chat = tri.to_numpy(dtype=float).copy()
    for r in range(n):
        for m in range(n - 1):
            if np.isnan(chat[r, m + 1]):
                chat[r, m + 1] = chat[r, m] * f[m]
    ult = chat[:, -1]
    lagpos = tri.notna().sum(axis=1).to_numpy() - 1     # dernier lag observé (0-indexé)
    latest = np.array([tri.to_numpy()[r, lagpos[r]] for r in range(n)])

    mse = np.zeros(n)
    cross = np.zeros(n)
    for r in range(n):
        for m in range(lagpos[r], n - 1):
            mse[r] += s2[m] / f[m] ** 2 * (1.0 / chat[r, m] + 1.0 / vol[m])
            cross[r] += 2.0 * s2[m] / (f[m] ** 2 * vol[m])
    mse_i = ult ** 2 * mse
    total_mse = mse_i.sum() + sum(ult[r] * ult[r + 1:].sum() * cross[r] for r in range(n))

    reserve = pd.Series(ult - latest, index=tri.index, name="reserve")
    return MackResult(
        factors=pd.Series(f, index=cols[:-1], name="f"),
        sigma2=pd.Series(s2, index=cols[:-1], name="sigma2"),
        ultimate=pd.Series(ult, index=tri.index, name="ultimate"),
        reserve=reserve,
        se=pd.Series(np.sqrt(mse_i), index=tri.index, name="se"),
        total_reserve=float(reserve.sum()),
        total_se=float(np.sqrt(total_mse)),
    )