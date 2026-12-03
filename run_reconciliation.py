"""Étape 8 : rapprochement Excel / Python.

Usage :
  python run_reconciliation.py build [code_entité]   -> crée le classeur de référence
  python run_reconciliation.py check [code_entité]   -> compare Excel (calculé) et Python
"""
import sys
from pathlib import Path

import pandas as pd
import yaml

from ifrs17_platform.controls.excel_reconciliation import (
    build_reference_workbook,
    reconcile_chain_ladder,
)
from ifrs17_platform.extraction.loader import (
    infer_valuation_year,
    load_schedule_p,
    select_entities,
)
from ifrs17_platform.reserving.triangle import to_triangle


def main() -> None:
    mode = sys.argv[1] if len(sys.argv) > 1 else "build"
    if mode not in ("build", "check"):
        raise SystemExit("Usage : python run_reconciliation.py [build|check] [code_entité]")

    cfg = yaml.safe_load(open("config/settings.yaml"))
    data_cfg, res_cfg = cfg["data"], cfg["reserving"]
    floor, tail, n_fac = res_cfg["floor"], res_cfg["tail"], res_cfg.get("factor_n_years")
    if res_cfg["method"] != "volume":
        raise ValueError("Le classeur de référence implémente la méthode 'volume'.")

    df = load_schedule_p(data_cfg["raw_file"])
    vy = data_cfg.get("valuation_year") or infer_valuation_year(df)
    df = select_entities(df, data_cfg["n_entities"], data_cfg["min_premium"])
    code = int(sys.argv[2]) if len(sys.argv) > 2 else int(df["entity_code"].iloc[0])
    tri = to_triangle(df, code, "paid", vy)

    path = Path("reports/excel") / f"reference_{code}.xlsx"
    if mode == "build":
        build_reference_workbook(tri, path, floor, tail, n_fac)
        print(f"Classeur créé : {path}")
        print("Étapes : 1) ouvre-le dans Excel  2) enregistre (Ctrl+S) pour calculer les "
              "formules  3) ferme-le  4) python run_reconciliation.py check", code)
        return

    rep = reconcile_chain_ladder(tri, path, floor, tail, n_fac)
    pd.set_option("display.float_format", "{:,.6f}".format)
    pd.set_option("display.width", 200)
    print(f"Rapprochement Excel / Python | entité {code} | arrêté {vy} | "
          f"plancher={floor}, queue={tail}, fenêtre={n_fac or 'toutes'}\n")
    for name, table in [("Facteurs", rep.factors), ("Ultimes", rep.ultimate),
                        ("Réserves", rep.reserve)]:
        print(f"{name} :")
        print(table)
        print()
    print(f"Écart absolu maximal : {rep.max_abs_diff:.3e}")
    print("RÉSULTAT : " + ("RAPPROCHEMENT RÉUSSI" if rep.passed else "ÉCARTS DÉTECTÉS"))

    out = Path("data/processed")
    out.mkdir(parents=True, exist_ok=True)
    pd.concat({"factors": rep.factors, "ultimate": rep.ultimate, "reserve": rep.reserve}
              ).to_csv(out / f"excel_reconciliation_{code}.csv")
    if not rep.passed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()