# Pre-registered rules

Written before the first backtest of this version. The headline result is the
single run with these settings; every other setting is reported in the
sensitivity grid, never swapped in as the headline.

| Rule | Setting |
|---|---|
| Universe | 36 US large caps in 6 sectors (banks, oil, semis, staples, utilities, payments/tech), fixed up front |
| Sample | 2015-01-01 to 2026-06-30, daily adjusted closes |
| Pairs tested | every pair inside the same sector only |
| Formation window | 252 trading days |
| Trading window | next 63 trading days; all positions closed at its end |
| Cointegration test | Johansen trace test on log prices (constant, 1 lag), rank >= 1 at 95% |
| Hedge ratio | from the Johansen cointegrating vector; must be positive |
| Mean reversion check | VECM error-correction terms must pull the spread back (alpha signs) |
| Half-life | 2 to 63 days (AR(1) fit on the formation spread) |
| Pairs traded | top 10 by trace statistic, at most 3 per sector, no stock in two pairs |
| Signal | z-score of the spread using formation-window mean and st. dev. |
| Entry / exit / stop | enter at abs(z) >= 2.0, exit at abs(z) <= 0.5, stop at abs(z) >= 4.0 (no re-entry for that pair in the window) |
| Execution | signal at close t, trade at close t+1 |
| Sizing | each pair a 1/10 slot, scaled to 10% annual vol using formation-window volatility, capped at 2x |
| Costs | 5 bps per dollar traded, plus 50 bps a year borrow on the short leg |
