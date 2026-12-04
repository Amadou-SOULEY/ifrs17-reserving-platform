import pandas as pd
import pytest

from ifrs17_platform.ifrs17.ra_sensitivity import (
    Scenario, lognormal_ra, ra_by_entity, ra_sensitivity,
)


def make_lic(cv):
    """Deux entités ; le RA de la table est généré avec la même formule (cas de référence)."""
    rows = {}
    for code, (res, bel, fx) in {1: (1000.0, 950.0, 0.7), 2: (100.0, 96.0, 1.0)}.items():
        ra = lognormal_ra(res, cv[code], 0.75) * bel / res
        rows[code] = dict(reserve_undiscounted=res, bel=bel, ra=ra, lic=bel + ra,
                          bel_rep=bel * fx, ra_rep=ra * fx, lic_rep=(bel + ra) * fx)
    return pd.DataFrame.from_dict(rows, orient="index")


CV = pd.Series({1: 0.02, 2: 0.20})


def test_baseline_reproduces_reference_ra():
    lic = make_lic(CV)
    d = ra_by_entity(lic, CV, Scenario("base"))
    assert d["ra_rep"].sum() == pytest.approx(lic["ra_rep"].sum(), rel=1e-12)


def test_ra_grows_with_confidence_and_zero_cv_gives_zero():
    assert lognormal_ra(100.0, 0.1, 0.9) > lognormal_ra(100.0, 0.1, 0.75) > 0
    assert lognormal_ra(100.0, 0.0, 0.75) == 0.0


def test_cv_floor_only_changes_entities_below_floor():
    lic = make_lic(CV)
    base = ra_by_entity(lic, CV, Scenario("base"))
    floored = ra_by_entity(lic, CV, Scenario("floor", cv_floor=0.05))
    assert floored.loc[1, "ra"] > base.loc[1, "ra"]               # CV 2 % relevé à 5 %
    assert floored.loc[2, "ra"] == pytest.approx(base.loc[2, "ra"])  # CV 20 % inchangé


def test_model_error_and_summary_table():
    lic = make_lic(CV)
    table = ra_sensitivity(lic, CV, [
        Scenario("Baseline"), Scenario("Floor 5%", cv_floor=0.05),
        Scenario("Model error 5%", cv_model_error=0.05), Scenario("85%", confidence=0.85),
    ])
    assert table.loc["Baseline", "ra_vs_base_x"] == pytest.approx(1.0)
    assert (table["ra_group"].iloc[1:] > table.loc["Baseline", "ra_group"]).all()


def test_invalid_confidence_is_refused():
    with pytest.raises(ValueError):
        lognormal_ra(100.0, 0.1, 0.4)