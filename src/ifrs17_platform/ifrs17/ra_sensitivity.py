"""Sensibilité du risk adjustment (RA) aux hypothèses d'incertitude.

Le RA de base vient d'une loi log-normale calée sur la réserve et le CV de Mack, prise à
un niveau de confiance donné. Ici on rejoue ce calcul avec d'autres hypothèses :
plancher sur le CV, marge d'erreur de modèle, niveau de confiance plus élevé.
Le RA est ensuite actualisé comme dans la chaîne principale (facteur BEL / réserve).
"""
from __future__ import annotations

from dataclasses import dataclass
from math import exp, log, sqrt
from statistics import NormalDist

import pandas as pd


@dataclass(frozen=True)
class Scenario:
    name: str
    confidence: float = 0.75
    cv_floor: float | None = None      # CV minimal (ex. 0.05 pour 5 %)
    cv_model_error: float | None = None  # CV d'erreur de modèle, ajouté en quadrature


def lognormal_ra(mean: float, cv: float, confidence: float) -> float:
    """RA non actualisé = quantile log-normal au niveau de confiance - moyenne."""
    if not 0.5 < confidence < 1.0:
        raise ValueError("confidence doit être strictement entre 0,5 et 1.")
    if mean <= 0 or cv <= 0:
        return 0.0
    s2 = log(1.0 + cv**2)
    mu = log(mean) - s2 / 2.0
    quantile = exp(mu + sqrt(s2) * NormalDist().inv_cdf(confidence))
    return quantile - mean


def adjusted_cv(cv: float, scenario: Scenario) -> float:
    if scenario.cv_model_error:
        cv = sqrt(cv**2 + scenario.cv_model_error**2)
    if scenario.cv_floor:
        cv = max(cv, scenario.cv_floor)
    return cv


def ra_by_entity(lic: pd.DataFrame, cv: pd.Series, scenario: Scenario) -> pd.DataFrame:
    """RA et LIC par entité (monnaie locale et monnaie de groupe) pour un scénario.

    lic : colonnes reserve_undiscounted, bel, bel_rep, lic, lic_rep ; index = entité
    cv  : coefficient de variation de Mack (en fraction, pas en %), même index
    """
    rows = {}
    for code, r in lic.iterrows():
        ra_undisc = lognormal_ra(r["reserve_undiscounted"], adjusted_cv(cv[code], scenario),
                                 scenario.confidence)
        scale = r["bel"] / r["reserve_undiscounted"]          # actualisation du RA
        ra_local = ra_undisc * scale
        fx = r["bel_rep"] / r["bel"]                          # conversion en monnaie de groupe
        rows[code] = {"ra": ra_local, "ra_rep": ra_local * fx,
                      "lic_rep": r["bel_rep"] + ra_local * fx}
    return pd.DataFrame.from_dict(rows, orient="index")


def ra_sensitivity(lic: pd.DataFrame, cv: pd.Series, scenarios: list[Scenario]) -> pd.DataFrame:
    """Tableau groupe : une ligne par scénario (le premier sert de référence)."""
    bel_group = lic["bel_rep"].sum()
    out, base_ra = [], None
    for sc in scenarios:
        d = ra_by_entity(lic, cv, sc)
        ra = d["ra_rep"].sum()
        base_ra = ra if base_ra is None else base_ra
        out.append({
            "scenario": sc.name,
            "confidence": sc.confidence,
            "ra_group": ra,
            "ra_pct_bel": 100 * ra / bel_group,
            "lic_group": d["lic_rep"].sum(),
            "ra_vs_base_x": ra / base_ra,
        })
    return pd.DataFrame(out).set_index("scenario")