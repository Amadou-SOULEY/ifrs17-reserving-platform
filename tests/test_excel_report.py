import pandas as pd
import pytest
from openpyxl import load_workbook

from ifrs17_platform.reporting.excel_report import build_report

SHEETS = ["Summary", "LIC by entity", "Reserve movement", "Backtest", "Controls", "Assumptions"]


def inputs():
    lic = pd.DataFrame({
        "currency": ["USD", "EUR"],
        "reserve_undiscounted": [100.0, 50.0], "bel": [95.0, 48.0], "ra": [5.0, 2.0],
        "lic": [100.0, 50.0],
        "reserve_undiscounted_rep": [68.0, 50.0], "bel_rep": [64.6, 48.0],
        "ra_rep": [3.4, 2.0], "lic_rep": [68.0, 50.0],
    }, index=pd.Index([1, 2], name="entity_code"))
    mvg = pd.DataFrame({
        "opening": [70.0, 55.0], "expected_release": [-30.0, -25.0], "experience": [1.0, -1.0],
        "assumptions": [2.0, 0.0], "new_year": [30.0, 21.0], "fx_effect": [-5.0, 0.0],
        "closing": [68.0, 50.0],
    }, index=lic.index)
    mvl = mvg.drop(columns="fx_effect")
    bt = pd.DataFrame({
        "actual_reserve": [90.0, 55.0], "reserve_cl": [100.0, 50.0], "reserve_bf": [95.0, 60.0],
        "err_cl_pct": [11.1, -9.1], "err_bf_pct": [5.6, 9.1], "mack_se": [4.0, 3.0],
        "cv_pct": [4.0, 6.0], "z_mack": [-2.5, 1.7],
    }, index=lic.index)
    ctl = pd.DataFrame({
        "entity_code": [1, 1, 2], "check": ["a", "b", "a"],
        "severity": ["ERROR", "WARNING", "WARNING"], "passed": [True, False, False],
        "message": ["OK", "drop", "drop"],
    })
    assumptions = [("Yield curves", "Flat-ish 3-4%", "SIMULATED"),
                   ("Claims data", "CAS Schedule P", "REAL")]
    return dict(valuation_year=2007, reporting_currency="EUR", lic_group=lic,
                movement_group=mvg, movement_local=mvl, backtest=bt, controls=ctl,
                assumptions=assumptions)


def test_report_structure_and_key_values(tmp_path):
    path = build_report(tmp_path / "r.xlsx", **inputs())
    wb = load_workbook(path)
    assert wb.sheetnames == SHEETS
    ws = wb["Summary"]
    texts = {str(c.value) for row in ws.iter_rows() for c in row if c.value is not None}
    assert "Liability for incurred claims (LIC)" in texts
    values = [c.value for row in ws.iter_rows() for c in row if isinstance(c.value, (int, float))]
    assert any(abs(v - 118.0) < 1e-9 for v in values)          # LIC groupe = 68 + 50
    assert "SIMULATED" in " ".join(
        str(c.value) for row in wb["Assumptions"].iter_rows() for c in row if c.value)


def test_controls_sheet_lists_only_failed_checks(tmp_path):
    wb = load_workbook(build_report(tmp_path / "r.xlsx", **inputs()))
    ws = wb["Controls"]
    assert "3 checks run, 2 flagged" in ws["A2"].value
    rows = [[c.value for c in r] for r in ws.iter_rows(min_row=5, max_row=6)]
    assert [r[1] for r in rows] == ["b", "a"]


def test_inconsistent_inputs_are_refused(tmp_path):
    bad = inputs()
    bad["movement_group"] = bad["movement_group"].assign(closing=[1.0, 1.0])
    with pytest.raises(ValueError):
        build_report(tmp_path / "r.xlsx", **bad)
    missing = inputs()
    missing["lic_group"] = missing["lic_group"].drop(columns="bel")
    with pytest.raises(ValueError):
        build_report(tmp_path / "r.xlsx", **missing)