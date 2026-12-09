#!/usr/bin/env python3
"""BTC Ledger bot: volatility-normalised trend follower.

Reads one BTC-quoted 15-minute candle per line on stdin -- one line per asset
(ETH, SOL, RAY, in that order) per 15-minute step -- and answers each line with
exactly one JSON decision on stdout:

    {"action":"hold"}  |  {"action":"buy","pct":N}  |  {"action":"sell","pct":N}

Prices arrive as decimal integer strings in pBTC (10^-12 BTC) per whole unit.
The bot keeps its own book: for every asset it remembers the closes it has
seen, whether it holds a position, the order it is waiting on, and the price
that order filled at.  An order decided on one line fills at the open of the
asset's next candle, so when the next line for that asset arrives exactly one
step later the order is treated as filled; when the next line arrives later
the asset had no candle at the next step and the order is treated as rejected.

Strategy, per asset (see STRATEGY.md for the full reasoning):

  * Trend signal: the log-return of the close over the last 32 candles
    (8 hours), divided by the realised volatility of one-candle log-returns
    over the last 96 candles (24 hours), scaled to the same 32-candle
    horizon.  The result is a z-score: how many standard deviations the
    8-hour move is away from flat.
  * Enter: buy 20% of total holdings when the z-score exceeds +1.5 and the
    8-hour log-return itself exceeds +1%.  At most one 20% position per
    asset, so at most 60% of holdings is ever invested.
  * Exit: sell the whole position when the z-score falls below -1.0 while
    the position is under water (close below its fill price), or below -2.5
    whatever the position is worth.  Winners are left to run through noise.
  * Safety net: an entry needs at least one filled trade of its own to take
    a prize, so if no trade has filled by the halfway step (144) the bot
    buys 20% of the asset with the strongest trend, to make sure it trades.

The bot is deterministic: no randomness, no clock, no network, no state
beyond the lines it has read.  It uses only the Python standard library and
runs on Python 3.13.  Nothing is written to stderr.
"""

import json
import math
import sys

STEP_MS = 15 * 60 * 1000

LOOKBACK = 32          # candles (8 hours) over which the trend is measured
VOL_WINDOW = 96        # candles (24 hours) of one-candle returns for volatility
MIN_HIST = 8           # candles of history needed before the first trade
ENTRY_Z = 1.5          # enter when the 8h move is 1.5 realised-vol units up
ENTRY_RET = 0.01       # ... and the 8h log-return itself exceeds +1%
EXIT_Z = -1.0          # exit when the 8h move is 1 realised-vol unit down ...
HARD_EXIT_Z = -2.5     # ... or 2.5 units down, whatever the position is worth
BUY_PCT = 20           # percent of total holdings bought per entry
FALLBACK_STEP = 144    # halfway: if no trade has filled yet, buy the best asset
FALLBACK_GRACE = 8     # steps after the fallback step before buying any asset

HOLD = {"action": "hold"}


class AssetState:
    """What the bot remembers about one asset."""

    __slots__ = ("closes", "held", "pending", "entry")

    def __init__(self):
        self.closes = []     # closes seen, oldest first, capped in length
        self.held = False    # a position is (believed) held
        self.pending = None  # (side, t) of the order waiting to fill, or None
        self.entry = None    # fill price (open of the candle it filled at)


def trend(closes):
    """Return (log_return, z) of the close over the last LOOKBACK candles.

    log_return is the plain 8-hour log-return; z divides it by the realised
    volatility of one-candle log-returns over the last VOL_WINDOW candles,
    scaled to the same horizon.  With too little history the z-score is 0.
    """
    n = len(closes)
    look = LOOKBACK if n - 1 >= LOOKBACK else n - 1
    if look <= 0:
        return 0.0, 0.0
    ret = math.log(closes[-1] / closes[-1 - look])
    span = VOL_WINDOW if n - 1 >= VOL_WINDOW else n - 1
    if span < 2:
        return ret, 0.0
    diffs = [math.log(closes[i + 1] / closes[i])
             for i in range(n - 1 - span, n - 1)]
    mean = sum(diffs) / len(diffs)
    var = sum((d - mean) * (d - mean) for d in diffs) / len(diffs)
    if var <= 0.0:
        return ret, 0.0
    return ret, ret / (math.sqrt(var) * math.sqrt(look))


