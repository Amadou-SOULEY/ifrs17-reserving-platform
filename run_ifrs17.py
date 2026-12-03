"""Étape 5 : LIC IFRS 17 (BEL + ajustement pour risque) par entité."""
from pathlib import Path

import pandas as pd
import yaml

from ifrs17_platform.controls.quality_checks import has_blocking_error, run_triangle_checks
from ifrs17_platform.extraction.loader import (
    infer_valuation_year,
    load_schedule_p,
    select_entities,
)
from ifrs17_platform.ifrs17.bel import compute_bel
from ifrs17_platform.ifrs17.discounting import future_cash_flows
from ifrs17_platform.ifrs17.lic import LICResult
from ifrs17_platform.ifrs17.risk_adjustment import (
    discounted_risk_adjustment,
    lognormal_risk_adjustment,
)
from ifrs17_platform.reserving.chain_ladder import chain_ladder
from ifrs17_platform.reserving.mack import mack
from ifrs17_platform.reserving.triangle import to_triangle


def main() -> None:
    cfg = yaml.safe_load(open("config/settings.yaml"))
    data_cfg, res_cfg, ifrs = cfg["data"], cfg["reserving"], cfg["ifrs17"]
    method, tail, floor = res_cfg["method"], res_cfg["tail"], res_cfg["floor"]
    n_fac = res_cfg.get("factor_n_years")
    if tail != 1.0:
        raise ValueError("Étape 5 : tail doit valoir 1.0 (les flux ignorent la queue).")

    df = load_schedule_p(data_cfg["raw_file"])
    vy = data_cfg.get("valuation_year") or infer_valuation_year(df)
    df = select_entities(df, data_cfg["n_entities"], data_cfg["min_premium"])

    rows = []
    for code in df["entity_code"].unique():
        paid = to_triangle(df, code, "paid", vy)
        incurred = to_triangle(df, code, "incurred", vy)
        if has_blocking_error(run_triangle_checks(paid, incurred)):
            print(f"Entité {code} exclue (erreur bloquante).")
            continue

        cl = chain_ladder(paid, method, tail, floor, n_fac)
        mk = mack(paid, n_fac)
        flows = future_cash_flows(paid, cl.projected, vy)
        bel = compute_bel(flows, ifrs["tenors"], ifrs["spot_rates"]).bel.sum()

        reserve = cl.reserve.sum()
        ra_raw = lognormal_risk_adjustment(reserve, mk.total_cv, ifrs["confidence_level"])
        ra = discounted_risk_adjustment(ra_raw, reserve, bel)
        lic = LICResult(reserve, bel, ra)

        rows.append({
            "entity_code": code,
            "reserve_undiscounted": reserve,
            "bel": lic.bel,
            "discount_effect": lic.discount_effect,
            "cv_mack_pct": 100 * mk.total_cv,
            "ra": lic.risk_adjustment,
            "ra_pct_bel": lic.ra_pct_of_bel,
            "lic": lic.lic,
        })

    out_df = pd.DataFrame(rows).set_index("entity_code")
    pd.set_option("display.float_format", "{:,.1f}".format)
    pd.set_option("display.width", 220)
    pd.set_option("display.max_columns", None)
    print(f"Arrêté : {vy} | milliers USD | fenêtre facteurs={n_fac or 'toutes'} | "
          f"RA à {ifrs['confidence_level']:.0%} | courbe de taux SIMULÉE\n")
    print(out_df)

    out = Path("data/processed")
    out.mkdir(parents=True, exist_ok=True)
    out_df.to_csv(out / "lic_ifrs17.csv")
    print(f"\nFichier enregistré : {out / 'lic_ifrs17.csv'}")


if __name__ == "__main__":
    main()