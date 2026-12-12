"""Walk-forward cointegration pairs trading (Johansen / VECM), daily US equities.

Every 63 trading days:
  1. look back 252 days and test every same-sector pair with the Johansen trace test,
  2. keep pairs whose VECM error correction pulls the spread back and whose half-life is sane,
  3. trade the 10 best for the next 63 days on the z-score of the spread.
Nothing from the trading window is used to pick or size a pair.
"""
from __future__ import annotations

import itertools
from dataclasses import dataclass, field

import numpy as np
import pandas as pd
from statsmodels.tsa.vector_ar.vecm import VECM, coint_johansen

START, END = "2015-01-01", "2026-07-01"

SECTORS = {
    "banks": ["JPM", "BAC", "C", "WFC", "GS", "MS", "USB", "PNC"],
    "oil": ["XOM", "CVX", "COP", "EOG", "OXY", "SLB"],
    "semis": ["NVDA", "AMD", "TSM", "ASML", "AVGO", "QCOM"],
    "staples": ["KO", "PEP", "PG", "CL", "KMB", "GIS"],
    "utilities": ["DUK", "SO", "AEP", "D", "XEL", "ED"],
    "payments": ["V", "MA", "AXP", "COF"],
}


def all_tickers() -> list[str]:
    return [t for ts in SECTORS.values() for t in ts]


@dataclass
class Params:
    formation: int = 252
    trading: int = 63
    top_n: int = 10
    max_per_sector: int = 3
    entry_z: float = 2.0
    exit_z: float = 0.5
    stop_z: float = 4.0
    hl_min: float = 2.0
    hl_max: float = 63.0
    target_vol: float = 0.10
    max_scale: float = 2.0
    cost_bps: float = 5.0
    borrow_bps_yr: float = 50.0


@dataclass
class Result:
    returns: pd.Series
    gross: pd.Series
    trades: pd.DataFrame
    pairs: pd.DataFrame
    exposure: pd.Series = field(default=None)


# ---------------------------------------------------------------- selection
def half_life(spread: np.ndarray) -> float:
    """Half-life from the AR(1) fit  ds_t = a + b * s_{t-1}."""
    y = np.diff(spread)
    x = spread[:-1]
    b = np.polyfit(x, y, 1)[0]
    return np.inf if b >= 0 else -np.log(2) / np.log1p(b)


def test_pair(la: np.ndarray, lb: np.ndarray) -> dict | None:
    """Johansen test on two log-price series; returns pair stats or None."""
    X = np.column_stack([la, lb])
    jo = coint_johansen(X, det_order=0, k_ar_diff=1)
    trace, crit95 = jo.lr1[0], jo.cvt[0, 1]
    if trace < crit95:
        return None
    v = np.real(jo.evec[:, 0])  # eigenvectors can come back with a zero imaginary part
    beta = float(-v[1] / v[0])
    if not np.isfinite(beta) or beta <= 0:
        return None
    spread = la - beta * lb
    # VECM error correction: the spread's own adjustment speed must be negative
    vecm = VECM(X, k_ar_diff=1, coint_rank=1, deterministic="ci").fit()
    a = vecm.alpha[:, 0] * vecm.beta[0, 0]  # put alpha on the la - beta*lb scale
    pull = a[0] - beta * a[1]
    if pull >= 0:
        return None
    hl = half_life(spread)
    return {"trace": trace, "crit95": crit95, "beta": beta, "pull": pull, "half_life": hl,
            "mu": spread.mean(), "sd": spread.std(ddof=1)}


def select_pairs(logp: pd.DataFrame, p: Params) -> pd.DataFrame:
    rows = []
    for sector, names in SECTORS.items():
        for a, b in itertools.combinations(names, 2):
            la, lb = logp[a].values, logp[b].values
            if np.isnan(la).any() or np.isnan(lb).any():
                continue
            for x, y, lx, ly in ((a, b, la, lb), (b, a, lb, la)):
                st = test_pair(lx, ly)
                if st and p.hl_min <= st["half_life"] <= p.hl_max:
                    rows.append({"a": x, "b": y, "sector": sector, **st})
                    break  # one orientation per pair is enough
    if not rows:
        return pd.DataFrame()
    cand = pd.DataFrame(rows).sort_values("trace", ascending=False)
    chosen, used, per_sector = [], set(), {}
    for _, r in cand.iterrows():
        if r.a in used or r.b in used or per_sector.get(r.sector, 0) >= p.max_per_sector:
            continue
        chosen.append(r)
        used |= {r.a, r.b}
        per_sector[r.sector] = per_sector.get(r.sector, 0) + 1
        if len(chosen) == p.top_n:
            break
    return pd.DataFrame(chosen).reset_index(drop=True)


