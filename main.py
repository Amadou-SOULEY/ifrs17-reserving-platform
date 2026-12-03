"""Chain-Ladder sur les payés de chaque entité : contrôles, calcul et rétro-test."""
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
from ifrs17_platform.reserving.chain_ladder import chain_ladder
from ifrs17_platform.reserving.triangle import to_triangle


def main() -> None:
    cfg = yaml.safe_load(open("config/settings.yaml"))["data"]

    df = load_schedule_p(cfg["raw_file"])
    valuation_year = cfg.get("valuation_year") or infer_valuation_year(df)
    df = select_entities(df, cfg["n_entities"], cfg["min_premium"])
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

        # 2) Calcul
        res = chain_ladder(paid, method="volume", tail=1.0)

        # 3) Contrôles APRÈS calcul + anomalies
        results += [check_chain_ladder_consistency(res), check_negative_reserves(res)]
        control_log += [(code, r.check, r.severity, r.passed, r.message) for r in results]
        outliers = flag_link_ratio_outliers(paid)

        # 4) Rétro-test : paiements réellement observés au dernier lag
        actual = (
            df[(df["entity_code"] == code) & (df["dev_lag"] == last_lag)]
            .set_index("accident_year")["paid"]
        )
        rows.append({
            "entity_code": code,
            "paid_to_date": res.latest.sum(),
            "ultimate_cl": res.ultimate.sum(),
            "reserve_cl": res.reserve.sum(),
            "actual_ultimate": actual.sum(),
            "n_warnings": sum((not r.passed) and r.severity == "WARNING" for r in results),
            "n_outliers": len(outliers),
        })

    summary = pd.DataFrame(rows).set_index("entity_code")
    summary["actual_reserve"] = summary["actual_ultimate"] - summary["paid_to_date"]
    summary["reserve_error_pct"] = 100 * (summary["reserve_cl"] / summary["actual_reserve"] - 1)

    pd.set_option("display.float_format", "{:,.1f}".format)
    pd.set_option("display.width", 200)
    pd.set_option("display.max_columns", None)
    print(f"Arrêté : {valuation_year} | montants en milliers USD\n")
    print(summary[["reserve_cl", "actual_reserve", "reserve_error_pct", "n_warnings", "n_outliers"]])

    out = Path("data/processed")
    out.mkdir(parents=True, exist_ok=True)
    summary.to_csv(out / "chain_ladder_paid_summary.csv")
    pd.DataFrame(
        control_log, columns=["entity_code", "check", "severity", "passed", "message"]
    ).to_csv(out / "controls_report.csv", index=False)
    print(f"\nFichiers enregistrés dans {out}")


if __name__ == "__main__":
    main()