# IFRS 17 Non-Life Reserving Platform

A Python platform that takes **claims triangles** through to **IFRS 17 liability for incurred claims (LIC)** for a multi-entity, multi-currency non-life group. It replaces a typical Excel workflow with a tested, reproducible pipeline: data extraction, automated controls, reserving, discounting and risk adjustment, currency consolidation, reserve movement analysis, an Excel report and a dashboard.

> **Data status.** Claims data are real (CAS Loss Reserving Database, NAIC Schedule P). Entity currencies, FX rates and yield curves are **simulated** to demonstrate multi-currency consolidation. Every output that depends on them says so. See [Real vs simulated](#real-vs-simulated).

## What it does

| Stage | What it produces |
|---|---|
| Extraction | Loads Schedule P long-format data, selects the largest entities, builds cumulative paid and incurred triangles |
| Controls | Blocking errors vs warnings on triangle quality, link-ratio outlier detection (modified z-score, MAD), consistency checks on results |
| Reserving | Chain-Ladder, Bornhuetter-Ferguson (Cape Cod prior by default), Mack standard error |
| Backtest | Every estimate compared with the payments actually observed afterwards |
| IFRS 17 | Discounted best estimate (BEL) and risk adjustment (RA) at a chosen confidence level, giving the LIC; sensitivity of the RA to its assumptions |
| Consolidation | Conversion to the group currency, FX sensitivity, FX effect in the movement analysis |
| Movement | Opening reserve to closing reserve: expected payments, experience, assumptions, new accident year, FX |
| Reconciliation | Independent Excel workbook with live formulas, compared with the Python result |
| Reporting | English Excel report (6 sheets) and Streamlit dashboard |

## Results (valuation 2007, 10 entities, amounts in thousands)

Group, in EUR thousands (simulated FX and curves):

| Item | Amount |
|---|---:|
| Undiscounted reserve (Chain-Ladder, paid) | 13,581,783 |
| Best estimate liability (BEL) | 12,927,279 |
| Risk adjustment (RA) | 193,898 |
| **LIC** | **13,121,177** |

Reserve movement (group, EUR thousands): opening 14,315,603, expected payments −6,880,949, experience −40,383, assumptions +150,764, new accident year +7,230,268, FX effect −1,193,520, closing 13,581,783. The roll-forward closes exactly and agrees with the LIC reserve.

### Backtest against the real outcome

The dataset contains later development, so each method can be tested against what was actually paid.

| Method | Mean absolute reserve error |
|---|---:|
| Chain-Ladder, all years | 9.1% |
| **Chain-Ladder, 5-year window (default)** | **6.1%** |
| Bornhuetter-Ferguson, prior from oldest years | 18.5% |
| **Bornhuetter-Ferguson, Cape Cod prior (default)** | **8.3%** |

**Chain-Ladder window.** The 5-year window improves the mean error (9.1% to 6.1%) but is not uniformly better: for the dominant entity 1767 the all-years factors are closer to the actual outcome (error −2.5% instead of −5.1%), and Mack's standard error is twice as wide with all years (z = +1.0 instead of +4.3). The window was chosen after diagnosing a change in settlement pace after 2002. The trade-off is documented rather than hidden.

**Bornhuetter-Ferguson prior.** With the prior taken from the oldest accident years, Bornhuetter-Ferguson was clearly worse (18.5%) because the prior loss ratios are unstable across entities: entity 33499 had a prior of 1.17, an implausible loss ratio above 100%, and an error of +93%. The Cape Cod prior, which uses all years and the premium volume, brings that prior to 0.7 and the error to +18%, and was kept as the default after this backtest. Chain-Ladder (6.1%) remains slightly better than Bornhuetter-Ferguson (8.3%) on average.

### Risk adjustment sensitivity

The baseline RA (1.5% of BEL) rests on Mack's coefficient of variation, which the backtest shows to be too narrow. The table replays the RA with more prudent uncertainty assumptions. These scenarios are **illustrative, not calibrated**: they show how sensitive the RA is, not what its correct value is.

| Scenario | RA (EUR k) | RA % of BEL | LIC vs base |
|---|---:|---:|---:|
| Baseline (Mack CV, 75%) | 193,898 | 1.5% | — |
| CV floor 5% | 432,017 | 3.3% | +1.8% |
| CV floor 8% | 675,577 | 5.2% | +3.7% |
| Model error +5 points (in quadrature) | 478,778 | 3.7% | +2.2% |
| Mack CV, 85% confidence | 303,033 | 2.3% | +0.8% |
| Model error +5 points, 85% confidence | 755,689 | 5.8% | +4.3% |

The RA moves by a factor of 1.6 to 3.9, but the LIC by only 0.8% to 4.3%, because the RA is small relative to the BEL. About 85% of the increase comes from the largest entity (1767), whose RA goes from 70,446 to 272,846 with a 5% CV floor. For that entity, the observed shortfall of the Chain-Ladder reserve is about 471,000 EUR k at the simulated rates, which the baseline RA would not have covered and the 8% floor roughly would. This is a single observation and not a calibration.

## Dashboard

An interactive Streamlit dashboard lets you explore the results by entity: group overview, entity detail, triangle, backtest and controls.

```powershell
streamlit run dashboard/app.py
```

![Group overview tab of the Streamlit dashboard](docs/images/dashboard_group_overview.png)

*Group overview: undiscounted reserve, BEL, risk adjustment and LIC in EUR k, LIC by entity (entity 1767 = 63.6% of group LIC, a concentration risk) and the reserve movement roll-forward, which reconciles to the closing LIC. Claims data are real (CAS Schedule P); entity currencies, FX rates and yield curves are simulated for illustration.*

## Known limitations

These are documented deliberately, because a model that hides its weaknesses cannot be trusted.

1. **Mack standard error is too narrow.** Only 3 of 10 entities have the actual reserve within one standard error (about 7 would be expected) and 8 of 10 within 1.96 standard errors (about 9 to 10 expected). The two misses are entity 1767 (z = +4.3) and entity 2003 (z = −2.8). The risk adjustment is therefore probably understated.
2. **The baseline RA is low: 1.5% of BEL** at group level, against roughly 3–8% usually observed in non-life. It is a simple sum across entities, with no diversification and no allowance for model error. The sensitivity analysis above shows it moves to 3.3–5.8% of BEL under more prudent assumptions. At entity level the picture is uneven: the RA is 0.9% of BEL for entity 1767 but about 16% for the small entity 33499 (CV of 28%).
3. **Concentration.** Entity 1767 is 63.6% of group LIC. Its actual outcome lies 4.3 standard errors from the Mack estimate with the 5-year window (+1.0 with all years).
4. **The Mack window version is an adaptation.** The standard version is validated against the published RAA triangle. The version restricted to the last 5 diagonals is not validated, and estimating the variance on fewer observations probably contributes to the narrow standard errors.
5. **Opening triangle artifact.** The opening position is rebuilt by removing the last diagonal, so it has one development lag fewer than a true prior-year triangle. This inflates the "assumptions" line of the movement analysis.
6. **FX effect is purely a function of simulated rates.**
7. **Scope.** One valuation date, 10 entities, one line of business (private passenger auto), paid data only, tail factor fixed at 1.0.
8. **Control messages** are currently written in French (planned: English).

## Real vs simulated

| Item | Status |
|---|---|
| Claims, premiums, incurred, paid | **Real** (CAS Schedule P, private passenger auto) |
| Choice of the 10 entities | Real selection (size criterion) |
| Entity currencies (USD / EUR / GBP) | **Simulated** (source data is USD only) |
| FX rates (opening, average, closing) | **Simulated** |
| Yield curves (USD, EUR, GBP) | **Simulated** |
| Payment timing (mid-year), RA confidence level (75%) | Assumptions |
| Bornhuetter-Ferguson prior | Method choice (Cape Cod), selected on the backtest |
| RA sensitivity scenarios (CV floors, model error) | Illustrative assumptions, not calibrated |

## Methods in brief

- **Chain-Ladder**: volume-weighted development factors over a configurable window, floor of 1.0 on factors, tail factor as parameter. The floor was added after factors below 1 estimated on a single observation produced negative reserves.
- **Bornhuetter-Ferguson**: prior loss ratio by the Cape Cod method (default) or from the oldest accident years, selected through `prior_method` in the configuration. The factor window is shared with Chain-Ladder.
- **Mack**: process and parameter variance of the reserve, validated on the RAA triangle.
- **BEL**: future paid cash flows from the Chain-Ladder pattern, mid-year timing, discounted on an interpolated spot curve.
- **RA**: log-normal distribution matched to the reserve mean and Mack CV, taken at the chosen confidence level above the mean, then discounted. The sensitivity analysis varies the CV (floor, model-error margin added in quadrature) and the confidence level.
- **Currency conversion**: amounts converted at the closing rate. In the movement analysis, opening at the opening rate, flows at the average rate, closing at the closing rate, and the difference shown as the FX effect. The group currency rate must be 1.0 (validated).
- **Excel reconciliation**: an independent workbook with live Excel formulas is generated for one entity, calculated by Excel or LibreOffice, then compared with the Python result. Entity 33499 reconciles with zero difference.

## Project structure

```
config/settings.yaml            all parameters (method, window, prior, curves, FX, currencies)
src/ifrs17_platform/
  extraction/                   loading and triangle building
  controls/                     quality checks, outliers, Excel reconciliation
  reserving/                    Chain-Ladder, Bornhuetter-Ferguson, Mack, movement
  ifrs17/                       discounting, BEL, risk adjustment, LIC, RA sensitivity
  consolidation/                currency conversion, group reporting, FX sensitivity
  reporting/                    Excel report
dashboard/app.py                Streamlit dashboard
docs/images/                    dashboard screenshot
tests/                          68 automated tests
main.py, run_ifrs17.py, run_group.py, run_movement.py, run_report.py,
run_ra_sensitivity.py, run_reconciliation.py
```

## Getting started

Requires Python 3.11 or later (developed and tested with Python 3.15.2).

```powershell
git clone https://github.com/Amadou-SOULEY/ifrs17-reserving-platform.git
cd ifrs17-reserving-platform
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
pip install streamlit plotly
```

Download `ppauto_pos.csv` (CAS Loss Reserving Database, Schedule P, private passenger auto) and place it in `data/raw/`. Then run the pipeline in this order:

```powershell
python main.py                # triangles, controls, Chain-Ladder, BF, Mack, backtest
python run_ifrs17.py          # BEL, RA, LIC per entity
python run_group.py           # conversion to group currency and consolidation
python run_movement.py        # reserve movement analysis
python run_ra_sensitivity.py  # RA sensitivity table
python run_report.py          # reports/excel/ifrs17_report_2007.xlsx
streamlit run dashboard/app.py
```

Excel reconciliation (needs Excel or LibreOffice to calculate the workbook):

```powershell
python run_reconciliation.py build 33499
python run_reconciliation.py check 33499
```

Run the tests:

```powershell
python -m pytest -q
```

Expected: 68 passed, 3 skipped (the 3 skipped tests need LibreOffice).

## Design principles

- **Controls before calculation.** A blocking error excludes an entity instead of producing a number nobody should trust.
- **Every result is checked.** Roll-forwards must close, the LIC reserve must equal the movement closing, the sensitivity baseline must reproduce the main RA, and the report refuses to build if inputs disagree.
- **Independent verification.** Chain-Ladder is reproduced in Excel formulas and compared cell by cell.
- **Honest labelling.** Simulated inputs and known weaknesses are written in the report, the dashboard and this README.

## Possible extensions

English control messages, several valuation dates, other lines of business, incurred-based methods, diversification between entities, calibration of the RA on a larger backtest, and a proper prior-year triangle for the movement analysis.