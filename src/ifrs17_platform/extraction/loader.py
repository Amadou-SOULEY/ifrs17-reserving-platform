"""Chargement et validation du jeu de données CAS Schedule P (Meyers & Shi)."""
from __future__ import annotations

import logging
import re
from pathlib import Path

import pandas as pd

logger = logging.getLogger(__name__)

# Noms d'origine -> noms standardisés (anglais, car l'équipe est internationale)
COLUMN_MAP = {
    "GRCODE": "entity_code",
    "GRNAME": "entity_name",
    "AccidentYear": "accident_year",
    "DevelopmentYear": "calendar_year",
    "DevelopmentLag": "dev_lag",
    "IncurLoss": "incurred",
    "IncurredLosses": "incurred",
    "CumPaidLoss": "paid",
    "BulkLoss": "bulk",
    "EarnedPremDIR": "premium_direct",
    "EarnedPremCeded": "premium_ceded",
    "EarnedPremNet": "premium_net",
}
REQUIRED = list(dict.fromkeys(COLUMN_MAP.values()))


def _strip_lob_suffix(col: str) -> str:
    """Retire le suffixe de branche ('_B', '_C', ...) pour que le même code
    fonctionne sur toutes les branches (auto, RC, accidents du travail...)."""
    return re.sub(r"_[A-Z]$", "", col.strip())


def load_schedule_p(path: str | Path) -> pd.DataFrame:
    """Charge le CSV, renomme les colonnes et contrôle le schéma."""
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"Fichier introuvable : {path}")

    raw = pd.read_csv(path)
    raw.columns = [_strip_lob_suffix(c) for c in raw.columns]
    df = raw.rename(columns=COLUMN_MAP)

    # Contrôle 1 : toutes les colonnes attendues sont présentes
    missing = [c for c in REQUIRED if c not in df.columns]
    if missing:
        raise ValueError(
            f"Colonnes manquantes : {missing}. Colonnes trouvées : {list(raw.columns)}"
        )

    df = df[REQUIRED].copy()
    for col in ["accident_year", "calendar_year", "dev_lag"]:
        df[col] = df[col].astype(int)

    # Contrôle 2 : année calendaire = année de survenance + lag - 1
    bad = df[df["calendar_year"] != df["accident_year"] + df["dev_lag"] - 1]
    if not bad.empty:
        raise ValueError(f"{len(bad)} lignes avec année calendaire incohérente.")

    logger.info("Chargé %d lignes, %d entités", len(df), df["entity_code"].nunique())
    return df


def select_entities(df: pd.DataFrame, n: int, min_premium: float = 0.0) -> pd.DataFrame:
    """Garde les n plus grandes entités ayant un historique complet (10x10)."""
    # Une entité complète a autant de lignes que le maximum (100 = 10 x 10)
    counts = df.groupby("entity_code").size()
    complete = counts[counts == counts.max()].index
    df = df[df["entity_code"].isin(complete)]

    # Taille = somme des primes nettes au premier lag (une ligne par année)
    size = (
        df[df["dev_lag"] == 1]
        .groupby("entity_code")["premium_net"]
        .sum()
        .loc[lambda s: s >= min_premium]
        .sort_values(ascending=False)
    )
    keep = size.head(n).index
    return df[df["entity_code"].isin(keep)].reset_index(drop=True)
def test_load_alternative_incurred_column_name(tmp_path):
    """Le loader accepte 'IncurredLosses' au lieu de 'IncurLoss'."""
    p = _fake_csv(tmp_path)
    raw = pd.read_csv(p).rename(columns={"IncurLoss_B": "IncurredLosses"})
    raw.to_csv(p, index=False)
    df = load_schedule_p(p)
    assert "incurred" in df.columns
    assert df.columns.is_unique
def infer_valuation_year(df: pd.DataFrame) -> int:
    """Année d'arrêté = dernière année de survenance du fichier.

    Dans un triangle 10x10, la dernière survenance n'a que son lag 1
    observé à l'arrêté : son année calendaire est donc l'année d'arrêté.
    """
    return int(df["accident_year"].max())