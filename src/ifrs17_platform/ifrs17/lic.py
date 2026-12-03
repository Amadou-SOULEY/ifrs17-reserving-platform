"""Passif pour sinistres survenus (LIC) = BEL + ajustement pour risque."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class LICResult:
    undiscounted_reserve: float
    bel: float
    risk_adjustment: float

    @property
    def lic(self) -> float:
        """LIC = valeur actuelle des flux futurs + RA."""
        return self.bel + self.risk_adjustment

    @property
    def discount_effect(self) -> float:
        return self.bel - self.undiscounted_reserve

    @property
    def ra_pct_of_bel(self) -> float:
        return 100.0 * self.risk_adjustment / self.bel if self.bel else float("nan")