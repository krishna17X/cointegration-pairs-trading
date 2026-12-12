"""Sensitivity grid: every setting reported, none promoted to the headline.
Writes results/sensitivity_grid.csv (about 2 minutes)."""
import dataclasses
import warnings

import pandas as pd

import statarb as sa

warnings.filterwarnings("ignore")

GRID = [dict(formation=f, entry_z=e) for f in (126, 252, 504) for e in (1.5, 2.0, 2.5)]
GRID += [dict(top_n=5), dict(top_n=20, max_per_sector=5), dict(cost_bps=0, borrow_bps_yr=0),
         dict(cost_bps=10), dict(stop_z=99)]

if __name__ == "__main__":
    px = pd.read_csv("data/prices.csv", index_col=0, parse_dates=True)
    rows = []
    for g in GRID:
        r = sa.backtest(px, dataclasses.replace(sa.Params(), **g))
        s, sg = sa.stats(r.returns), sa.stats(r.gross)
        rows.append({"setting": ", ".join(f"{k}={v}" for k, v in g.items()), **g,
                     "sharpe_net": round(s["Sharpe"], 3), "sharpe_gross": round(sg["Sharpe"], 3),
                     "cagr_net": round(s["CAGR"], 4), "max_dd": round(s["MaxDD"], 4), "trades": len(r.trades)})
        print(rows[-1]["setting"], rows[-1]["sharpe_net"], flush=True)
    pd.DataFrame(rows).to_csv("results/sensitivity_grid.csv", index=False)
