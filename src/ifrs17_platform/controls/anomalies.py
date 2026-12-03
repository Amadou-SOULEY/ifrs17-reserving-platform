"""Détection d'anomalies dans les facteurs de développement individuels."""
from __future__ import annotations

import numpy as np
import pandas as pd

OUTLIER_COLUMNS = ["accident_year", "lag", "ratio", "median", "modified_z"]


def link_ratios(tri: pd.DataFrame) -> pd.DataFrame:
    """Facteurs individuels C(i, j+1) / C(i, j), colonne j = passage du lag j au lag j+1."""
    ratios = tri.shift(-1, axis=1) / tri
    ratios = ratios.replace([np.inf, -np.inf], np.nan)
    return ratios.iloc[:, :-1]


def flag_link_ratio_outliers(
    tri: pd.DataFrame, threshold: float = 3.5, min_points: int = 5
) -> pd.DataFrame:
    """Repère les facteurs individuels atypiques dans chaque colonne.

    Utilise le z-score modifié (Iglewicz-Hoaglin), robuste aux valeurs extrêmes :
        z = 0,6745 x (x - médiane) / MAD,  MAD = médiane des |x - médiane|
    Un |z| > 3,5 est le seuil usuel. Colonnes avec moins de min_points
    observations ou MAD nul : ignorées (trop peu de données pour juger).
    """
    ratios = link_ratios(tri)
    rows = []
    for lag in ratios.columns:
        col = ratios[lag].dropna()
        if len(col) < min_points:
            continue
        median = col.median()
        mad = (col - median).abs().median()
        if mad == 0:
            continue
        z = 0.6745 * (col - median) / mad
        for ay, value in z[z.abs() > threshold].items():
            rows.append({
                "accident_year": ay, "lag": lag, "ratio": col[ay],
                "median": median, "modified_z": value,
            })
    return pd.DataFrame(rows, columns=OUTLIER_COLUMNS)