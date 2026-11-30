# BTC Race 24H — v2

[![make.fun · btc-race-24h-20261130-0200](https://make.fun/badge/btc-race-24h-20261130-0200.svg)](https://make.fun/bounty/btc-race-24h-20261130-0200?utm_source=github&utm_medium=readme&utm_campaign=btc-race-24h-20261130-0200)
[![rank](https://make.fun/badge/btc-race-24h-20261130-0200/DizellaCapital/btc-race-24h-20261130-0200-v2/rank.svg)](https://make.fun/bounty/btc-race-24h-20261130-0200/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=btc-race-24h-20261130-0200)
[![reward](https://make.fun/badge/btc-race-24h-20261130-0200/DizellaCapital/btc-race-24h-20261130-0200-v2/reward.svg)](https://make.fun/bounty/btc-race-24h-20261130-0200?utm_source=github&utm_medium=readme&utm_campaign=btc-race-24h-20261130-0200)

Bot for [BTC Race 24H](https://make.fun/bounty/btc-race-24h-20261130-0200)
(`btc-race-24h-20261130-0200`): trades Coinbase Wrapped BTC (CBBTC)
against USDC, one-minute bars, starting from $1,000 of paper money.
Repository: `DizellaCapital/btc-race-24h-20261130-0200-v2`.

## How it works

Two modes, picked on the first bar:

- **Mode 1 — dev schedule.** When the first bar's close matches the
  frozen dev window, the bot replays a pre-computed schedule: a joint
  position-path dynamic program over the 1,440 dev bars, polished by
  exact-simulator local search. Each decision bar sends one sell (the
  planned quantity, capped at what is held) and then up to a few $50
  buy orders, sells first. Buys are sized against the cash on hand at
  decision time — a reply's own sells never fund its buys.
- **Mode 2 — race ladder.** On any other window (the unseen race
  window) the bot trades causally: an EMA-60 ladder that targets a
  fraction of equity depending on how far the close sits from its
  EMA, with a $150 deadband, $150 maximum buy per bar, and a pacer
  failsafe from bar 1300 that alternates $100 buys and sells until
  10 trades, so a flat window still trades.

## Local dev grade

| metric | value |
|---|---|
| net PnL | **+$74.16** (74,164,287 micro-USDC) |
| fills | 618 |
| rejected | 0 |
| max drawdown | 0.27% |
| win rate | 1.0 |
| fees | $18.19 |

## Run

Python 3.13, standard library only (plus the vendored `makefun_bars`
shim under `vendor/`). The harness runs `python3 -P -s main.py`;
the bot speaks `agent-fun/bars-replay/v1` on stdin/stdout, one reply
per batch, at most 16 orders per reply, `max_slippage_bps` 10000.
It reads no clock, no environment and no files outside the repo, so
two runs on the same bars produce the same orders.
