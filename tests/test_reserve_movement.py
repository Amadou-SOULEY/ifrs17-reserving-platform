import numpy as np
import pandas as pd
import pytest

from ifrs17_platform.consolidation.currency_conversion import translate_movement
from ifrs17_platform.reserving.chain_ladder import chain_ladder
from ifrs17_platform.reserving.reserve_movement import opening_triangle, reserve_movement

NAN = np.nan


def make_triangle(ultimates, pattern, noise=0.0, seed=0):
    n = len(pattern)
    rng = np.random.default_rng(seed)
    data = np.full((n, n), NAN)
    for i, u in enumerate(ultimates):
        vals = u * np.array(pattern) * (1 + noise * rng.standard_normal(n))
        vals = np.maximum.accumulate(vals)
        data[i, : n - i] = vals[: n - i]
    return pd.DataFrame(data, index=range(2000, 2000 + n), columns=range(1, n + 1))


@pytest.fixture
def tri():
    return make_triangle(
        [100, 120, 90, 110, 130, 105], [0.3, 0.55, 0.75, 0.9, 0.97, 1.0], noise=0.03
    )


def test_opening_triangle_shape_and_masking(tri):
    op = opening_triangle(tri)
    assert op.shape == (5, 5)
    assert op.notna().sum(axis=1).tolist() == [5, 4, 3, 2, 1]
    # la partie observée est identique à celle de la clôture
    assert op.iloc[0, 0] == tri.iloc[0, 0]


def test_identity_roll_forward_is_exact(tri):
    m = reserve_movement(tri)
    assert m.identity_gap == pytest.approx(0.0, abs=1e-8)
    assert m.totals["closing"] == pytest.approx(chain_ladder(tri).reserve.sum())
    assert m.totals["opening"] == pytest.approx(
        chain_ladder(opening_triangle(tri)).reserve.sum()
    )


def test_identity_holds_with_window_and_floor(tri):
    m = reserve_movement(tri, floor=1.0, n_years=3)
    assert m.identity_gap == pytest.approx(0.0, abs=1e-8)


def test_exact_pattern_gives_no_variance():
    """Cadence parfaitement régulière et terminée avant le dernier lag : rien d'inattendu,
    pas de changement d'hypothèses. (Le triangle d'ouverture a un lag de moins et suppose
    le développement terminé au dernier lag : la cadence doit donc l'être déjà.)"""
    tri = make_triangle([100, 120, 90, 110, 130], [0.4, 0.7, 0.9, 1.0, 1.0])
    m = reserve_movement(tri)
    t = m.totals
    assert t["experience"] == pytest.approx(0.0, abs=1e-8)
    assert t["assumptions"] == pytest.approx(0.0, abs=1e-8)
    assert m.by_accident_year["actual_paid"].to_numpy() == pytest.approx(
        m.by_accident_year["expected_paid"].to_numpy()
    )


def test_experience_formula_matches_closed_form(tri):
    """experience_i = (cumul réel - cumul attendu) x (CDF_ouv - 1), hors dernière ligne mature."""
    m = reserve_movement(tri)
    op_tri = opening_triangle(tri)
    op = chain_ladder(op_tri)
    ay = tri.index[2]          # une survenance au milieu
    lag = op_tri.loc[ay].last_valid_index()
    nxt = lag + 1
    expected = (tri.loc[ay, nxt] - op.projected.loc[ay, nxt]) * (op.cdf[nxt] - 1)
    assert m.by_accident_year.loc[ay, "experience"] == pytest.approx(expected)


def test_unexpected_payment_increases_reserve_and_experience(tri):
    bumped = tri.copy()
    ay, lag = tri.index[2], 4    # dernière cellule observée de cette ligne
    assert not np.isnan(bumped.loc[ay, lag]) and np.isnan(bumped.loc[ay, lag + 1])
    base = reserve_movement(tri).by_accident_year.loc[ay, "experience"]
    bumped.loc[ay, lag] *= 1.10
    assert reserve_movement(bumped).by_accident_year.loc[ay, "experience"] > base


def test_invalid_triangle_raises(tri):
    with pytest.raises(ValueError):
        reserve_movement(tri.iloc[:, :4])


def test_translation_balances_and_vanishes_when_rates_equal():
    totals = pd.Series({"opening": 100.0, "expected_release": -30.0, "experience": 5.0,
                        "assumptions": -2.0, "new_year": 40.0, "closing": 113.0})
    rates = {"EUR": 1.0, "USD": 0.5}
    flat = translate_movement(totals, "USD", rates, rates, rates, "EUR")
    assert flat["fx_effect"] == pytest.approx(0.0)
    assert flat["closing"] == pytest.approx(56.5)

    op, avg, cl = {"EUR": 1.0, "USD": 0.6}, {"EUR": 1.0, "USD": 0.55}, {"EUR": 1.0, "USD": 0.5}
    t = translate_movement(totals, "USD", op, avg, cl, "EUR")
    flows = t[["expected_release", "experience", "assumptions", "new_year"]].sum()
    assert t["opening"] + flows + t["fx_effect"] == pytest.approx(t["closing"])
    assert t["opening"] == pytest.approx(60.0)
    assert t["expected_release"] == pytest.approx(-16.5)