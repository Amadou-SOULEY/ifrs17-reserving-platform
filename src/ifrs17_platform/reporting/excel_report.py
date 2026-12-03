"""Rapport Excel de sortie (en anglais, destiné aux directions financières).

Le rapport est assemblé à partir de tableaux déjà calculés (LIC, mouvements,
rétro-test, contrôles) : aucune méthode actuarielle n'est recalculée ici.
Il contient des valeurs (pas de formules) et un onglet Assumptions qui
distingue explicitement les données réelles des éléments simulés.
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

LIC_COLUMNS = ["currency", "reserve_undiscounted", "bel", "ra", "lic",
               "reserve_undiscounted_rep", "bel_rep", "ra_rep", "lic_rep"]
MOVEMENT_LINES = ["opening", "expected_release", "experience", "assumptions",
                  "new_year", "fx_effect", "closing"]
MOVEMENT_LABELS = {
    "opening": "Opening reserve", "expected_release": "Expected payments (release)",
    "experience": "Experience variance", "assumptions": "Change in assumptions",
    "new_year": "New accident year", "fx_effect": "FX translation effect",
    "closing": "Closing reserve",
}
BACKTEST_COLUMNS = ["actual_reserve", "reserve_cl", "reserve_bf", "err_cl_pct",
                    "err_bf_pct", "mack_se", "cv_pct", "z_mack"]

HEADER_FILL = PatternFill("solid", fgColor="1F3864")
HEADER_FONT = Font(bold=True, color="FFFFFF")
NUM = "#,##0;[Red]-#,##0"
PCT = '0.0"%"'
DEC = "0.00"


def _require(df: pd.DataFrame, columns: list[str], name: str) -> None:
    missing = [c for c in columns if c not in df.columns]
    if missing:
        raise ValueError(f"{name} : colonnes manquantes {missing}.")


def _write_table(ws, df: pd.DataFrame, row: int, formats: dict[str, str] | None = None,
                 index_label: str = "Entity") -> int:
    """Écrit df (index inclus) à partir de `row` ; retourne la ligne suivante libre."""
    formats = formats or {}
    headers = [index_label] + [str(c) for c in df.columns]
    for j, h in enumerate(headers, start=1):
        cell = ws.cell(row=row, column=j, value=h)
        cell.fill, cell.font = HEADER_FILL, HEADER_FONT
        cell.alignment = Alignment(horizontal="center", wrap_text=True)
    for i, (idx, rec) in enumerate(df.iterrows(), start=row + 1):
        ws.cell(row=i, column=1, value=idx if not hasattr(idx, "item") else idx.item())
        for j, c in enumerate(df.columns, start=2):
            v = rec[c]
            v = None if pd.isna(v) else (v.item() if hasattr(v, "item") else v)
            cell = ws.cell(row=i, column=j, value=v)
            if isinstance(v, (int, float)):
                cell.number_format = formats.get(c, NUM)
    return row + len(df) + 2


def _title(ws, text: str, sub: str | None = None) -> None:
    ws["A1"] = text
    ws["A1"].font = Font(bold=True, size=14)
    if sub:
        ws["A2"] = sub
        ws["A2"].font = Font(italic=True, color="595959")


def _widths(ws, first: int = 34, other: int = 18) -> None:
    ws.column_dimensions["A"].width = first
    for j in range(2, ws.max_column + 1):
        ws.column_dimensions[get_column_letter(j)].width = other


def build_report(
    path: str | Path, *, valuation_year: int, reporting_currency: str,
    lic_group: pd.DataFrame, movement_group: pd.DataFrame, movement_local: pd.DataFrame,
    backtest: pd.DataFrame, controls: pd.DataFrame,
    assumptions: list[tuple[str, str, str]], tolerance: float = 1e-6,
) -> Path:
    """Assemble le classeur. Lève ValueError si les entrées sont incohérentes."""
    _require(lic_group, LIC_COLUMNS, "lic_group")
    _require(movement_group, MOVEMENT_LINES, "movement_group")
    _require(movement_local, [c for c in MOVEMENT_LINES if c != "fx_effect"], "movement_local")
    _require(backtest, BACKTEST_COLUMNS, "backtest")
    _require(controls, ["entity_code", "check", "severity", "passed", "message"], "controls")

    reserve_rep = lic_group["reserve_undiscounted_rep"].sum()
    closing_rep = movement_group["closing"].sum()
    gap = abs(reserve_rep - closing_rep)
    if gap > tolerance * max(1.0, abs(closing_rep)):
        raise ValueError(
            f"Incohérence : réserve du LIC ({reserve_rep:,.1f}) différente de la clôture des "
            f"mouvements ({closing_rep:,.1f}). Relance run_group.py et run_movement.py "
            "avec les mêmes réglages."
        )

    ccy = reporting_currency
    total = lic_group[["reserve_undiscounted_rep", "bel_rep", "ra_rep", "lic_rep"]].sum()
    wb = Workbook()

    # ---- 1. Summary
    ws = wb.active
    ws.title = "Summary"
    _title(ws, "Non-life reserving and IFRS 17 — Liability for incurred claims",
           f"Valuation date: {valuation_year} | Group currency: {ccy} | thousands | "
           "FX rates, currencies and yield curves are SIMULATED")
    kpis = pd.DataFrame({"Amount": [
        total["reserve_undiscounted_rep"], total["bel_rep"],
        total["bel_rep"] - total["reserve_undiscounted_rep"], total["ra_rep"], total["lic_rep"],
    ]}, index=["Undiscounted reserve (Chain-Ladder, paid)", "Best estimate liability (BEL)",
               "Discounting effect", "Risk adjustment (RA)", "Liability for incurred claims (LIC)"])
    r = _write_table(ws, kpis, 4, index_label=f"Group ({ccy})")
    ra_pct = 100 * total["ra_rep"] / total["bel_rep"]
    top = lic_group["lic_rep"].idxmax()
    top_share = 100 * lic_group["lic_rep"].max() / total["lic_rep"]
    facts = [
        ("RA as % of BEL", ra_pct, PCT),
        (f"Largest entity ({top}) as % of group LIC", top_share, PCT),
        ("Cross-check: LIC reserve vs movement closing (difference)", reserve_rep - closing_rep, NUM),
        ("Chain-Ladder mean absolute reserve error vs actual (backtest)",
         backtest["err_cl_pct"].abs().mean(), PCT),
        ("Bornhuetter-Ferguson mean absolute reserve error (backtest)",
         backtest["err_bf_pct"].abs().mean(), PCT),
    ]
    ws.cell(row=r, column=1, value="Key indicators").font = Font(bold=True)
    for k, (label, val, fmt) in enumerate(facts, start=r + 1):
        ws.cell(row=k, column=1, value=label)
        c = ws.cell(row=k, column=2, value=float(val))
        c.number_format = fmt
    r = r + len(facts) + 3
    ws.cell(row=r - 1, column=1, value=f"Group reserve movement ({ccy})").font = Font(bold=True)
    mv = movement_group[MOVEMENT_LINES].sum().rename(MOVEMENT_LABELS).to_frame("Amount")
    _write_table(ws, mv, r, index_label="Line")
    _widths(ws, first=62, other=20)

    # ---- 2. LIC by entity
    ws = wb.create_sheet("LIC by entity")
    _title(ws, "LIC by entity", f"Local currency amounts and {ccy} equivalents (closing rate), thousands")
    _write_table(ws, lic_group[LIC_COLUMNS], 4)
    ws.freeze_panes = "B5"
    _widths(ws)

    # ---- 3. Movement
    ws = wb.create_sheet("Reserve movement")
    _title(ws, f"Reserve movement {valuation_year - 1} to {valuation_year}",
           "Undiscounted Chain-Ladder on paid; closing = opening - expected payments + experience "
           "+ assumptions + new accident year (+ FX effect in group currency)")
    r = _write_table(ws, movement_group[MOVEMENT_LINES], 4)
    ws.cell(row=r - 1, column=1, value="Local currency (before conversion)").font = Font(bold=True)
    _write_table(ws, movement_local[[c for c in MOVEMENT_LINES if c != "fx_effect"]], r)
    ws.cell(row=3, column=1, value=f"Group currency ({ccy})").font = Font(bold=True)
    ws.freeze_panes = "B5"
    _widths(ws)

    # ---- 4. Backtest
    ws = wb.create_sheet("Backtest")
    _title(ws, "Backtest: estimated vs actual reserve at the valuation date",
           "Actual reserve = payments observed after the valuation date (known in the dataset). "
           "Errors in % of actual reserve; z = (actual - Mack estimate) / Mack standard error")
    fmt = {"err_cl_pct": PCT, "err_bf_pct": PCT, "cv_pct": PCT, "z_mack": DEC}
    _write_table(ws, backtest[BACKTEST_COLUMNS], 4, fmt)
    ws.freeze_panes = "B5"
    _widths(ws)

    # ---- 5. Controls
    ws = wb.create_sheet("Controls")
    failed = controls[~controls["passed"].astype(bool)]
    _title(ws, "Automated controls",
           f"{len(controls)} checks run, {len(failed)} flagged "
           f"({int((failed['severity'] == 'ERROR').sum())} blocking, "
           f"{int((failed['severity'] == 'WARNING').sum())} warnings)")
    if failed.empty:
        ws["A4"] = "No check flagged."
    else:
        _write_table(ws, failed.set_index("entity_code")[["check", "severity", "message"]], 4,
                     index_label="Entity")
    ws.column_dimensions["A"].width = 14
    ws.column_dimensions["B"].width = 28
    ws.column_dimensions["C"].width = 12
    ws.column_dimensions["D"].width = 110

    # ---- 6. Assumptions
    ws = wb.create_sheet("Assumptions")
    _title(ws, "Assumptions, data provenance and limitations")
    rows = pd.DataFrame(assumptions, columns=["Item", "Value", "Source / status"]).set_index("Item")
    _write_table(ws, rows, 3, index_label="Item")
    ws.column_dimensions["A"].width = 46
    ws.column_dimensions["B"].width = 34
    ws.column_dimensions["C"].width = 90

    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(path)
    return path