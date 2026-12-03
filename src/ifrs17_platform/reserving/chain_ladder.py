"""Méthode Chain-Ladder sur triangle cumulé (implémentation manuelle)."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd


@dataclass(frozen=True)
class ChainLadderResult:
    """Résultat d'un Chain-Ladder pour un triangle."""

    factors: pd.Series      # facteurs de développement individuels (lag j -> j+1)
    cdf: pd.Series          # facteurs cumulés jusqu'à l'ultime, par lag
    latest: pd.Series       # dernière diagonale observée, par survenance
    ultimate: pd.Series     # charge ultime estimée, par survenance
    reserve: pd.Series      # ultime - dernier cumul observé
    projected: pd.DataFrame # triangle complété (carré)


def development_factors(
    tri: pd.DataFrame,
    method: str = "volume",
    floor: float | None = None,
    n_years: int | None = None,
) -> pd.Series:
    """Facteurs de développement entre lags consécutifs.

    - "volume" : somme des C(i,j+1) / somme des C(i,j) (pondéré par le volume).
    - "simple" : moyenne arithmétique des rapports individuels C(i,j+1)/C(i,j).
    Seules les survenances où les DEUX lags sont observés sont utilisées.

    floor : valeur plancher des facteurs (ex. 1.0). Un facteur < 1 sur un cumul
    de paiements implique des paiements négatifs futurs, ce qui est rarement
    acceptable ; c'est un choix d'expert à documenter. None = pas de plancher.

    n_years : si renseigné, chaque facteur n'utilise que les n survenances les
    PLUS RÉCENTES disponibles (ex. 5). Utile quand le rythme de règlement a
    changé : les anciennes années ne représentent plus le comportement actuel.
    None = toutes les survenances.
    """
    if method not in ("volume", "simple"):
        raise ValueError(f"Méthode inconnue : {method!r} (attendu 'volume' ou 'simple')")

    cols = list(tri.columns)
    factors = {}
    for j, k in zip(cols[:-1], cols[1:]):
        mask = tri[j].notna() & tri[k].notna()
        if not mask.any():
            raise ValueError(f"Aucune donnée pour estimer le facteur {j}->{k}.")
        rows = tri.index[mask]
        if n_years is not None:
            rows = rows[-n_years:]   # index trié : les dernières lignes = les plus récentes
        num, den = tri.loc[rows, k], tri.loc[rows, j]
        if (den <= 0).any():
            raise ValueError(f"Cumuls nuls ou négatifs au lag {j} : facteur non défini.")
        f = num.sum() / den.sum() if method == "volume" else (num / den).mean()
        factors[j] = max(f, floor) if floor is not None else f
    return pd.Series(factors, name="age_to_age")


def cumulative_factors(factors: pd.Series, tail: float = 1.0) -> pd.Series:
    """Facteurs cumulés vers l'ultime : CDF(j) = f_j x f_(j+1) x ... x tail."""
    values = factors.to_numpy(dtype=float)
    cdf = np.empty(len(values) + 1)
    cdf[-1] = tail
    for i in range(len(values) - 1, -1, -1):
        cdf[i] = cdf[i + 1] * values[i]
    last_lag = factors.index[-1] + 1
    return pd.Series(cdf, index=list(factors.index) + [last_lag], name="cdf")


def latest_diagonal(tri: pd.DataFrame) -> tuple[pd.Series, pd.Series]:
    """Dernier cumul observé et son lag, pour chaque survenance."""
    lags = tri.apply(lambda row: row.last_valid_index(), axis=1)
    if lags.isna().any():
        raise ValueError("Survenance sans aucune donnée observée.")
    latest = pd.Series({i: tri.loc[i, lags[i]] for i in tri.index}, name="latest")
    return latest, lags.astype(int)


def chain_ladder(
    tri: pd.DataFrame,
    method: str = "volume",
    tail: float = 1.0,
    floor: float | None = None,
    n_years: int | None = None,
) -> ChainLadderResult:
    """Applique le Chain-Ladder à un triangle cumulé (NaN sous la diagonale)."""
    factors = development_factors(tri, method, floor, n_years)
    cdf = cumulative_factors(factors, tail)
    latest, lags = latest_diagonal(tri)

    ultimate = pd.Series(
        {i: latest[i] * cdf[lags[i]] for i in tri.index}, name="ultimate"
    )
    reserve = (ultimate - latest).rename("reserve")

    # Triangle complété : chaque cellule future = cellule précédente x facteur
    projected = tri.copy()
    cols = list(tri.columns)
    for i in tri.index:
        for j, k in zip(cols[:-1], cols[1:]):
            if pd.isna(projected.loc[i, k]):
                projected.loc[i, k] = projected.loc[i, j] * factors[j]

    return ChainLadderResult(factors, cdf, latest, ultimate, reserve, projected)