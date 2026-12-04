"""Sensibilité du risk adjustment : et si l'incertitude de Mack était sous-estimée ?

Pré-requis : main.py, run_ifrs17.py et run_group.py déjà exécutés.
Résultat : tableau affiché + data/processed/ra_sensitivity.csv
"""
from pathlib import Path
import sys

import pandas as pd
import yaml

from ifrs17_platform.ifrs17.ra_sensitivity import Scenario, ra_by_entity, ra_sensitivity

PROCESSED = Path("data/processed")


def read_indexed(name: str) -> pd.DataFrame:
    df = pd.read_csv(PROCESSED / name, index_col=0)
    df.index.name = "entity_code"
    return df


def main() -> None:
    for f, script in [("group_lic.csv", "run_group.py"), ("reserving_summary.csv", "main.py")]:
        if not (PROCESSED / f).exists():
            print(f"Fichier manquant : {PROCESSED / f} -> lance d'abord python {script}")
            sys.exit(1)

    cfg = yaml.safe_load(Path("config/settings.yaml").read_text(encoding="utf-8"))
    conf = cfg["ifrs17"]["confidence_level"]
    lic = read_indexed("group_lic.csv")
    cv = read_indexed("reserving_summary.csv")["cv_pct"] / 100.0
    cv = cv.reindex(lic.index)

    scenarios = [
        Scenario(f"Baseline (CV Mack, {conf:.0%})", confidence=conf),
        Scenario(f"CV floor 5% ({conf:.0%})", confidence=conf, cv_floor=0.05),
        Scenario(f"CV floor 8% ({conf:.0%})", confidence=conf, cv_floor=0.08),
        Scenario(f"Model error +5% in quadrature ({conf:.0%})", confidence=conf,
                 cv_model_error=0.05),
        Scenario("Baseline CV, 85%", confidence=0.85),
        Scenario("Model error +5%, 85%", confidence=0.85, cv_model_error=0.05),
    ]

    # Contrôle : le scénario de base doit retrouver le RA de la chaîne principale
    base = ra_by_entity(lic, cv, scenarios[0])
    ref = lic["ra_rep"].sum()
    gap = 100 * (base["ra_rep"].sum() / ref - 1)
    print(f"Contrôle : RA de base recalculé = {base['ra_rep'].sum():,.0f} | "
          f"RA de run_group.py = {ref:,.0f} | écart = {gap:+.3f} %")
    if abs(gap) > 0.5:
        print("ATTENTION : le scénario de base ne reproduit pas le RA principal ; "
              "les écarts ci-dessous sont à lire avec prudence.")

    table = ra_sensitivity(lic, cv, scenarios)
    pd.set_option("display.width", 200)
    pd.set_option("display.float_format", "{:,.1f}".format)
    print("\nSensibilité du RA (groupe, milliers EUR, taux de change simulés)\n")
    shown = table.copy()
    shown["confidence"] = shown["confidence"].map("{:.0%}".format)
    print(shown.rename(columns={
        "confidence": "conf.", "ra_group": "RA", "ra_pct_bel": "RA % BEL",
        "lic_group": "LIC", "ra_vs_base_x": "RA / base"}))

    # Entité dominante : RA par scénario
    big = lic["lic_rep"].idxmax()
    print(f"\nEntité dominante {big} : RA (EUR k) par scénario")
    for sc in scenarios:
        d = ra_by_entity(lic, cv, sc)
        print(f"  {sc.name:<48} {d.loc[big, 'ra_rep']:>12,.0f}")

    table.to_csv(PROCESSED / "ra_sensitivity.csv")
    print(f"\nFichier enregistré : {PROCESSED / 'ra_sensitivity.csv'}")


if __name__ == "__main__":
    main()