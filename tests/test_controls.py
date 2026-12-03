import numpy as np
import pandas as pd

from ifrs17_platform.controls.anomalies import flag_link_ratio_outliers, link_ratios
from ifrs17_platform.controls.quality_checks import (
    check_cumulative_monotone,
    check_no_negative,
    check_paid_vs_incurred,
    check_triangle_shape,
    has_blocking_error,
    run_triangle_checks,
)
from ifrs17_platform.reserving.chain_ladder import chain_ladder

NAN = np.nan


def _clean():
    return pd.DataFrame(
        [[100.0, 150.0, 165.0], [110.0, 168.0, NAN], [120.0, NAN, NAN]],
        index=[2005, 2006, 2007], columns=[1, 2, 3],
    )


def test_clean_triangle_passes_all_checks():
    assert all(r.passed for r in run_triangle_checks(_clean()))


def test_shape_detects_hole():
    tri = _clean()
    tri.loc[2005, 2] = NAN          # trou : lag 3 observé mais pas lag 2
    assert not check_triangle_shape(tri).passed


def test_negative_value_is_blocking():
    tri = _clean()
    tri.loc[2006, 1] = -5.0
    results = run_triangle_checks(tri)
    assert not check_no_negative(tri).passed
    assert has_blocking_error(results)


def test_decreasing_cumulative_is_only_a_warning():
    tri = _clean()
    tri.loc[2006, 2] = 90.0
    r = check_cumulative_monotone(tri)
    assert not r.passed and r.severity == "WARNING"
    assert not has_blocking_error(run_triangle_checks(tri))


def test_paid_greater_than_incurred_flagged():
    paid = _clean()
    incurred = paid * 0.5
    assert not check_paid_vs_incurred(paid, incurred).passed


def test_link_ratios_values():
    r = link_ratios(_clean())
    assert r.loc[2005, 1] == 1.5
    assert r.shape == (3, 2)


def test_outlier_detected_on_raa_1982():
    """Dans le triangle RAA, AY 1982 passe de 106 à 4285 au lag 1->2 (x40)."""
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
    tri = pd.DataFrame(rows, index=range(1981, 1991), columns=range(1, 11))
    out = flag_link_ratio_outliers(tri)
    assert ((out["accident_year"] == 1982) & (out["lag"] == 1)).any()


def test_chain_ladder_consistency_passes_on_valid_result():
    from ifrs17_platform.controls.quality_checks import (
        check_chain_ladder_consistency,
        check_negative_reserves,
    )
    res = chain_ladder(_clean())
    assert check_chain_ladder_consistency(res).passed
    assert check_negative_reserves(res).passed