# IFRS 17 Reserving Platform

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
source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
pytest
```
