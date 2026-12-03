"""Conversion de devises vers la devise de reporting du groupe."""
from __future__ import annotations

import pandas as pd


def validate_rates(rates: dict[str, float], reporting_currency: str) -> None:
    """Taux = unités de devise de reporting pour 1 unité de devise locale."""
    if reporting_currency not in rates:
        raise ValueError(f"Taux manquant pour la devise de reporting {reporting_currency}.")
    if abs(rates[reporting_currency] - 1.0) > 1e-12:
        raise ValueError("Le taux de la devise de reporting doit valoir 1.0.")
    bad = {c: r for c, r in rates.items() if r <= 0}
    if bad:
        raise ValueError(f"Taux de change non positifs : {bad}")


def convert_amount(
    amount: float, currency: str, rates: dict[str, float], reporting_currency: str
) -> float:
    """Convertit un montant en devise locale vers la devise de reporting."""
    validate_rates(rates, reporting_currency)
    if currency not in rates:
        raise ValueError(f"Taux de change manquant pour {currency}.")
    return amount * rates[currency]


def convert_columns(
    df: pd.DataFrame,
    currency_by_entity: dict,
    columns: list[str],
    rates: dict[str, float],
    reporting_currency: str,
) -> pd.DataFrame:
    """Ajoute, pour chaque colonne c, une colonne c_rep convertie ; ajoute 'currency'."""
    validate_rates(rates, reporting_currency)
    missing = [e for e in df.index if e not in currency_by_entity]
    if missing:
        raise ValueError(f"Devise non définie pour les entités : {missing}")
    out = df.copy()
    out["currency"] = [currency_by_entity[e] for e in df.index]
    unknown = sorted(set(out["currency"]) - set(rates))
    if unknown:
        raise ValueError(f"Taux de change manquant pour : {unknown}")
    fx = out["currency"].map(rates)
    for c in columns:
        out[f"{c}_rep"] = out[c] * fx
    return out

MOVEMENT_FLOWS = ["expected_release", "experience", "assumptions", "new_year"]


def translate_movement(
    totals: pd.Series, currency: str, fx_open: dict, fx_avg: dict, fx_close: dict,
    reporting_currency: str,
) -> pd.Series:
    """Roll-forward converti : ouverture au taux d'ouverture, flux au taux moyen,
    clôture au taux de clôture ; l'écart de conversion équilibre le tout.

    fx_effect = clôture_rep - ouverture_rep - somme(flux_rep). Taux = unités de
    devise de reporting pour 1 unité de devise locale.
    """
    for rates in (fx_open, fx_avg, fx_close):
        validate_rates(rates, reporting_currency)
        if currency not in rates:
            raise ValueError(f"Taux de change manquant pour {currency}.")
    out = {"opening": totals["opening"] * fx_open[currency]}
    for k in MOVEMENT_FLOWS:
        out[k] = totals[k] * fx_avg[currency]
    out["closing"] = totals["closing"] * fx_close[currency]
    out["fx_effect"] = out["closing"] - out["opening"] - sum(out[k] for k in MOVEMENT_FLOWS)
    return pd.Series(out)