# ---------------------------------------------------------------- trading
def desired_positions(z: np.ndarray, p: Params) -> tuple[np.ndarray, list]:
    """Decision at each close: +1 long spread, -1 short spread, 0 flat."""
    n = len(z)
    pos = np.zeros(n)
    state, stopped, events = 0, False, []
    for t in range(n):
        if t >= n - 2:  # flatten so the last trade executes inside the window
            if state != 0:
                events.append((t, "window_end"))
            state = 0
        elif state == 0 and not stopped:
            if z[t] >= p.entry_z and z[t] < p.stop_z:
                state = -1
                events.append((t, "entry"))
            elif z[t] <= -p.entry_z and z[t] > -p.stop_z:
                state = 1
                events.append((t, "entry"))
        elif state != 0:
            if abs(z[t]) >= p.stop_z:
                state, stopped = 0, True
                events.append((t, "stop"))
            elif abs(z[t]) <= p.exit_z:
                state = 0
                events.append((t, "exit"))
        pos[t] = state
    return pos, events


def backtest(prices: pd.DataFrame, p: Params = Params()) -> Result:
    prices = prices[all_tickers()]
    logp = np.log(prices)
    rets = prices.pct_change()
    idx = prices.index
    port = pd.Series(0.0, index=idx)
    gross = pd.Series(0.0, index=idx)
    expo = pd.Series(0.0, index=idx)
    trades, pair_log = [], []
    c, borrow = p.cost_bps / 1e4, p.borrow_bps_yr / 1e4 / 252

    for start in range(p.formation, len(idx) - 2, p.trading):
        f_sl = slice(start - p.formation, start)
        t_idx = idx[start:start + p.trading]
        pairs = select_pairs(logp.iloc[f_sl], p)
        if pairs.empty:
            continue
        for _, pr in pairs.iterrows():
            wa, wb = 1 / (1 + pr.beta), pr.beta / (1 + pr.beta)
            f_ret = (wa * rets[pr.a] - wb * rets[pr.b]).iloc[f_sl].dropna()
            scale = min(p.target_vol / (f_ret.std() * np.sqrt(252)), p.max_scale)
            slot = scale / p.top_n
            spread = logp[pr.a].loc[t_idx] - pr.beta * logp[pr.b].loc[t_idx]
            z = ((spread - pr.mu) / pr.sd).values
            want, events = desired_positions(z, p)
            held = np.r_[0, want[:-1]]           # trade at the next close
            earn = np.r_[0, held[:-1]]           # position held over the next day
            r_pair = (wa * rets[pr.a] - wb * rets[pr.b]).loc[t_idx].values
            pnl = slot * earn * r_pair
            turnover = slot * np.abs(np.diff(np.r_[0, held]))
            short_leg = np.where(earn > 0, wb, np.where(earn < 0, wa, 0.0))
            cost = turnover * c + slot * np.abs(earn) * short_leg * borrow
            port.loc[t_idx] += pnl - cost
            gross.loc[t_idx] += pnl
            expo.loc[t_idx] += slot * np.abs(earn)
            pair_log.append({"formed": idx[start - 1], **pr.to_dict(), "scale": scale})
            # trade records
            open_t = None
            for t, kind in events:
                if kind == "entry":
                    open_t = t
                elif open_t is not None:
                    trades.append({"pair": f"{pr.a}/{pr.b}", "sector": pr.sector,
                                   "entry": t_idx[open_t], "exit": t_idx[min(t + 1, len(t_idx) - 1)],
                                   "side": "long" if want[open_t] > 0 else "short",
                                   "days": t - open_t, "reason": kind,
                                   "pnl": (pnl - cost)[open_t + 1: t + 2].sum()})  # entry cost .. last day held
                    open_t = None
    first = idx[p.formation]
    return Result(port.loc[first:], gross.loc[first:], pd.DataFrame(trades), pd.DataFrame(pair_log),
                  expo.loc[first:])


# ---------------------------------------------------------------- metrics
def stats(r: pd.Series, bench: pd.Series | None = None) -> dict:
    r = r.dropna()
    eq = (1 + r).cumprod()
    yrs = len(r) / 252
    dd = (eq / eq.cummax() - 1).min()
    sharpe = r.mean() / r.std() * np.sqrt(252) if r.std() > 0 else np.nan
    out = {"CAGR": eq.iloc[-1] ** (1 / yrs) - 1, "Vol": r.std() * np.sqrt(252), "Sharpe": sharpe,
           "MaxDD": dd, "t-stat": r.mean() / r.std() * np.sqrt(len(r)) if r.std() > 0 else np.nan}
    if bench is not None:
        b = bench.reindex(r.index).fillna(0)
        out["Beta"] = np.cov(r, b)[0, 1] / b.var()
        out["Corr"] = np.corrcoef(r, b)[0, 1]
    return out


def block_bootstrap_sharpe(r: pd.Series, block: int = 21, n: int = 2000, seed: int = 0) -> np.ndarray:
    rng = np.random.default_rng(seed)
    x = r.dropna().values
    m = len(x)
    k = int(np.ceil(m / block))
    out = np.empty(n)
    for i in range(n):
        starts = rng.integers(0, m - block, k)
        s = np.concatenate([x[j:j + block] for j in starts])[:m]
        out[i] = s.mean() / s.std() * np.sqrt(252)
    return out
