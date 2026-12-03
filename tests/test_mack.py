import numpy as np
import pandas as pd
import pytest

from ifrs17_platform.reserving.chain_ladder import chain_ladder
from ifrs17_platform.reserving.mack import mack

NAN = np.nan


@pytest.fixture
def raa_triangle():
    """Triangle RAA : référence publiée (Mack 1993)."""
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


def test_mack_raa_published_values(raa_triangle):
    """Valeurs publiées pour RAA : réserve 52 135, erreur standard totale 26 909."""
    res = mack(raa_triangle)
    assert res.total_reserve == pytest.approx(52135, abs=1)
    assert res.total_se == pytest.approx(26909, abs=1)
    assert res.total_cv == pytest.approx(0.516, abs=1e-3)
    assert res.se[1990] == pytest.approx(24566, abs=1)
    assert res.se[1981] == 0.0          # survenance entièrement développée


def test_mack_reserve_equals_chain_ladder(raa_triangle):
    res = mack(raa_triangle)
    cl = chain_ladder(raa_triangle)
    assert res.reserve.to_numpy() == pytest.approx(cl.reserve.to_numpy())


def test_total_se_at_least_independent_sum(raa_triangle):
    """Les covariances entre survenances sont positives : total >= racine de la somme des carrés."""
    res = mack(raa_triangle)
    assert res.total_se >= np.sqrt((res.se ** 2).sum())


def test_zero_variance_when_pattern_is_exactly_regular():
    pattern = np.array([0.4, 0.7, 0.9, 1.0])
    ultimates = [100.0, 120.0, 90.0, 110.0]
    data = np.full((4, 4), NAN)
    for i, u in enumerate(ultimates):
        data[i, : 4 - i] = u * pattern[: 4 - i]
    tri = pd.DataFrame(data, index=[1, 2, 3, 4], columns=[1, 2, 3, 4])
    res = mack(tri)
    assert res.total_se == pytest.approx(0.0, abs=1e-9)


def test_large_window_equals_full_history(raa_triangle):
    full = mack(raa_triangle)
    windowed = mack(raa_triangle, n_years=99)
    assert windowed.total_se == pytest.approx(full.total_se)


def test_invalid_inputs_raise(raa_triangle):
    with pytest.raises(ValueError):
        mack(raa_triangle, n_years=1)
    with pytest.raises(ValueError):
        mack(raa_triangle.iloc[:, :3])          # non carré
    small = pd.DataFrame(
        [[1.0, 2.0, 3.0], [1.0, 2.0, NAN], [1.0, NAN, NAN]],
        index=[1, 2, 3], columns=[1, 2, 3],
    )
    with pytest.raises(ValueError):
        mack(small)                              # moins de 4 périodes