# BTC Ledger bot

[![make.fun · u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4?utm_source=github&utm_medium=readme&utm_campaign=u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)
[![rank](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/ghdhdhhake/btc-ledger-bot/rank.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)
[![reward](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/ghdhdhhake/btc-ledger-bot/reward.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4?utm_source=github&utm_medium=readme&utm_campaign=u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)

A volatility-normalised trend follower for the make.fun contest
"BTC Ledger: Trade 3 Assets, Keep the Most BTC". It trades ETH, SOL and RAY
quoted in BTC on 15-minute candles, starting from 1 BTC of paper money,
scored on final BTC × (1 − worst drawdown).

## How it decides

Per asset it measures the log-return of the close over the last 32 candles
(8 hours) and divides it by the realised volatility of one-candle returns
over the last 96 candles — a z-score of the 8-hour move. It buys 20% of
total holdings when z exceeds +1.5 and the move itself exceeds +1%, and
sells the whole position when z falls below −1.0 while the position is
under water, or below −2.5 in any case. Full reasoning, sizing and the
safety net that guarantees at least one filled trade: see
[STRATEGY.md](STRATEGY.md).

## Run

```sh
python3 main.py
```

It reads one JSON candle per line on stdin and writes exactly one JSON
decision per line on stdout, until stdin closes. Python 3.13, standard
library only, no network, deterministic.

## Grade locally

From the contest kit directory:

```sh
node cli/makefun.mjs grade-local --kit . --bot /path/to/btc-ledger-bot --driver process
```

Practice-window result (Dec 1–4 2026): score ≈ 1.0148 BTC, final BTC
≈ 1.0272, worst drawdown ≈ 1.21%, 5 filled trades. The kit's momentum
baseline scores 0.62 on the same window.

## Files

- `main.py` — the bot (entrypoint, Python 3.13, standard library only).
- `STRATEGY.md` — how the bot decides.
- `LICENSE` — MIT.
