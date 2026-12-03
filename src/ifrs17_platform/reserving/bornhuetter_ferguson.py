"""Méthode de Bornhuetter-Ferguson sur triangle cumulé."""
from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from ifrs17_platform.reserving.chain_ladder import (
    chain_ladder,
    cumulative_factors,
    development_factors,
    latest_diagonal,
)


@dataclass(frozen=True)
class BFResult:
    """Résultat d'un Bornhuetter-Ferguson."""

    prior_ultimate: pd.Series   # ultime a priori = prime x ratio S/P a priori
    pct_developed: pd.Series    # part déjà développée = 1 / CDF
    latest: pd.Series
    reserve: pd.Series          # a priori x (1 - 1/CDF)
    ultimate: pd.Series         # dernier cumul + réserve


def select_prior_loss_ratio(
    tri: pd.DataFrame, premium: pd.Series, n_years: int = 3,
    method: str = "volume", tail: float = 1.0, floor: float | None = None,
    n_years_factors: int | None = None,
) -> float:
    """Ratio S/P a priori = ultime Chain-Ladder / prime, sur les n survenances
    les PLUS ANCIENNES (les plus développées, donc les plus fiables).

    Limite à documenter : suppose que le niveau de sinistralité des années
    anciennes reste représentatif des récentes (cycle tarifaire ignoré).
    """
    res = chain_ladder(tri, method, tail, floor, n_years_factors)
    years = list(tri.index[:n_years])
    return float(res.ultimate[years].sum() / premium[years].sum())


def bornhuetter_ferguson(
    tri: pd.DataFrame,
    premium: pd.Series,
    prior_loss_ratio: float | pd.Series,
    method: str = "volume",
    tail: float = 1.0,
    floor: float | None = None,
    n_years_factors: int | None = None,
) -> BFResult:
    """BF : ultime = dernier cumul + a priori x part restant à développer."""
    missing = [ay for ay in tri.index if ay not in premium.index]
    if missing:
        raise ValueError(f"Primes manquantes pour les survenances : {missing}")
    premium = premium.loc[tri.index]

    if isinstance(prior_loss_ratio, pd.Series):
        elr = prior_loss_ratio.loc[tri.index]
    else:
        elr = pd.Series(float(prior_loss_ratio), index=tri.index)

    factors = development_factors(tri, method, floor, n_years_factors)
    cdf = cumulative_factors(factors, tail)
    latest, lags = latest_diagonal(tri)

    pct_developed = pd.Series({i: 1.0 / cdf[lags[i]] for i in tri.index})
    prior_ultimate = premium * elr
    reserve = prior_ultimate * (1.0 - pct_developed)
    ultimate = latest + reserve
    return BFResult(
        prior_ultimate.rename("prior_ultimate"),
        pct_developed.rename("pct_developed"),
        latest,
        reserve.rename("reserve"),
        ultimate.rename("ultimate"),
    )


def cape_cod_loss_ratio(
    tri: pd.DataFrame, premium: pd.Series,
    method: str = "volume", tail: float = 1.0, floor: float | None = None,
    n_years_factors: int | None = None,
) -> float:
    """Ratio S/P a priori de type Cape Cod (Stanard-Bühlmann).

    ELR = somme des derniers cumuls / somme des (prime x part développée).
    Le dénominateur est la "prime consommée" : chaque survenance pèse selon sa
    maturité. Utilise TOUTES les années (pas seulement les anciennes).
    Limite : suppose un niveau de sinistralité homogène entre survenances
    (pas de correction de tendance ni de cycle tarifaire).
    """
    missing = [ay for ay in tri.index if ay not in premium.index]
    if missing:
        raise ValueError(f"Primes manquantes pour les survenances : {missing}")
    factors = development_factors(tri, method, floor, n_years_factors)
    cdf = cumulative_factors(factors, tail)
    latest, lags = latest_diagonal(tri)
    pct = pd.Series({i: 1.0 / cdf[lags[i]] for i in tri.index})
    used_premium = (premium.loc[tri.index] * pct).sum()
    return float(latest.sum() / used_premium)