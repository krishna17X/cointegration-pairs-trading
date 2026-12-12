"""Download daily adjusted closes for the fixed universe into data/prices.csv."""
from pathlib import Path

import yfinance as yf

from statarb import START, END, all_tickers

if __name__ == "__main__":
    tickers = all_tickers() + ["SPY"]
    px = yf.download(tickers, start=START, end=END, auto_adjust=True, progress=False)["Close"]
    Path("data").mkdir(exist_ok=True)
    px.to_csv("data/prices.csv")
    print(px.shape, px.index.min().date(), px.index.max().date())
    print("missing:", px.isna().sum()[px.isna().sum() > 0].to_dict())
