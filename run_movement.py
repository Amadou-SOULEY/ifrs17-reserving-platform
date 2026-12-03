"""Étape 7 : mouvements de réserves 2006 -> 2007, par entité puis consolidés en EUR."""
from pathlib import Path

import pandas as pd
import yaml

from ifrs17_platform.consolidation.currency_conversion import translate_movement
from ifrs17_platform.controls.quality_checks import has_blocking_error, run_triangle_checks
from ifrs17_platform.extraction.loader import (
    infer_valuation_year,
    load_schedule_p,
    select_entities,
)
from ifrs17_platform.reserving.reserve_movement import reserve_movement
from ifrs17_platform.reserving.triangle import to_triangle


def main() -> None:
    cfg = yaml.safe_load(open("config/settings.yaml"))
    data_cfg, res_cfg, grp = cfg["data"], cfg["reserving"], cfg["group"]
    method, tail, floor = res_cfg["method"], res_cfg["tail"], res_cfg["floor"]
    n_fac = res_cfg.get("factor_n_years")
    rep_ccy = grp["reporting_currency"]
    ccy_map = {int(k): v for k, v in grp["entity_currency"].items()}

    df = load_schedule_p(data_cfg["raw_file"])
    vy = data_cfg.get("valuation_year") or infer_valuation_year(df)
    df = select_entities(df, data_cfg["n_entities"], data_cfg["min_premium"])

    local, group = {}, {}
    for code in df["entity_code"].unique():
        paid = to_triangle(df, code, "paid", vy)
        incurred = to_triangle(df, code, "incurred", vy)
        if has_blocking_error(run_triangle_checks(paid, incurred)):
            print(f"Entité {code} exclue (erreur bloquante).")
            continue
        mv = reserve_movement(paid, method, tail, floor, n_fac)
        assert abs(mv.identity_gap) < 1e-6 * max(1.0, abs(mv.totals["closing"])), code
        local[code] = mv.totals
        group[code] = translate_movement(
            mv.totals, ccy_map[int(code)], grp["fx_opening"], grp["fx_average"],
            grp["fx_closing"], rep_ccy,
        )

    local_df = pd.DataFrame(local).T
    group_df = pd.DataFrame(group).T
    total = group_df.sum()

    pd.set_option("display.float_format", "{:,.1f}".format)
    pd.set_option("display.width", 220)
    pd.set_option("display.max_columns", None)
    print(f"Mouvements de réserves {vy - 1} -> {vy} | Chain-Ladder payés, non actualisé | "
          f"devises et taux SIMULÉS\n")
    print("Par entité, devise locale (milliers) :")
    print(local_df)
    print(f"\nGroupe en {rep_ccy} :")
    print(total.to_frame("groupe").T)

    # Réconciliation avec run_group.py : même réserve de clôture, même taux de clôture
    ref = Path("data/processed/group_lic.csv")
    if ref.exists():
        expected = pd.read_csv(ref)["reserve_undiscounted_rep"].sum()
        print(f"\nRéconciliation : clôture ici = {total['closing']:,.1f} | "
              f"réserve non actualisée de run_group = {expected:,.1f} | "
              f"écart = {total['closing'] - expected:,.4f}")

    out = Path("data/processed")
    out.mkdir(parents=True, exist_ok=True)
    local_df.to_csv(out / "movement_local.csv")
    group_df.to_csv(out / "movement_group.csv")
    print(f"\nFichiers enregistrés dans {out}")


if __name__ == "__main__":
    main()