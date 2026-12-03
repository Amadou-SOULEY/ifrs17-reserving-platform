"""Meilleure estimation actualisée (BEL) des sinistres survenus."""
from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from ifrs17_platform.ifrs17.discounting import discount_factors


@dataclass(frozen=True)
class BELResult:
    undiscounted: pd.Series   # somme des flux futurs, par survenance
    bel: pd.Series            # valeur actuelle des flux, par survenance

    @property
    def discount_effect(self) -> pd.Series:
        """Effet de l'actualisation (négatif si les taux sont positifs)."""
        return self.bel - self.undiscounted


def compute_bel(flows: pd.DataFrame, tenors, spot_rates) -> BELResult:
    """BEL = somme des flux futurs x facteurs d'actualisation, par survenance."""
    dfs = discount_factors(flows.columns.to_numpy(dtype=float), tenors, spot_rates)
    bel = (flows * dfs.to_numpy()).sum(axis=1)
    return BELResult(flows.sum(axis=1).rename("undiscounted"), bel.rename("bel"))