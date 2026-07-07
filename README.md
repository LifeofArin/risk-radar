# Risk Radar

When the economy starts to turn, two groups notice early: the bond market, which reprices risk in real time, and corporate management, which starts writing about it in SEC filings. These two signals do not always move together. Sometimes the market sounds the alarm first. Sometimes management starts hedging their language in filings months before the instruments catch up. Risk Radar puts both signals on one screen, measures which one speaks first, and asks in real time: are the instruments and the boardroom telling the same story?

## How it works

The macro lens pulls five FRED series (yield curve, high-yield spread, jobless claims, CPI, NBER recession flag) and compresses them into a 0-to-100 stress composite using expanding-window z-scores with publication lags applied to each series. The disclosure lens queries SEC EDGAR full-text search for six risk themes across all 10-K and 10-Q filings since 2005, normalized as a share of filing volume each quarter to remove the filing growth trend. A walk-forward logistic regression tests whether adding disclosure shares to the macro features changes next-quarter stress prediction. The macro-only model reached AUC 0.70. Adding disclosure shares produced AUC 0.63, and the macro data alone carries the predictive signal, so the filing language does not add to it at this sample size. The one distinguishable lead/lag result is CPI changes leading inflation filing language by approximately one quarter (correlation 0.19). The recession versus yield curve relationship did not survive detrending.

## Methodology notes

Three design choices matter. First, no future information enters any feature: every z-score and percentile is computed on an expanding window from the start of the sample to the current quarter only. CPI and jobless claims are lagged one full quarter. USREC is lagged six quarters to approximate the NBER announcement delay. Second, cross-correlations are computed on first-differenced series to avoid spurious correlation between trending levels. Third, the EDGAR cap at 10,000 results per query is detected via the relation field and resolved by splitting high-volume queries into monthly sub-windows, so every count in the dataset is exact.

## What it shows

| Region | Source | Question |
|--------|--------|----------|
| Verdict strip | FRED macro inputs | How stressed are markets right now? |
| Lens 1 | FRED | What do rates, credit, labor, and prices say over time? |
| Lens 2 | SEC EDGAR | What risk words show up in 10-K and 10-Q filings? |
| Top anxieties | EDGAR | Which phrases are heating up fastest? |
| Crossover | Both | Does filing language lead or lag the macro data? |
| Research validation | Both | Does the stress-language gap predict forward macro moves? (event study, not a strategy) |

## Quick start

```bash
python -m venv .venv
.venv\Scripts\activate        # Windows
pip install -r requirements.txt
streamlit run app.py
```

Or double-click `run.bat` on Windows.

Open `http://localhost:8501`.

## Refresh data

First pull can take 30+ minutes for EDGAR. After that, everything runs from cache.

```bash
python scripts/refresh_data.py
```

To refresh only FRED after a config series change:

```bash
python data_fred.py
python -c "from features import build_features; build_features(force_refresh=True)"
```

## Project layout

```
.
├── app.py              Streamlit dashboard
├── charts.py           Plotly figures
├── styles.py           CSS and color helpers
├── config.py           Series, themes, tokens (single source of truth)
├── data_fred.py        FRED loader
├── data_edgar.py       EDGAR loader
├── features.py         Stress score and disclosure share
├── store.py            DuckDB SQL layer (feature table join)
├── model.py            Next-quarter stress direction model
├── api.py              Scoring API handler
├── leadlag.py          Cross correlation
├── validation.py       Gap event study (out-of-sample research)
├── interactions.py     Session state helpers for jumps and focus
├── insights.py         Plain-English narratives
├── scripts/
│   └── refresh_data.py One-command data refresh
├── tests/
│   └── test_core.py    Correctness tests
└── data/raw/           Cached parquet files
```

## Design rules baked in

- **No lookahead.** Expanding-window winsorize and z scores only, no full-sample fit. CPI and jobless claims are lagged one full quarter, which is more conservative than their real publication schedule of roughly two to four weeks, so no future data enters the features. The NBER recession flag (USREC) is shown only as an ex-post, revised backdrop and never feeds the score.
- **Shares, not raw counts.** EDGAR hits are unique filings (or document counts for structural boilerplate phrases) divided by the SEC quarterly form index denominator (true 10-K and 10-Q counts).
- **Reproducible.** Fixed theme list in config. Cached pulls. No runtime discovery.
- **Honest scope.** Measurement tool, not a trading strategy.

## Research validation

The dashboard includes an optional event study on the stress-language gap. It asks whether wide positive gaps predict forward credit spread or yield curve moves over the next four quarters. Outcomes are fixed in `config.py`. Run it from the app expander or from the command line:

```bash
python validation.py
```

## Theme model

Six **core themes** stay pinned in charts and crossover analysis. A larger **watchlist** is ranked by 4-quarter share change for the anxieties panel. All phrases live in `config.py`.

## SQL layer

The feature table the model reads is built by a DuckDB SQL query in `store.py`, not a pandas merge. DuckDB reads the cached parquet files directly and does the quarterly join and the theme pivot in SQL. `query_store(sql)` runs arbitrary SQL against two views (`macro` and `disclosure`), and `top_anxiety_changes()` uses a `LAG` window function for the quarter-over-quarter share change.

## Model

`model.py` asks one question: does filing language add predictive power over the macro data alone? It trains a logistic regression to predict whether macro stress rises next quarter, once on macro features only and once with disclosure shares added, and compares walk-forward AUC. Guards against leakage: `TimeSeriesSplit` (training always precedes test), the scaler is fit inside each fold, and the target uses `shift(-1)` with the final unlabeled quarter dropped. Run it:

```bash
python model.py
```

The measured result on this data is that disclosure shares do not improve, and slightly reduce, next-quarter stress-direction prediction (macro-only AUC near 0.70). The honest read is that the macro data alone carries the predictive signal at this sample size. The dashboard shows both AUCs, the difference, and the top model weights.

## Scaling

All intermediate data is stored as parquet, and the DuckDB query layer joins without loading full files into memory, so the pipeline scales to longer date ranges or more themes without code changes. The dataset here is small (about 100 quarters), so Spark, Dask, and Polars would add setup with no runtime benefit. DuckDB is the honest scaling answer and is used in production on far larger data.

## Scoring API

`api.py` exposes `handler(payload)`, which returns the current stress score, the modeled probability that stress rises next quarter, the regime label, and the top model factor. Omitted payload fields default to the latest quarter. Deploy it as a Zerve API block. Local check:

```bash
python api.py
python model.py score '{"icsa_z": 1.5, "recession_share": 40}'
```

Once deployed on Zerve, call it like this (swap in your endpoint):

```bash
curl -X POST https://YOUR-ZERVE-ENDPOINT \
  -H "Content-Type: application/json" \
  -d '{"icsa_z": 1.5, "recession_share": 40}'
```

## Data sources

- [FRED](https://fred.stlouisfed.org/) CSV downloads, no API key
- [SEC EDGAR](https://efts.sec.gov/LATEST/search-index) full text search, User-Agent required

## Tests

```bash
pip install pytest
pytest tests/ -q
```

## Credit spread note

The stress score uses `BAA10Y` (Moody's Baa less 10-year Treasury) for a long credit spread history. ICE BofA HY OAS on FRED only goes back to 2023 on the public CSV endpoint.
