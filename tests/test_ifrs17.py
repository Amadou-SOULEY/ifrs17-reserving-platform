import math

import numpy as np
import pandas as pd
import pytest

from ifrs17_platform.ifrs17.bel import compute_bel
from ifrs17_platform.ifrs17.discounting import (
    discount_factors,
    future_cash_flows,
    spot_rates_at,
)
from ifrs17_platform.ifrs17.lic import LICResult
from ifrs17_platform.ifrs17.risk_adjustment import (
    discounted_risk_adjustment,
    lognormal_risk_adjustment,
)
from ifrs17_platform.reserving.chain_ladder import chain_ladder

NAN = np.nan


@pytest.fixture
def tri():
    return pd.DataFrame(
        [[100.0, 150.0, 165.0], [110.0, 168.0, NAN], [120.0, NAN, NAN]],
        index=[2005, 2006, 2007], columns=[1, 2, 3],
    )


def test_interpolation_between_tenors():
    assert spot_rates_at([2.0], [1, 3], [0.02, 0.04])[0] == pytest.approx(0.03)
    assert spot_rates_at([0.5], [1, 3], [0.02, 0.04])[0] == pytest.approx(0.02)   # plat avant
    assert spot_rates_at([9.0], [1, 3], [0.02, 0.04])[0] == pytest.approx(0.04)   # plat après


def test_discount_factor_flat_curve():
    dfs = discount_factors([2.0], [1, 10], [0.05, 0.05])
    assert dfs.iloc[0] == pytest.approx(1 / 1.05 ** 2)


def test_future_cash_flows_timing_and_total(tri):
    res = chain_ladder(tri)
    flows = future_cash_flows(tri, res.projected, valuation_year=2007)
    p = res.projected
    # Paiements de 2008 (t = 0,5) : AY 2006 lag 3 + AY 2007 lag 2
    expected_t05 = (p.loc[2006, 3] - p.loc[2006, 2]) + (p.loc[2007, 2] - p.loc[2007, 1])
    assert flows[0.5].sum() == pytest.approx(expected_t05)
    # Paiements de 2009 (t = 1,5) : AY 2007 lag 3
    assert flows[1.5].sum() == pytest.approx(p.loc[2007, 3] - p.loc[2007, 2])
    # Le total des flux futurs est exactement la réserve Chain-Ladder
    assert flows.to_numpy().sum() == pytest.approx(res.reserve.sum())
    assert flows.loc[2005].sum() == 0.0     # survenance entièrement développée


def test_bel_equals_undiscounted_with_zero_rates(tri):
    res = chain_ladder(tri)
    flows = future_cash_flows(tri, res.projected, 2007)
    bel = compute_bel(flows, [1, 10], [0.0, 0.0])
    assert bel.bel.sum() == pytest.approx(bel.undiscounted.sum())


def test_bel_below_undiscounted_with_positive_rates(tri):
    res = chain_ladder(tri)
    flows = future_cash_flows(tri, res.projected, 2007)
    bel = compute_bel(flows, [1, 10], [0.04, 0.04])
    assert bel.bel.sum() < bel.undiscounted.sum()
    assert (bel.discount_effect <= 1e-12).all()


def test_bel_by_hand_single_flow():
    flows = pd.DataFrame({1.5: [100.0]}, index=[2007])
    bel = compute_bel(flows, [1, 10], [0.05, 0.05])
    assert bel.bel.iloc[0] == pytest.approx(100 / 1.05 ** 1.5)


def test_risk_adjustment_matches_monte_carlo():
    """Contrôle indépendant : quantile à 75 % d'une log-normale simulée (moyenne 100, CV 10 %)."""
    mean, cv = 100.0, 0.10
    sigma = math.sqrt(math.log(1 + cv ** 2))
    mu = math.log(mean) - sigma ** 2 / 2
    sample = np.random.default_rng(0).lognormal(mu, sigma, 2_000_000)
    assert sample.mean() == pytest.approx(mean, rel=1e-3)
    empirical = np.quantile(sample, 0.75) - mean
    assert lognormal_risk_adjustment(mean, cv, 0.75) == pytest.approx(empirical, abs=0.1)


def test_risk_adjustment_properties():
    assert lognormal_risk_adjustment(100.0, 0.0, 0.75) == 0.0
    ra75 = lognormal_risk_adjustment(100.0, 0.10, 0.75)
    ra90 = lognormal_risk_adjustment(100.0, 0.10, 0.90)
    assert 0 < ra75 < ra90
    assert lognormal_risk_adjustment(200.0, 0.10, 0.75) == pytest.approx(2 * ra75)
    with pytest.raises(ValueError):
        lognormal_risk_adjustment(100.0, 0.10, 0.5)


def test_discounted_ra_scaling_and_lic():
    assert discounted_risk_adjustment(10.0, 100.0, 90.0) == pytest.approx(9.0)
    lic = LICResult(undiscounted_reserve=100.0, bel=90.0, risk_adjustment=9.0)
    assert lic.lic == pytest.approx(99.0)
    assert lic.discount_effect == pytest.approx(-10.0)
    assert lic.ra_pct_of_bel == pytest.approx(10.0)