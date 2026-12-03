import yaml

from ifrs17_platform.extraction.loader import (
    infer_valuation_year,
    load_schedule_p,
    select_entities,
)
from ifrs17_platform.reserving.triangle import to_triangle

cfg = yaml.safe_load(open("config/settings.yaml"))["data"]

df = load_schedule_p(cfg["raw_file"])
print("Lignes, colonnes :", df.shape, "| Entités :", df["entity_code"].nunique())
print("Survenances :", df["accident_year"].min(), "-", df["accident_year"].max())

valuation_year = cfg.get("valuation_year") or infer_valuation_year(df)
print("Année d'arrêté :", valuation_year)

df = select_entities(df, cfg["n_entities"], cfg["min_premium"])
print("Entités retenues :", df["entity_code"].nunique())

code = df["entity_code"].iloc[0]
print(f"\nTriangle des payés, entité {code} (milliers USD) :")
print(to_triangle(df, code, "paid", valuation_year).round(0))