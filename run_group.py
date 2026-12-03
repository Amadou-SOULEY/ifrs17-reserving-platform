"""Étape 6 : LIC par entité dans sa devise, puis consolidation en devise du groupe."""
from pathlib import Path

import pandas as pd
import yaml

from ifrs17_platform.consolidation.currency_conversion import convert_columns
from ifrs17_platform.consolidation.group_reporting import (
    by_currency,
    consolidate,
    fx_sensitivity,
)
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

AMOUNTS = ["reserve_undiscounted", "bel", "ra", "lic"]


def main() -> None:
    cfg = yaml.safe_load(open("config/settings.yaml"))
    data_cfg, res_cfg, ifrs, grp = cfg["data"], cfg["reserving"], cfg["ifrs17"], cfg["group"]
    method, tail, floor = res_cfg["method"], res_cfg["tail"], res_cfg["floor"]
    n_fac = res_cfg.get("factor_n_years")
    rep_ccy = grp["reporting_currency"]
    if tail != 1.0:
        raise ValueError("tail doit valoir 1.0 (les flux ignorent la queue).")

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

        curve = grp["curves"][grp["entity_currency"][int(code)]]   # courbe de SA devise
        cl = chain_ladder(paid, method, tail, floor, n_fac)
        mk = mack(paid, n_fac)
        flows = future_cash_flows(paid, cl.projected, vy)
        bel = compute_bel(flows, curve["tenors"], curve["spot_rates"]).bel.sum()
        reserve = cl.reserve.sum()
        ra_raw = lognormal_risk_adjustment(reserve, mk.total_cv, ifrs["confidence_level"])
        lic = LICResult(reserve, bel, discounted_risk_adjustment(ra_raw, reserve, bel))
        rows.append({
            "entity_code": code, "reserve_undiscounted": reserve,
            "bel": lic.bel, "ra": lic.risk_adjustment, "lic": lic.lic,
        })

    local = pd.DataFrame(rows).set_index("entity_code")
    ccy_map = {int(k): v for k, v in grp["entity_currency"].items()}
    rep = convert_columns(local, ccy_map, AMOUNTS, grp["fx_closing"], rep_ccy)
    total = consolidate(rep, AMOUNTS)

    pd.set_option("display.float_format", "{:,.1f}".format)
    pd.set_option("display.width", 220)
    pd.set_option("display.max_columns", None)
    print(f"Arrêté : {vy} | devise groupe : {rep_ccy} | devises, taux de change "
          f"et courbes SIMULÉS | milliers\n")
    print("LIC par entité (devise locale -> devise groupe) :")
    print(rep[["currency", "bel", "ra", "lic", "lic_rep"]])
    print(f"\nTotal groupe ({rep_ccy}) :")
    print(total.rename(lambda c: f"{c}_rep"))
    print("\nPar devise :")
    print(by_currency(rep, "lic"))
    print(f"\nSensibilité du LIC groupe à une baisse de 10 % de la devise ({rep_ccy}) :")
    print(fx_sensitivity(rep, "lic", rep_ccy, 0.10))

    out = Path("data/processed")
    out.mkdir(parents=True, exist_ok=True)
    rep.to_csv(out / "group_lic.csv")
    print(f"\nFichier enregistré : {out / 'group_lic.csv'}")


if __name__ == "__main__":
    main()