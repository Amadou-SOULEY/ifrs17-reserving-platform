import pandas as pd
import pytest

from ifrs17_platform.consolidation.currency_conversion import (
    convert_amount,
    convert_columns,
    validate_rates,
)
from ifrs17_platform.consolidation.group_reporting import (
    by_currency,
    consolidate,
    fx_sensitivity,
)

RATES = {"EUR": 1.0, "USD": 0.5, "GBP": 1.25}


@pytest.fixture
def table():
    return pd.DataFrame(
        {"lic": [100.0, 200.0, 40.0]}, index=[1, 2, 3]
    ), {1: "USD", 2: "EUR", 3: "GBP"}


def test_convert_amount_by_hand():
    assert convert_amount(100.0, "USD", RATES, "EUR") == pytest.approx(50.0)
    assert convert_amount(100.0, "EUR", RATES, "EUR") == pytest.approx(100.0)


def test_invalid_rates_raise():
    with pytest.raises(ValueError):
        validate_rates({"USD": 0.5}, "EUR")                      # devise de reporting absente
    with pytest.raises(ValueError):
        validate_rates({"EUR": 1.1, "USD": 0.5}, "EUR")          # EUR != 1
    with pytest.raises(ValueError):
        validate_rates({"EUR": 1.0, "USD": -0.5}, "EUR")
    with pytest.raises(ValueError):
        convert_amount(1.0, "JPY", RATES, "EUR")                 # taux manquant


def test_consolidated_equals_sum_of_converted(table):
    df, ccy = table
    rep = convert_columns(df, ccy, ["lic"], RATES, "EUR")
    assert rep["lic_rep"].tolist() == pytest.approx([50.0, 200.0, 50.0])
    assert consolidate(rep, ["lic"])["lic"] == pytest.approx(300.0)


def test_missing_entity_currency_raises(table):
    df, ccy = table
    del ccy[3]
    with pytest.raises(ValueError):
        convert_columns(df, ccy, ["lic"], RATES, "EUR")


def test_by_currency_shares_sum_to_100(table):
    df, ccy = table
    rep = convert_columns(df, ccy, ["lic"], RATES, "EUR")
    g = by_currency(rep, "lic")
    assert g["share_pct"].sum() == pytest.approx(100.0)
    assert g.loc["USD", "local"] == pytest.approx(100.0)
    assert g.loc["USD", "reporting"] == pytest.approx(50.0)


def test_fx_sensitivity_matches_full_recomputation(table):
    """Contrôle indépendant : on recalcule le total avec USD -10 %."""
    df, ccy = table
    rep = convert_columns(df, ccy, ["lic"], RATES, "EUR")
    shocked = dict(RATES, USD=RATES["USD"] * 0.9)
    rep2 = convert_columns(df, ccy, ["lic"], shocked, "EUR")
    delta = consolidate(rep2, ["lic"])["lic"] - consolidate(rep, ["lic"])["lic"]
    assert fx_sensitivity(rep, "lic", "EUR", 0.10)["USD"] == pytest.approx(delta)
    assert "EUR" not in fx_sensitivity(rep, "lic", "EUR", 0.10).index