"""Rapprochement entre le Chain-Ladder Python et un classeur Excel de référence.

Le classeur de référence reproduit la méthode avec des FORMULES Excel (comme le
ferait un actuaire) : facteurs, facteurs cumulés, ultimes, réserves. Après calcul
dans Excel, on relit les valeurs et on les compare au code Python.

Hypothèses du classeur : facteurs pondérés par le volume, plancher et queue lus
dans l'onglet Parametres, fenêtre de n_years survenances (intégrée aux plages).
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd
from openpyxl import Workbook, load_workbook
from openpyxl.utils import get_column_letter as col

from ifrs17_platform.reserving.chain_ladder import chain_ladder

AY_FIRST_ROW = 6   # première ligne du tableau par survenance dans l'onglet ChainLadder


def build_reference_workbook(
    tri: pd.DataFrame, path: str | Path, floor: float | None = None,
    tail: float = 1.0, n_years: int | None = None,
) -> Path:
    """Écrit le classeur de référence (formules Excel, aucune valeur calculée)."""
    n = tri.shape[0]
    if tri.shape != (n, n):
        raise ValueError("Triangle carré requis.")
    wb = Workbook()

    p = wb.active
    p.title = "Parametres"
    p["A1"], p["B1"] = "Plancher des facteurs (0 = aucun)", 0.0 if floor is None else floor
    p["A2"], p["B2"] = "Facteur de queue", tail
    p["A3"], p["B3"] = "Fenêtre (survenances, vide = toutes)", n_years

    t = wb.create_sheet("Triangle")
    t["A1"] = "Survenance"
    for j in range(1, n + 1):
        t.cell(row=1, column=j + 1, value=int(tri.columns[j - 1]))
    for i, ay in enumerate(tri.index):
        t.cell(row=i + 2, column=1, value=int(ay))
        for j in range(1, n + 1):
            v = tri.iloc[i, j - 1]
            if not pd.isna(v):
                t.cell(row=i + 2, column=j + 1, value=float(v))

    c = wb.create_sheet("ChainLadder")
    c["A1"], c["A2"], c["A3"] = "Lag", "Facteur", "Facteur cumulé (CDF)"
    for j in range(1, n + 1):
        c.cell(row=1, column=j + 1, value=int(tri.columns[j - 1]))
    for j in range(1, n):
        r1 = n - j + 1                       # dernière ligne où le lag j+1 est observé
        r0 = 2 if n_years is None else max(2, r1 - n_years + 1)
        num = f"SUM(Triangle!{col(j + 2)}{r0}:{col(j + 2)}{r1})"
        den = f"SUM(Triangle!{col(j + 1)}{r0}:{col(j + 1)}{r1})"
        c.cell(row=2, column=j + 1, value=f"=MAX(Parametres!$B$1,{num}/{den})")
    c.cell(row=3, column=n + 1, value="=Parametres!$B$2")
    for j in range(n - 1, 0, -1):
        c.cell(row=3, column=j + 1, value=f"={col(j + 1)}2*{col(j + 2)}3")

    for k, h in enumerate(["Survenance", "Dernier cumul", "CDF", "Ultime", "Réserve"]):
        c.cell(row=AY_FIRST_ROW - 1, column=k + 1, value=h)
    for i in range(n):
        r = AY_FIRST_ROW + i
        last_lag = n - i                      # dernier lag observé de la survenance
        c.cell(row=r, column=1, value=f"=Triangle!A{i + 2}")
        c.cell(row=r, column=2, value=f"=Triangle!{col(last_lag + 1)}{i + 2}")
        c.cell(row=r, column=3, value=f"={col(last_lag + 1)}3")
        c.cell(row=r, column=4, value=f"=B{r}*C{r}")
        c.cell(row=r, column=5, value=f"=D{r}-B{r}")
    rt = AY_FIRST_ROW + n
    c.cell(row=rt, column=1, value="Total")
    for k in (2, 4, 5):
        L = col(k)
        c.cell(row=rt, column=k, value=f"=SUM({L}{AY_FIRST_ROW}:{L}{rt - 1})")

    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(path)
    return path


def read_reference_results(path: str | Path, n: int) -> dict[str, pd.Series]:
    """Relit les valeurs calculées par Excel (le fichier doit avoir été enregistré par Excel)."""
    ws = load_workbook(path, data_only=True)["ChainLadder"]
    factors = pd.Series({j: ws.cell(row=2, column=j + 1).value for j in range(1, n)})
    ays = [ws.cell(row=AY_FIRST_ROW + i, column=1).value for i in range(n)]
    ultimate = pd.Series([ws.cell(row=AY_FIRST_ROW + i, column=4).value for i in range(n)], index=ays)
    reserve = pd.Series([ws.cell(row=AY_FIRST_ROW + i, column=5).value for i in range(n)], index=ays)
    for name, s in [("facteurs", factors), ("ultimes", ultimate), ("réserves", reserve)]:
        if s.isna().any():
            raise ValueError(
                f"Valeurs {name} absentes : ouvre le classeur dans Excel et enregistre-le "
                "(Ctrl+S) pour que les formules soient calculées, puis relance."
            )
    return {"factors": factors.astype(float), "ultimate": ultimate.astype(float),
            "reserve": reserve.astype(float)}


def reconcile(
    python: pd.Series, excel: pd.Series, rel_tol: float = 1e-9, abs_tol: float = 1e-6
) -> pd.DataFrame:
    """Compare deux séries de même index ; ok si |écart| <= abs_tol + rel_tol x |excel|."""
    if list(python.index) != list(excel.index):
        raise ValueError("Les index à comparer diffèrent.")
    out = pd.DataFrame({"python": python.astype(float), "excel": excel.astype(float)})
    out["diff"] = out["python"] - out["excel"]
    out["ok"] = out["diff"].abs() <= abs_tol + rel_tol * out["excel"].abs()
    return out


@dataclass(frozen=True)
class ReconciliationReport:
    passed: bool
    factors: pd.DataFrame
    ultimate: pd.DataFrame
    reserve: pd.DataFrame

    @property
    def max_abs_diff(self) -> float:
        return float(max(d["diff"].abs().max() for d in (self.factors, self.ultimate, self.reserve)))


def reconcile_chain_ladder(
    tri: pd.DataFrame, excel_path: str | Path, floor: float | None = None,
    tail: float = 1.0, n_years: int | None = None,
    rel_tol: float = 1e-9, abs_tol: float = 1e-6,
) -> ReconciliationReport:
    """Rapproche facteurs, ultimes et réserves Python / Excel pour un triangle."""
    xl = read_reference_results(excel_path, tri.shape[0])
    py = chain_ladder(tri, "volume", tail, floor, n_years)
    f = reconcile(py.factors.astype(float), xl["factors"], rel_tol, abs_tol)
    u = reconcile(py.ultimate.astype(float), xl["ultimate"].set_axis(py.ultimate.index), rel_tol, abs_tol)
    r = reconcile(py.reserve.astype(float), xl["reserve"].set_axis(py.reserve.index), rel_tol, abs_tol)
    return ReconciliationReport(bool(f.ok.all() and u.ok.all() and r.ok.all()), f, u, r)