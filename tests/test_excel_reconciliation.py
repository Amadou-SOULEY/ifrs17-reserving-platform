import shutil
import subprocess

import numpy as np
import pandas as pd
import pytest
from openpyxl import load_workbook

from ifrs17_platform.controls.excel_reconciliation import (
    build_reference_workbook,
    read_reference_results,
    reconcile,
    reconcile_chain_ladder,
)

NAN = np.nan


@pytest.fixture
def tri():
    rng = np.random.default_rng(3)
    pattern = np.array([0.3, 0.55, 0.75, 0.88, 0.95, 0.99, 1.0])
    n = len(pattern)
    data = np.full((n, n), NAN)
    for i in range(n):
        ult = 100 + 20 * rng.random()
        vals = np.maximum.accumulate(ult * pattern * (1 + 0.05 * rng.standard_normal(n)))
        data[i, : n - i] = vals[: n - i]
    return pd.DataFrame(data, index=range(2000, 2000 + n), columns=range(1, n + 1))


def recalculate(path, outdir):
    """Fait calculer les formules par LibreOffice (équivalent d'un Ctrl+S dans Excel)."""
    subprocess.run(
        ["soffice", "--headless", "--convert-to", "xlsx", "--outdir", str(outdir), str(path)],
        check=True, capture_output=True, timeout=120,
    )
    return outdir / path.name


def test_workbook_contains_formulas_not_values(tri, tmp_path):
    path = build_reference_workbook(tri, tmp_path / "ref.xlsx", floor=1.0, n_years=4)
    ws = load_workbook(path)["ChainLadder"]
    assert str(ws["B2"].value).startswith("=MAX(Parametres!")
    assert str(ws["D6"].value) == "=B6*C6"


def test_reading_uncalculated_workbook_gives_clear_error(tri, tmp_path):
    path = build_reference_workbook(tri, tmp_path / "ref.xlsx")
    with pytest.raises(ValueError):
        read_reference_results(path, tri.shape[0])


def test_reconcile_detects_injected_difference():
    py = pd.Series([1.0, 2.0, 3.0], index=["a", "b", "c"])
    assert reconcile(py, py.copy()).ok.all()
    xl = py.copy()
    xl["b"] += 0.01
    r = reconcile(py, xl)
    assert r.ok.tolist() == [True, False, True]
    assert r.loc["b", "diff"] == pytest.approx(-0.01)
    with pytest.raises(ValueError):
        reconcile(py, xl.rename({"a": "z"}))


@pytest.mark.skipif(shutil.which("soffice") is None, reason="LibreOffice absent")
@pytest.mark.parametrize("floor,n_years", [(None, None), (1.0, 4)])
def test_python_matches_excel_end_to_end(tri, tmp_path, floor, n_years):
    src = build_reference_workbook(tri, tmp_path / "in" / "ref.xlsx", floor=floor, n_years=n_years)
    calc = recalculate(src, tmp_path / "out")
    rep = reconcile_chain_ladder(tri, calc, floor=floor, n_years=n_years)
    assert rep.passed
    assert rep.max_abs_diff < 1e-6


@pytest.mark.skipif(shutil.which("soffice") is None, reason="LibreOffice absent")
def test_mismatch_is_detected_when_python_assumption_differs(tri, tmp_path):
    src = build_reference_workbook(tri, tmp_path / "in" / "ref.xlsx", n_years=3)
    calc = recalculate(src, tmp_path / "out")
    assert not reconcile_chain_ladder(tri, calc, n_years=None).passed   # Python sans fenêtre