class Bot:
    """The whole bot: per-asset state plus the cross-asset safety net."""

    def __init__(self):
        self.assets = {}
        self.step_idx = -1
        self.last_t = None
        self.filled_trades = 0
        self.fallback_target = None
        self.fallback_armed = False

    def state(self, asset):
        st = self.assets.get(asset)
        if st is None:
            st = AssetState()
            self.assets[asset] = st
        return st

    def best_asset(self):
        """The asset with the strongest trend right now, or None."""
        best = None
        best_z = 0.0
        for name, st in self.assets.items():
            if len(st.closes) < MIN_HIST:
                continue
            _, z = trend(st.closes)
            if z > best_z:
                best_z = z
                best = name
        return best

    def decide(self, asset, t, open_, close):
        st = self.state(asset)
        if self.last_t != t:
            self.step_idx += 1
            self.last_t = t
            if self.step_idx >= FALLBACK_STEP and self.filled_trades == 0:
                self.fallback_armed = True
                self.fallback_target = self.best_asset()

        # The order decided on this asset's previous line filled at this
        # candle's open only when this is the very next step; a later line
        # means the asset had no candle at the next step and it was rejected.
        pending = st.pending
        if pending is not None:
            side, pt = pending
            if t == pt + STEP_MS:
                st.held = side == "buy"
                if side == "buy":
                    st.entry = open_
                self.filled_trades += 1
            st.pending = None

        st.closes.append(close)
        if len(st.closes) > VOL_WINDOW + LOOKBACK + 2:
            del st.closes[: len(st.closes) - (VOL_WINDOW + LOOKBACK + 2)]

        if len(st.closes) < 2:
            return HOLD
        ret, z = trend(st.closes)

        if st.held:
            if z < HARD_EXIT_Z or (z < EXIT_Z and st.entry is not None
                                   and close < st.entry):
                st.pending = ("sell", t)
                return {"action": "sell", "pct": 100}
            return HOLD

        # Safety net: guarantee at least one filled trade.  Prefer the
        # strongest-trend asset; after the grace period take any asset.
        if self.fallback_armed and self.filled_trades == 0:
            if asset == self.fallback_target or \
                    self.step_idx > FALLBACK_STEP + FALLBACK_GRACE:
                self.fallback_armed = False
                st.pending = ("buy", t)
                return {"action": "buy", "pct": BUY_PCT}

        if len(st.closes) >= MIN_HIST and z > ENTRY_Z and ret > ENTRY_RET:
            st.pending = ("buy", t)
            return {"action": "buy", "pct": BUY_PCT}
        return HOLD


def parse(line):
    """Parse one input line into (asset, t, open, close), or None."""
    try:
        c = json.loads(line)
    except (ValueError, RecursionError):
        return None
    if not isinstance(c, dict):
        return None
    asset, t = c.get("asset"), c.get("t")
    open_, close = c.get("open"), c.get("close")
    if not isinstance(asset, str) or type(t) is not int:
        return None
    for p in (open_, close):
        if not isinstance(p, str) or not p.isascii() or not p.isdigit():
            return None
        if len(p) > 20:
            return None
    return asset, t, int(open_), int(close)


def main():
    """Answer every line on stdin with one decision line on stdout, until EOF."""
    bot = Bot()
    src = sys.stdin.buffer
    out = sys.stdout
    while True:
        raw = src.readline()
        if not raw:
            return
        line = raw.decode("utf-8", errors="replace").rstrip("\r\n")
        try:
            parsed = parse(line)
            if parsed is None:
                decision = HOLD
            else:
                asset, t, open_, close = parsed
                decision = bot.decide(asset, t, open_, close)
        except Exception:
            # A single bad line must never kill the run: an exit before the
            # last line is answered fails it outright, so answer hold.
            decision = HOLD
        out.write(json.dumps(decision, separators=(",", ":")) + "\n")
        out.flush()


main()
