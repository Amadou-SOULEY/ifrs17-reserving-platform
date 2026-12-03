import pandas as pd

from ifrs17_platform.extraction.loader import load_schedule_p, select_entities
from ifrs17_platform.reserving.triangle import is_cumulative_monotone, to_triangle


def _fake_csv(tmp_path):
    """Fabrique un mini-fichier au format Schedule P (2 entités, 10x10)."""
    rows = []
    for code, scale in [(1, 100), (2, 50)]:
        for ay in range(1988, 1998):
            for lag in range(1, 11):
                rows.append({
                    "GRCODE": code, "GRNAME": f"Co{code}", "AccidentYear": ay,
                    "DevelopmentYear": ay + lag - 1, "DevelopmentLag": lag,
                    "IncurLoss_B": scale * lag, "CumPaidLoss_B": scale * lag * 0.8,
                    "BulkLoss_B": 0, "EarnedPremDIR_B": 1000, "EarnedPremCeded_B": 100,
                    "EarnedPremNet_B": scale * 10, "Single": 1, "PostedReserve97_B": 0,
                })
    p = tmp_path / "ppauto_pos.csv"
    pd.DataFrame(rows).to_csv(p, index=False)
    return p


def test_load_and_triangle(tmp_path):
    df = load_schedule_p(_fake_csv(tmp_path))
    assert len(df) == 200
    tri = to_triangle(df, 1, "paid", valuation_year=1997)
    assert tri.shape == (10, 10)
    assert tri.notna().sum().sum() == 55      # 10+9+...+1 cellules observées
    assert is_cumulative_monotone(tri)


def test_select_entities(tmp_path):
    df = load_schedule_p(_fake_csv(tmp_path))
    assert select_entities(df, 1)["entity_code"].unique().tolist() == [1]

def test_load_alternative_incurred_column_name(tmp_path):
    """Le loader accepte 'IncurredLosses' au lieu de 'IncurLoss'."""
    p = _fake_csv(tmp_path)
    raw = pd.read_csv(p).rename(columns={"IncurLoss_B": "IncurredLosses"})
    raw.to_csv(p, index=False)
    df = load_schedule_p(p)
    assert "incurred" in df.columns
    assert df.columns.is_unique




from ifrs17_platform.extraction.loader import infer_valuation_year


def test_infer_valuation_year(tmp_path):
    df = load_schedule_p(_fake_csv(tmp_path))
    assert infer_valuation_year(df) == 1997