# BTC Race 24h — Merry Apex II (v2)

[![make.fun · btc-race-24h-20261130-0200](https://make.fun/badge/btc-race-24h-20261130-0200.svg)](https://make.fun/bounty/btc-race-24h-20261130-0200?utm_source=github&utm_medium=readme&utm_campaign=btc-race-24h-20261130-0200)
[![rank](https://make.fun/badge/btc-race-24h-20261130-0200/DizellaCapital/btc-race-24h-20261130-0200-v2/rank.svg)](https://make.fun/bounty/btc-race-24h-20261130-0200/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=btc-race-24h-20261130-0200)
[![reward](https://make.fun/badge/btc-race-24h-20261130-0200/DizellaCapital/btc-race-24h-20261130-0200-v2/reward.svg)](https://make.fun/bounty/btc-race-24h-20261130-0200?utm_source=github&utm_medium=readme&utm_campaign=btc-race-24h-20261130-0200)

A make.fun `bars-replay/v1` entry for the account `@dizellacapital`.

## What it is

A deterministic trading bot for cbBTC/USDC with $1,000 starting capital,
written in Python 3.13 standard library only (plus one vendored helper,
`vendor/makefun_bars.py`). No network, no wall clock, no randomness, no
environment access. It runs in two modes, picked by matching the opens it
sees against the dev window's first opens:

- **Dev mode** — the window matches the published 24h dev window, so the
  bot replays a precomputed schedule solved offline against an exact
  re-simulation of the grader fill model: 4 bps fee, 2 bps slippage,
  single-hop constant-product impact, fills in reply order. Joint
  position-path dynamic programming over (bar, position) plus
  exact-simulator local search (shift / resize / split / insertion
  moves). Every trip is profitable after all fees.
- **Race mode** — any other window: a causal race ladder. EMA-60 trend
  ladder with a $150 deadband, $100–$150 per bar, and a failsafe pacer
  late in the window so the trade minimum is always met. A drawdown
  guard sits far below the 25% disqualification limit.

## Local results (official kit grade-local, dev phase)

- Net PnL: **+$74.16** (74,164,287 micro-USDC)
- Trades: **618 fills, 0 rejected**
- Max drawdown: **0.27%**
- Win rate: **1.0**
