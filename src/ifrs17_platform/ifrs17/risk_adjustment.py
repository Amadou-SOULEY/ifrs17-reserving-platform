"""Ajustement pour risque non financier (RA), calibré sur l'erreur standard de Mack."""
from __future__ import annotations

import math
from statistics import NormalDist


def lognormal_risk_adjustment(mean: float, cv: float, confidence: float) -> float:
    """RA = quantile(confidence) - moyenne, pour une loi log-normale.

    Loi log-normale de moyenne `mean` (meilleure estimation) et de coefficient
    de variation `cv` (erreur standard de Mack / réserve) :
        sigma^2 = ln(1 + cv^2),  mu = ln(mean) - sigma^2 / 2.
    Le choix de la loi est une hypothèse d'expert (asymétrie des sinistres).
    """
    if not 0.5 < confidence < 1.0:
        raise ValueError("Niveau de confiance attendu strictement entre 0,5 et 1.")
    if mean < 0 or cv < 0:
        raise ValueError("Moyenne et coefficient de variation doivent être >= 0.")
    if mean == 0 or cv == 0:
        return 0.0
    sigma2 = math.log(1.0 + cv * cv)
    mu = math.log(mean) - sigma2 / 2.0
    z = NormalDist().inv_cdf(confidence)
    return math.exp(mu + math.sqrt(sigma2) * z) - mean


def discounted_risk_adjustment(
    undiscounted_ra: float, undiscounted_reserve: float, bel: float
) -> float:
    """RA actualisé par mise à l'échelle : RA x (BEL / réserve non actualisée).

    Approximation : suppose le même risque relatif avant et après actualisation.
    """
    if undiscounted_reserve == 0:
        return 0.0
    return undiscounted_ra * bel / undiscounted_reserve