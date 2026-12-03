"""Diagnostic d'une entité : triangle, facteurs individuels et anomalies.
Usage : python diagnose.py 33499
"""
import sys

import pandas as pd
import yaml

from ifrs17_platform.controls.anomalies import flag_link_ratio_outliers, link_ratios
from ifrs17_platform.extraction.loader import infer_valuation_year, load_schedule_p
from ifrs17_platform.reserving.chain_ladder import chain_ladder
from ifrs17_platform.reserving.triangle import premium_by_accident_year, to_triangle

code = int(sys.argv[1])
cfg = yaml.safe_load(open("config/settings.yaml"))["data"]
df = load_schedule_p(cfg["raw_file"])
vy = cfg.get("valuation_year") or infer_valuation_year(df)

pd.set_option("display.width", 220)
pd.set_option("display.max_columns", None)
pd.set_option("display.float_format", "{:,.2f}".format)

paid = to_triangle(df, code, "paid", vy)
print(f"Entité {code} | arrêté {vy}\n\nPayés cumulés :\n{paid.round(0)}")
print(f"\nFacteurs individuels :\n{link_ratios(paid)}")
print(f"\nAnomalies :\n{flag_link_ratio_outliers(paid)}")

premium = premium_by_accident_year(df, code).loc[paid.index]
cl = chain_ladder(paid, floor=1.0)

# Paiements réellement observés au dernier lag (rétro-test par survenance)
last_lag = int(df["dev_lag"].max())
actual = (
    df[(df["entity_code"] == code) & (df["dev_lag"] == last_lag)]
    .set_index("accident_year")["paid"]
    .loc[paid.index]
)
detail = pd.DataFrame({
    "premium": premium,
    "paid_to_date": cl.latest,
    "loss_ratio_cl": cl.ultimate / premium,
    "reserve_cl": cl.reserve,
    "actual_reserve": actual - cl.latest,
})
detail["error"] = detail["reserve_cl"] - detail["actual_reserve"]
print(f"\nDétail par survenance (CL, plancher 1.0) :\n{detail}")
print(f"\nTotal : réserve CL {detail['reserve_cl'].sum():,.0f} | "
      f"réserve réelle {detail['actual_reserve'].sum():,.0f}")