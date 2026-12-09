# Strategy: volatility-normalised trend following on BTC-quoted prices

## The problem in one paragraph

The bot starts with 1 BTC and trades ETH, SOL and RAY quoted in BTC on
15-minute candles, paying 0.3% per trade, every trade at least 20% of total
holdings, fills at the next candle's open. The score is
`final BTC × (1 − worst drawdown)`, so a strategy must do two things at once:
catch the moves that are there, and never give much back. Churn is the
enemy: the kit's own single-candle momentum baseline makes 440 trades on
the practice window, pays the fee 440 times, and scores 0.62. The bot below
makes about 5 trades on the same window and scores about 1.015.

## The signal

For each asset, on every candle the bot computes:

* `ret` — the log-return of the close over the last 32 candles (8 hours).
* `z` — that return divided by the realised volatility of one-candle
  log-returns over the last 96 candles (24 hours), scaled to the same
  8-hour horizon. This is a z-score: how many standard deviations the
  8-hour move is away from flat.

Normalising by realised volatility is the whole point. A fixed return
threshold fires constantly in volatile regimes and never in quiet ones; a
z-score fires only when the move is large *for that asset, right now*.
RAY is roughly 1.5× as volatile as ETH per 15 minutes, so the same
threshold in raw returns would treat the two assets very differently.

## Entry

Buy **20% of total holdings** when, for that asset:

* at least 8 candles of history exist, and
* `z > +1.5`, and
* `ret > +1%` (the move must be real money, not just a large z on tiny
  volatility).

At most one position per asset, so at most 60% of holdings is ever
invested; the rest stays in BTC. No pyramiding: adding to a winner looked
good in uptrends but bled the same amount in flat and down windows, and
the fee on every add is 0.3%.

## Exit

Sell the **whole position** when:

* `z < -1.0` **and** the position is under water (close below the price
  the buy filled at), or
* `z < -2.5` whatever the position is worth (a hard exit for a crash).

The asymmetry is deliberate. A winner is left to run through noise: in an
uptrend the 8-hour z dips below -1.0 on ordinary pullbacks, and selling
there is selling the bottom of the dip and paying 0.3% to do it. A loser
is cut as soon as the trend confirms against it, which is what keeps the
worst drawdown shallow — the practice window's worst drawdown is about
1.2%, against 2.5% for buy-and-hold and 21% for the momentum baseline.

There is no fixed stop-loss and no take-profit beyond the z rules, and no
forced flattening at the end of the window: the closing sale at the latest
close costs the same 0.3% fee as an exit, so exiting early only throws
away the last moves.

## Why this sizing

Every trade is floored at 20% of holdings by the rules, and 20% is what
the bot uses: it is the smallest allowed size, which minimises the fee
drag and the drawdown contribution of any single entry, while three assets
× 20% still puts 60% of holdings to work when all three trend up. Larger
sizes (33% or 50% per asset) scored worse across the board in testing:
they raised the drawdown faster than they raised the final BTC.

## Safety net: the one-trade bar

An entry with no filled trade of its own ranks below every entry that
traded and takes no prize, however good its score. The z-rule is strict
enough that a very quiet window might never fire it, so if no trade has
filled by the halfway step (step 144 of 288) the bot buys 20% of the asset
with the strongest trend at that point (any asset after an 8-step grace
period). In every tested window the normal rule fires long before this,
so the net costs nothing in practice; it only insures the prize
eligibility. On the practice window itself the bot buys RAY on day 2,
sells it on a trend break, then re-enters all three assets late on day 3
— 5 filled trades in total, and the safety net never fires.

## Bookkeeping

The bot tracks its own book from the lines it has seen, with exact
integer prices (no floats touch a price until the log is taken for the
signal):

* a pending order fills at the open of the asset's next candle, so when
  the next line for that asset arrives exactly one step (15 minutes)
  later the order is treated as filled and the position's entry price is
  that candle's open; when the next line arrives later, the asset had no
  candle at the next step and the order is treated as rejected;
* a sell of 100% always closes the whole position, whatever it has shrunk
  to;
* the bot never needs to know its BTC balance: 20% entries can never
  over-commit it (at most three concurrent 20% buys), so no buy is ever
  rejected for insufficient funds.

## Determinism and robustness

No randomness, no clock, no network, no state beyond the lines read: two
runs on the same candles give identical decisions. A line that cannot be
parsed, and any unexpected error while deciding, is answered with a hold
rather than crashing — exiting before the last line is answered fails the
run outright. Nothing is written to stderr.

## How it was chosen

The parameters were tuned on the kit's practice window (Dec 1–4 2026)
and checked against synthetic windows built from it: the window reversed
(a −9% downtrend), block-bootstrapped copies with the drift negated
(downtrends), with the drift removed (flat markets), and with returns
scaled ×2 (a ±18% rally and crash). The chosen configuration was the
best on average across all 14 scenarios (about 0.994) with the best
worst case (about 0.95), and it trades in every scenario. Buy-and-hold
scores higher in a pure uptrend (about 1.06) but collapses in a downtrend
(about 0.83–0.92); this bot gives up some upside to survive the other
regimes.
