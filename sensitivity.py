"""Analyse de sensibilité : erreur de rétro-test selon la fenêtre des facteurs.

Compare Chain-Ladder, BF (a priori = années anciennes) et BF (a priori = Cape Cod)
quand les facteurs de développement sont calculés sur toutes les survenances,
les 5 dernières ou les 3 dernières.
"""
import pandas as pd
import yaml

from ifrs17_platform.extraction.loader import (
    infer_valuation_year,
    load_schedule_p,
    select_entities,
)
from ifrs17_platform.reserving.bornhuetter_ferguson import (
    bornhuetter_ferguson,
    cape_cod_loss_ratio,
    select_prior_loss_ratio,
)
from ifrs17_platform.reserving.chain_ladder import chain_ladder
from ifrs17_platform.reserving.triangle import premium_by_accident_year, to_triangle

WINDOWS = [None, 5, 3]   # None = toutes les survenances


def entity_errors(df, code, vy, last_lag, cfg, n_fac):
    """Erreur (%) de la réserve estimée vs réserve réelle, pour chaque méthode."""
    method, tail, floor = cfg["method"], cfg["tail"], cfg["floor"]
    paid = to_triangle(df, code, "paid", vy)
    premium = premium_by_accident_year(df, code)
    actual = (
        df[(df["entity_code"] == code) & (df["dev_lag"] == last_lag)]
        .set_index("accident_year")["paid"]
    )

    cl = chain_ladder(paid, method, tail, floor, n_fac)
    actual_reserve = actual.sum() - cl.latest.sum()

    elr_old = select_prior_loss_ratio(
        paid, premium, cfg["prior_n_years"], method, tail, floor, n_fac
    )
    elr_cc = cape_cod_loss_ratio(paid, premium, method, tail, floor, n_fac)
    reserves = {
        "CL": cl.reserve.sum(),
        "BF anciennes": bornhuetter_ferguson(
            paid, premium, elr_old, method, tail, floor, n_fac).reserve.sum(),
        "BF Cape Cod": bornhuetter_ferguson(
            paid, premium, elr_cc, method, tail, floor, n_fac).reserve.sum(),
    }
    return {k: 100 * (v / actual_reserve - 1) for k, v in reserves.items()}


def main() -> None:
    cfg = yaml.safe_load(open("config/settings.yaml"))
    data_cfg, res_cfg = cfg["data"], cfg["reserving"]

    df = load_schedule_p(data_cfg["raw_file"])
    vy = data_cfg.get("valuation_year") or infer_valuation_year(df)
    df = select_entities(df, data_cfg["n_entities"], data_cfg["min_premium"])
    last_lag = int(df["dev_lag"].max())
    codes = df["entity_code"].unique()

    blocks = {}
    for n_fac in WINDOWS:
        label = "toutes années" if n_fac is None else f"{n_fac} dernières"
        errs = pd.DataFrame(
            {c: entity_errors(df, c, vy, last_lag, res_cfg, n_fac) for c in codes}
        ).T                                     # lignes = entités, colonnes = méthodes
        blocks[label] = pd.DataFrame({
            "moyenne |erreur| %": errs.abs().mean(),
            "médiane |erreur| %": errs.abs().median(),
            "biais moyen %": errs.mean(),
        }).T
        print(f"\nFenêtre des facteurs : {label}")
        print(errs.round(1).to_string())

    pd.set_option("display.float_format", "{:,.1f}".format)
    pd.set_option("display.width", 200)
    print("\n=== SYNTHÈSE (erreur sur la réserve vs réalité) ===")
    print(pd.concat(blocks, names=["fenêtre"]).to_string())


if __name__ == "__main__":
    main()