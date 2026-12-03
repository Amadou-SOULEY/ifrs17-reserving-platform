"""Contrôles de qualité sur les triangles et sur les résultats de provisionnement."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

ERROR = "ERROR"      # bloquant : le calcul ne doit pas continuer
WARNING = "WARNING"  # à examiner, mais n'empêche pas le calcul


@dataclass(frozen=True)
class CheckResult:
    """Résultat d'un contrôle."""

    check: str
    severity: str
    passed: bool
    message: str


def _result(check: str, severity: str, problems: list[str]) -> CheckResult:
    if problems:
        return CheckResult(check, severity, False, "; ".join(problems[:5]))
    return CheckResult(check, severity, True, "OK")


def check_triangle_shape(tri: pd.DataFrame) -> CheckResult:
    """Triangle carré, en escalier, sans trou dans la partie observée."""
    problems = []
    n_rows, n_cols = tri.shape
    if n_rows != n_cols:
        problems.append(f"triangle non carré ({n_rows} x {n_cols})")
    obs = tri.notna().to_numpy()
    counts = obs.sum(axis=1).tolist()
    expected = [n_cols - i for i in range(n_rows)]
    if counts != expected:
        problems.append(f"cellules observées par ligne {counts}, attendu {expected}")
    holes = obs[:, 1:] & ~obs[:, :-1]
    if holes.any():
        problems.append("trou dans la partie observée")
    return _result("triangle_shape", ERROR, problems)


def check_no_negative(tri: pd.DataFrame) -> CheckResult:
    """Aucun cumul négatif."""
    neg = tri.stack()
    neg = neg[neg < 0]
    problems = [f"AY {ay}, lag {lag} = {v:,.0f}" for (ay, lag), v in neg.items()]
    return _result("no_negative_values", ERROR, problems)


def check_positive_denominators(tri: pd.DataFrame) -> CheckResult:
    """Les cumuls servant de dénominateur aux facteurs doivent être > 0."""
    problems = []
    cols = list(tri.columns)
    for j, k in zip(cols[:-1], cols[1:]):
        mask = tri[j].notna() & tri[k].notna() & (tri[j] <= 0)
        for ay in tri.index[mask]:
            problems.append(f"AY {ay}, lag {j} nul ou négatif")
    return _result("positive_denominators", ERROR, problems)


def check_cumulative_monotone(tri: pd.DataFrame, tol: float = 1e-9) -> CheckResult:
    """Un cumul ne doit pas diminuer d'un lag au suivant (sinon : récupérations ?)."""
    problems = []
    cols = list(tri.columns)
    for j, k in zip(cols[:-1], cols[1:]):
        mask = tri[j].notna() & tri[k].notna() & (tri[k] < tri[j] - tol)
        for ay in tri.index[mask]:
            problems.append(f"AY {ay}: baisse du lag {j} au lag {k}")
    return _result("cumulative_monotone", WARNING, problems)


def check_paid_vs_incurred(
    paid: pd.DataFrame, incurred: pd.DataFrame, rel_tol: float = 0.01
) -> CheckResult:
    """Les payés cumulés ne doivent pas dépasser les incurred (marge rel_tol)."""
    problems = []
    both = paid.notna() & incurred.notna()
    bad = both & (paid > incurred * (1 + rel_tol))
    for ay, lag in zip(*np.where(bad.to_numpy())):
        problems.append(f"AY {paid.index[ay]}, lag {paid.columns[lag]}: payé > incurred")
    return _result("paid_le_incurred", WARNING, problems)


def check_chain_ladder_consistency(res, tail: float = 1.0) -> CheckResult:
    """Cohérence interne : ultime = dernier lag projeté x tail, et ultime - latest = réserve."""
    problems = []
    projected_last = res.projected.iloc[:, -1] * tail
    if not np.allclose(projected_last, res.ultimate, rtol=1e-9):
        problems.append("ultime différent du dernier lag projeté x tail")
    if not np.allclose(res.ultimate - res.latest, res.reserve, rtol=1e-9, atol=1e-9):
        problems.append("réserve différente de ultime - dernier cumul")
    return _result("chain_ladder_consistency", ERROR, problems)


def check_negative_reserves(res) -> CheckResult:
    """Une réserve négative par survenance est atypique."""
    neg = res.reserve[res.reserve < -1e-9]
    problems = [f"AY {ay}: réserve {v:,.0f}" for ay, v in neg.items()]
    return _result("negative_reserve", WARNING, problems)


def run_triangle_checks(
    paid: pd.DataFrame, incurred: pd.DataFrame | None = None
) -> list[CheckResult]:
    """Enchaîne tous les contrôles à faire AVANT le calcul."""
    results = [
        check_triangle_shape(paid),
        check_no_negative(paid),
        check_positive_denominators(paid),
        check_cumulative_monotone(paid),
    ]
    if incurred is not None:
        results.append(check_paid_vs_incurred(paid, incurred))
    return results


def has_blocking_error(results: list[CheckResult]) -> bool:
    """Vrai si au moins un contrôle bloquant a échoué."""
    return any((not r.passed) and r.severity == ERROR for r in results)