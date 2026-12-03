"""Étape 9a : génère le rapport Excel (en anglais) à partir des résultats déjà calculés.

Pré-requis : main.py, run_ifrs17.py, run_group.py et run_movement.py ont été exécutés
(ils produisent les CSV lus ici dans data/processed/).
"""
from pathlib import Path
import sys

import pandas as pd
import yaml

from ifrs17_platform.extraction.loader import infer_valuation_year, load_schedule_p
from ifrs17_platform.reporting.excel_report import build_report

PROCESSED = Path("data/processed")
NEEDED = {
    "group_lic.csv": "run_group.py",
    "movement_group.csv": "run_movement.py",
    "movement_local.csv": "run_movement.py",
    "reserving_summary.csv": "main.py",
    "controls_report.csv": "main.py",
}


def read_indexed(filename: str) -> pd.DataFrame:
    """Lit un CSV dont la 1re colonne est le code entité, quel que soit son nom."""
    df = pd.read_csv(PROCESSED / filename, index_col=0)
    df.index.name = "entity_code"
    return df


def main() -> None:
    missing = [f for f in NEEDED if not (PROCESSED / f).exists()]
    if missing:
        for f in missing:
            print(f"Fichier manquant : {PROCESSED / f}  -> lance d'abord python {NEEDED[f]}")
        sys.exit(1)

    cfg = yaml.safe_load(Path("config/settings.yaml").read_text(encoding="utf-8"))
    year = cfg["data"].get("valuation_year") or infer_valuation_year(
        load_schedule_p(cfg["data"]["raw_file"]))
    grp = cfg["group"]
    res, ifrs = cfg["reserving"], cfg["ifrs17"]

    lic = read_indexed("group_lic.csv")
    mvg = read_indexed("movement_group.csv")
    mvl = read_indexed("movement_local.csv")
    backtest = read_indexed("reserving_summary.csv")
    controls = pd.read_csv(PROCESSED / "controls_report.csv")

    assumptions = [
        ("Claims data", "CAS Loss Reserving Database, Schedule P, private passenger auto",
         "REAL (public dataset)"),
        ("Entities", f"{cfg['data']['n_entities']} largest by premium", "REAL selection"),
        ("Method", f"Chain-Ladder, {res['method']}-weighted, window {res['factor_n_years']} years, "
                   f"tail {res['tail']}, floor {res['floor']}", "Model choice"),
        ("Uncertainty", "Mack standard error", "Model; observed to be too narrow in the backtest"),
        ("Confidence level (RA)", f"{ifrs['confidence_level']:.0%}, log-normal from Mack CV",
         "Assumption; group RA is a simple sum (no diversification)"),
        ("Payment timing", "Mid-year", "Assumption"),
        ("Entity currencies", ", ".join(f"{k}: {v}" for k, v in grp["entity_currency"].items()),
         "SIMULATED (source data is in USD only)"),
        ("Group currency", grp["reporting_currency"], "Assumption"),
        ("FX closing rates", str(grp["fx_closing"]), "SIMULATED"),
        ("FX opening rates", str(grp["fx_opening"]), "SIMULATED"),
        ("FX average rates", str(grp["fx_average"]), "SIMULATED"),
        ("Yield curves", ", ".join(f"{c}: {v['spot_rates'][0]:.1%}-{v['spot_rates'][-1]:.1%}"
                                   for c, v in grp["curves"].items()), "SIMULATED"),
        ("Opening triangle", "Closing triangle minus last diagonal",
         "Limitation: one development lag fewer; inflates the 'assumptions' line"),
        ("Scope", "One valuation date, one line of business", "Limitation"),
    ]

    out = Path("reports/excel") / f"ifrs17_report_{year}.xlsx"
    build_report(out, valuation_year=int(year), reporting_currency=grp["reporting_currency"],
                 lic_group=lic, movement_group=mvg, movement_local=mvl,
                 backtest=backtest, controls=controls, assumptions=assumptions)
    print(f"Rapport écrit : {out}")


if __name__ == "__main__":
    main()