"""Chain-Ladder et Bornhuetter-Ferguson sur les payés : contrôles, calcul, rétro-test."""
from pathlib import Path

import pandas as pd
import yaml

from ifrs17_platform.controls.anomalies import flag_link_ratio_outliers
from ifrs17_platform.controls.quality_checks import (
    check_chain_ladder_consistency,
    check_negative_reserves,
    has_blocking_error,
    run_triangle_checks,
)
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
from ifrs17_platform.reserving.mack import mack
from ifrs17_platform.reserving.triangle import premium_by_accident_year, to_triangle


def main() -> None:
    cfg = yaml.safe_load(open("config/settings.yaml"))
    data_cfg, res_cfg = cfg["data"], cfg["reserving"]
    method, tail, floor = res_cfg["method"], res_cfg["tail"], res_cfg["floor"]
    n_fac = res_cfg.get("factor_n_years")   # None = toutes les survenances

    df = load_schedule_p(data_cfg["raw_file"])
    valuation_year = data_cfg.get("valuation_year") or infer_valuation_year(df)
    df = select_entities(df, data_cfg["n_entities"], data_cfg["min_premium"])
    last_lag = int(df["dev_lag"].max())

    rows, control_log = [], []
    for code in df["entity_code"].unique():
        paid = to_triangle(df, code, "paid", valuation_year)
        incurred = to_triangle(df, code, "incurred", valuation_year)

        # 1) Contrôles AVANT calcul
        results = run_triangle_checks(paid, incurred)
        if has_blocking_error(results):
            print(f"Entité {code} exclue (erreur bloquante).")
            control_log += [(code, r.check, r.severity, r.passed, r.message) for r in results]
            continue

        # 2) Calculs : Chain-Ladder puis Bornhuetter-Ferguson
        cl = chain_ladder(paid, method, tail, floor, n_fac)
        premium = premium_by_accident_year(df, code)
        if res_cfg["prior_method"] == "cape_cod":
            elr = cape_cod_loss_ratio(paid, premium, method, tail, floor, n_fac)
        else:
            elr = select_prior_loss_ratio(
                paid, premium, res_cfg["prior_n_years"], method, tail, floor, n_fac
            )
        bf = bornhuetter_ferguson(paid, premium, elr, method, tail, floor, n_fac)
        mk = mack(paid, n_fac)   # incertitude de la réserve (sans plancher ni queue)

        # 3) Contrôles APRÈS calcul + anomalies
        results += [check_chain_ladder_consistency(cl, tail), check_negative_reserves(cl)]
        control_log += [(code, r.check, r.severity, r.passed, r.message) for r in results]
        outliers = flag_link_ratio_outliers(paid)

        # 4) Rétro-test : paiements réellement observés au dernier lag
        actual = (
            df[(df["entity_code"] == code) & (df["dev_lag"] == last_lag)]
            .set_index("accident_year")["paid"]
        )
        rows.append({
            "entity_code": code,
            "paid_to_date": cl.latest.sum(),
            "reserve_cl": cl.reserve.sum(),
            "reserve_bf": bf.reserve.sum(),
            "reserve_mack": mk.total_reserve,
            "mack_se": mk.total_se,
            "cv_pct": 100 * mk.total_cv,
            "actual_ultimate": actual.sum(),
            "prior_elr": elr,
            "n_warnings": sum((not r.passed) and r.severity == "WARNING" for r in results),
            "n_outliers": len(outliers),
        })

    summary = pd.DataFrame(rows).set_index("entity_code")
    summary["actual_reserve"] = summary["actual_ultimate"] - summary["paid_to_date"]
    summary["err_cl_pct"] = 100 * (summary["reserve_cl"] / summary["actual_reserve"] - 1)
    summary["err_bf_pct"] = 100 * (summary["reserve_bf"] / summary["actual_reserve"] - 1)
    # Écart réel standardisé : (réserve réelle - réserve Mack) / erreur standard
    summary["z_mack"] = (summary["actual_reserve"] - summary["reserve_mack"]) / summary["mack_se"]

    pd.set_option("display.float_format", "{:,.1f}".format)
    pd.set_option("display.width", 220)
    pd.set_option("display.max_columns", None)
    print(f"Arrêté : {valuation_year} | montants en milliers USD | "
          f"méthode={method}, tail={tail}, plancher={floor}, "
          f"fenêtre facteurs={n_fac or 'toutes années'}, "
          f"a priori BF={res_cfg['prior_method']}\n")
    print(summary[["actual_reserve", "reserve_cl", "reserve_bf", "err_cl_pct",
                   "err_bf_pct", "prior_elr", "n_warnings", "n_outliers"]])
    print("\nIncertitude de Mack (réserve totale par entité) :")
    print(summary[["reserve_mack", "mack_se", "cv_pct", "z_mack"]])
    within1 = int((summary["z_mack"].abs() <= 1).sum())
    within2 = int((summary["z_mack"].abs() <= 1.96).sum())
    print(f"Réserve réelle à moins de 1 erreur standard : {within1}/{len(summary)} "
          f"| à moins de 1,96 : {within2}/{len(summary)}")
    print("\nErreur absolue moyenne (réserve) : "
          f"CL = {summary['err_cl_pct'].abs().mean():.1f} % | "
          f"BF = {summary['err_bf_pct'].abs().mean():.1f} %")

    out = Path("data/processed")
    out.mkdir(parents=True, exist_ok=True)
    summary.to_csv(out / "reserving_summary.csv")
    pd.DataFrame(
        control_log, columns=["entity_code", "check", "severity", "passed", "message"]
    ).to_csv(out / "controls_report.csv", index=False)
    print(f"\nFichiers enregistrés dans {out}")


if __name__ == "__main__":
    main()