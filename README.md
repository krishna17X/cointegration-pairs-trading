# Cointegration pairs trading on US large caps: a walk-forward test

I wanted to know whether classic cointegration pairs trading still makes money on liquid US stocks once it is tested properly: walk-forward, with costs, and with the rules fixed before looking at the result.

It doesn't. After costs the Sharpe ratio is about zero, and I can show why.

![Equity and drawdown](figures/01_equity_drawdown.png)

## Background

My first attempts (June to July 2026) traded one VECM spread across a basket of semiconductor stocks. With a walk-forward refit and realistic costs, the best of them lost 83% (max drawdown 89%). Three problems stood out:

- every stock depended on one basket-wide cointegrating vector;
- positions were not sized by risk;
- nothing checked whether a relationship was still holding.

This repo is the rebuilt version: pairs instead of one basket, volatility-scaled sizing, and an explicit mean-reversion check before any pair is traded.

## Method

Every 63 trading days, from January 2016 to June 2026:

1. **Test** every same-sector pair (94 pairs, 36 stocks, 6 sectors) on the past 252 days with the Johansen trace test on log prices.
2. **Filter**: the hedge ratio must be positive, the VECM error-correction terms must pull the spread back toward equilibrium, and the half-life must be 2 to 63 days.
3. **Select** the 10 pairs with the largest trace statistic, at most 3 per sector, with no stock in two pairs.
4. **Trade** the next 63 days on the spread's z-score, using formation-window mean and standard deviation:
   - enter at |z| ≥ 2, exit at |z| ≤ 0.5, stop at |z| ≥ 4;
   - signal at the close, trade at the next close.
5. **Size** each pair to 10% annual volatility (from formation data only), within a 1/10 slot.
6. **Charge** 5 bps per dollar traded and 50 bps a year borrow on the short leg.

The full rule list is in [`PREREGISTRATION.md`](PREREGISTRATION.md). It was written before the first run, and the headline below is that single run.

## Checks before trusting any number

| Check | Result |
|---|---|
| Independent random walks (no edge exists) | gross Sharpe −0.44, t = −1.4: no hidden look-ahead profit |
| A planted cointegrated pair | found, 39 trades, 79% win rate |

## Results (Jan 2016 to Jun 2026)

| | Net | Before costs | SPY |
|---|---|---|---|
| Sharpe | −0.24 | −0.05 | 0.88 |
| 90% block-bootstrap interval | −0.71 to 0.22 | | |
| CAGR | −0.3% | −0.1% | 15.1% |
| Max drawdown | −4.7% | −4.2% | −33.7% |
| Beta to SPY | 0.00 | | |

- **Trades:** 204, with a 47.5% win rate and a median hold of 16 days.
- **How they ended:** only a third reached the exit band. The rest hit the stop (69) or the end of the window (68).
- **Risk:** the portfolio is market-neutral and its losses are small, so risk control works. There is simply no return.

## Why: cointegration does not persist

![Persistence](figures/03_cointegration_persistence.png)

I reran the Johansen test on the 126 days after each selection. Selected pairs were still cointegrated **14%** of the time; same-sector pairs in general, **15%**. Passing the test in the past year predicts nothing about the next six months.

The multiple-testing arithmetic points the same way. With 94 tests a quarter at the 5% level, about 4.7 pairs pass by chance, and the strategy trades 5.2 a quarter on average. Most selections are probably false discoveries.

## Sensitivity

![Sensitivity](figures/04_sensitivity.png)

All 14 settings are in [`results/sensitivity_grid.csv`](results/sensitivity_grid.csv). The best net Sharpe is 0.04 (504-day formation, entry at |z| ≥ 1.5), and 12 of 14 settings are negative. None of them is promoted to the headline.

## What I'd try next

- Correct for multiple testing (Benjamini–Hochberg across the 94 tests) instead of a flat 5% cut-off.
- Require cointegration in several past windows, not one.
- Use pairs with an economic link (dual listings, index vs ETF) rather than "same sector".

## Limitations

- **Survivorship bias:** the universe is today's large caps, chosen with hindsight. That should flatter the strategy, which makes the flat result more telling.
- **Simplified execution:** pair weights are rebalanced daily at the closing price, and costs are flat rather than size-dependent.
- **Low exposure:** average gross exposure is 16% because few pairs pass the filters, so returns are small in both directions.

## Run it

```bash
pip install -r requirements.txt
python get_data.py          # daily prices from Yahoo Finance -> data/prices.csv
python run_grid.py          # sensitivity grid -> results/ (about 2 minutes)
jupyter notebook research.ipynb
```

`statarb.py` holds the selection, backtest and metrics; `research.ipynb` holds the checks, results and figures.
