import numpy as np
import pandas as pd
import pytest

from ifrs17_platform.reserving.chain_ladder import (
    chain_ladder,
    cumulative_factors,
    development_factors,
)

NAN = np.nan


@pytest.fixture
def small_triangle():
    """Triangle 3x3 dont le résultat est calculable à la main."""
    return pd.DataFrame(
        [[100.0, 150.0, 165.0], [110.0, 168.0, NAN], [120.0, NAN, NAN]],
        index=[2005, 2006, 2007],
        columns=[1, 2, 3],
    )


@pytest.fixture
def raa_triangle():
    """Triangle RAA (Mack 1993), référence classique des manuels de provisionnement."""
    rows = [
        [5012, 8269, 10907, 11805, 13539, 16181, 18009, 18608, 18662, 18834],
        [106, 4285, 5396, 10666, 13782, 15599, 15496, 16169, 16704, NAN],
        [3410, 8992, 13873, 16141, 18735, 22214, 22863, 23466, NAN, NAN],
        [5655, 11555, 15766, 21266, 23425, 26083, 27067, NAN, NAN, NAN],
        [1092, 9565, 15836, 22169, 25955, 26180, NAN, NAN, NAN, NAN],
        [1513, 6445, 11702, 12935, 15852, NAN, NAN, NAN, NAN, NAN],
        [557, 4020, 10946, 12314, NAN, NAN, NAN, NAN, NAN, NAN],
        [1351, 6947, 13112, NAN, NAN, NAN, NAN, NAN, NAN, NAN],
        [3133, 5395, NAN, NAN, NAN, NAN, NAN, NAN, NAN, NAN],
        [2063, NAN, NAN, NAN, NAN, NAN, NAN, NAN, NAN, NAN],
    ]
    return pd.DataFrame(rows, index=range(1981, 1991), columns=range(1, 11))


def test_volume_factors_by_hand(small_triangle):
    f = development_factors(small_triangle, "volume")
    assert f[1] == pytest.approx(318 / 210)   # (150+168)/(100+110)
    assert f[2] == pytest.approx(165 / 150)


def test_simple_factors_differ_from_volume(small_triangle):
    f = development_factors(small_triangle, "simple")
    assert f[1] == pytest.approx((150 / 100 + 168 / 110) / 2)


def test_cdf_and_tail(small_triangle):
    f = development_factors(small_triangle)
    cdf = cumulative_factors(f, tail=1.05)
    assert cdf[3] == pytest.approx(1.05)
    assert cdf[2] == pytest.approx(1.1 * 1.05)
    assert cdf[1] == pytest.approx(f[1] * 1.1 * 1.05)


def test_chain_ladder_by_hand(small_triangle):
    res = chain_ladder(small_triangle)
    assert res.ultimate[2005] == pytest.approx(165.0)
    assert res.ultimate[2006] == pytest.approx(168 * 1.1)
    assert res.ultimate[2007] == pytest.approx(120 * (318 / 210) * 1.1)
    assert res.reserve[2005] == pytest.approx(0.0)
    assert res.reserve.sum() == pytest.approx(16.8 + 79.885714, rel=1e-6)


def test_projected_triangle_is_complete(small_triangle):
    res = chain_ladder(small_triangle)
    assert not res.projected.isna().any().any()
    # La partie observée n'est jamais modifiée
    assert res.projected.loc[2005, 3] == 165.0


def test_invalid_method_raises(small_triangle):
    with pytest.raises(ValueError):
        development_factors(small_triangle, "median")


def test_raa_reference(raa_triangle):
    """Référence publiée : réserve totale RAA ~ 52 135 (Chain-Ladder volume)."""
    res = chain_ladder(raa_triangle)
    assert res.factors[1] == pytest.approx(2.999, abs=1e-3)
    assert res.reserve.sum() == pytest.approx(52135, abs=1)

def test_n_years_uses_only_most_recent_accident_years(small_triangle):
    f = development_factors(small_triangle, n_years=1)
    assert f[1] == pytest.approx(168 / 110)    # seule AY 2006 (la plus récente avec lag 2)
    assert f[2] == pytest.approx(165 / 150)    # une seule observation de toute façon
    # fenêtre assez large = tous les points
    assert development_factors(small_triangle, n_years=5)[1] == pytest.approx(318 / 210)