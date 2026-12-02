"""Crée l'arborescence complète du projet (à exécuter une seule fois)."""
from pathlib import Path

PKG = "src/ifrs17_platform"

# --- 1. Dossiers de données, rapports et documentation (avec .gitkeep : Git ignore les dossiers vides)
KEEP_DIRS = ["data/raw", "data/processed", "reports/excel", "docs", "notebooks"]

# --- 2. Fichiers Python vides, à remplir au fil des étapes
EMPTY_FILES = [
    # extraction
    f"{PKG}/__init__.py",
    f"{PKG}/extraction/__init__.py",
    f"{PKG}/extraction/loader.py",
    f"{PKG}/extraction/market_data.py",
    # contrôles
    f"{PKG}/controls/__init__.py",
    f"{PKG}/controls/quality_checks.py",
    f"{PKG}/controls/anomalies.py",
    f"{PKG}/controls/excel_reconciliation.py",
    # reserving
    f"{PKG}/reserving/__init__.py",
    f"{PKG}/reserving/triangle.py",
    f"{PKG}/reserving/chain_ladder.py",
    f"{PKG}/reserving/bornhuetter_ferguson.py",
    f"{PKG}/reserving/mack.py",
    f"{PKG}/reserving/reserve_movement.py",
    # IFRS 17
    f"{PKG}/ifrs17/__init__.py",
    f"{PKG}/ifrs17/discounting.py",
    f"{PKG}/ifrs17/bel.py",
    f"{PKG}/ifrs17/risk_adjustment.py",
    f"{PKG}/ifrs17/lic.py",
    # consolidation
    f"{PKG}/consolidation/__init__.py",
    f"{PKG}/consolidation/currency_conversion.py",
    f"{PKG}/consolidation/group_reporting.py",
    # reporting
    f"{PKG}/reporting/__init__.py",
    f"{PKG}/reporting/excel_report.py",
    # utilitaires
    f"{PKG}/utils/__init__.py",
    f"{PKG}/utils/logger.py",
    f"{PKG}/utils/helpers.py",
    # tests
    "tests/test_loader.py",
    "tests/test_chain_ladder.py",
    "tests/test_mack.py",
    "tests/test_ifrs17.py",
    "tests/test_fx.py",
    "tests/test_controls.py",
    # points d'entrée
    "main.py",
    "explore.py",
    "dashboard/app.py",
]

# --- 3. Fichiers avec contenu
FILES_WITH_CONTENT = {
    "pyproject.toml": '''[build-system]
requires = ["setuptools>=68"]
build-backend = "setuptools.build_meta"

[project]
name = "ifrs17-reserving-platform"
version = "0.1.0"
description = "Non-life reserving and IFRS 17 pipeline (Excel to Python migration)"
requires-python = ">=3.10"
dependencies = ["numpy", "pandas", "pyyaml", "scipy", "openpyxl", "matplotlib", "streamlit"]

[project.optional-dependencies]
dev = ["pytest"]

[tool.setuptools.packages.find]
where = ["src"]

[tool.pytest.ini_options]
testpaths = ["tests"]
''',
    "config/settings.yaml": '''data:
  raw_file: "data/raw/ppauto_pos.csv"   # fichier source CAS Schedule P
  valuation_year: 1997                   # date d'arrêté
  n_entities: 10                         # nombre d'entités conservées
  min_premium: 5000                      # prime nette minimale (milliers USD)
''',
    ".gitignore": '''.venv/
__pycache__/
*.pyc
.pytest_cache/
*.egg-info/
.ipynb_checkpoints/
data/raw/*
data/processed/*
reports/excel/*
!**/.gitkeep
''',
    "README.md": '''# IFRS 17 Reserving Platform

Non-life reserving pipeline (Chain-Ladder, Bornhuetter-Ferguson, Mack) with an
IFRS 17 layer (discounting, risk adjustment, LIC), multi-entity / multi-currency
consolidation and automated controls. Migration of an Excel workflow to Python.

## Data
CAS Loss Reserving Database (Schedule P, Meyers & Shi). Download the
`ppauto_pos.csv` file from casact.org and place it in `data/raw/`.
FX rates and yield curves are **simulated** (see `docs/`).

## Setup
```bash
python -m venv .venv
source .venv/bin/activate      # Windows: .venv\\Scripts\\activate
pip install -e ".[dev]"
pytest
```
''',
}


def main() -> None:
    root = Path.cwd()
    for d in KEEP_DIRS:
        (root / d).mkdir(parents=True, exist_ok=True)
        (root / d / ".gitkeep").touch()
    for f in EMPTY_FILES:
        p = root / f
        p.parent.mkdir(parents=True, exist_ok=True)
        if not p.exists():          # n'écrase jamais un fichier existant
            p.touch()
    for f, content in FILES_WITH_CONTENT.items():
        p = root / f
        p.parent.mkdir(parents=True, exist_ok=True)
        if not p.exists():
            p.write_text(content, encoding="utf-8")
    print("Arborescence créée dans", root)


if __name__ == "__main__":
    main()