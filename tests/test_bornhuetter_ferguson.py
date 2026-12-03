import numpy as np
import pandas as pd
import pytest

from ifrs17_platform.reserving.bornhuetter_ferguson import (
    bornhuetter_ferguson,
    cape_cod_loss_ratio,
    select_prior_loss_ratio,
)
from ifrs17_platform.reserving.chain_ladder import chain_ladder, development_factors

NAN = np.nan


@pytest.fixture
def tri():
    return pd.DataFrame(
        [[100.0, 150.0, 165.0], [110.0, 168.0, NAN], [120.0, NAN, NAN]],
        index=[2005, 2006, 2007], columns=[1, 2, 3],
    )


@pytest.fixture
def premium():
    return pd.Series({2005: 200.0, 2006: 210.0, 2007: 220.0})


def test_bf_by_hand(tri, premium):
    res = bornhuetter_ferguson(tri, premium, 0.8)
    cdf2 = 1.1
    cdf1 = (318 / 210) * 1.1
    assert res.reserve[2005] == pytest.approx(0.0)
    assert res.reserve[2006] == pytest.approx(210 * 0.8 * (1 - 1 / cdf2))
    assert res.reserve[2007] == pytest.approx(220 * 0.8 * (1 - 1 / cdf1))
    assert res.ultimate[2006] == pytest.approx(168 + res.reserve[2006])


def test_bf_equals_chain_ladder_when_prior_is_cl_ultimate(tri, premium):
    """Propriété connue : si l'a priori = ultime CL, alors BF = CL."""
    cl = chain_ladder(tri)
    elr = cl.ultimate / premium
    bf = bornhuetter_ferguson(tri, premium, elr)
    assert bf.ultimate.to_numpy() == pytest.approx(cl.ultimate.to_numpy())


def test_bf_with_zero_prior_gives_zero_reserve(tri, premium):
    assert bornhuetter_ferguson(tri, premium, 0.0).reserve.sum() == pytest.approx(0.0)


def test_missing_premium_raises(tri):
    with pytest.raises(ValueError):
        bornhuetter_ferguson(tri, pd.Series({2005: 200.0}), 0.8)


def test_select_prior_uses_oldest_years(tri, premium):
    elr = select_prior_loss_ratio(tri, premium, n_years=1)
    assert elr == pytest.approx(165.0 / 200.0)


def test_floor_prevents_factor_below_one():
    t = pd.DataFrame(
        [[100.0, 150.0, 140.0], [110.0, 168.0, NAN], [120.0, NAN, NAN]],
        index=[2005, 2006, 2007], columns=[1, 2, 3],
    )
    assert development_factors(t)[2] < 1.0
    assert development_factors(t, floor=1.0)[2] == 1.0
    assert chain_ladder(t, floor=1.0).reserve[2006] == pytest.approx(0.0)

def test_cape_cod_by_hand(tri, premium):
    cdf1 = (318 / 210) * 1.1
    expected = (165 + 168 + 120) / (200 * 1.0 + 210 / 1.1 + 220 / cdf1)
    assert cape_cod_loss_ratio(tri, premium) == pytest.approx(expected)


def test_cape_cod_recovers_true_loss_ratio():
    """Triangle généré par un schéma exact (50 %, 80 %, 100 %) et un S/P de 70 %."""
    t = pd.DataFrame(
        [[35.0, 56.0, 70.0], [35.0, 56.0, NAN], [35.0, NAN, NAN]],
        index=[2005, 2006, 2007], columns=[1, 2, 3],
    )
    prem = pd.Series({2005: 100.0, 2006: 100.0, 2007: 100.0})
    assert cape_cod_loss_ratio(t, prem) == pytest.approx(0.7)