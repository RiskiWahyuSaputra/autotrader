"""Backtest strategi yang sama dengan engine live pada data historis."""
from .analysis import analyze
from .broker import PaperBroker
from .config import INTERVAL_SEC
from .risk import initial_levels, manage_position, position_size

START = 200


def precompute(candles, window=250):
    """Skor & ATR per candle (tidak bergantung pada pengaturan risiko -> bisa dipakai ulang)."""
    out = [None] * len(candles)
    for i in range(START, len(candles)):
        a = analyze(candles[max(0, i - window + 1):i + 1], None)
        if a:
            trend = next(c["score"] for c in a["components"] if c["key"] == "trend")
            out[i] = (a["score"], a["atr"], trend)
    return out


def run_backtest(symbol, candles, s, window=250, pre=None):
    if len(candles) < 260:
        raise ValueError("Data historis kurang (minimal 260 candle)")
    pre = pre or precompute(candles, window)
    b = PaperBroker(s.initial_balance, s.fee_rate, s.slippage)
    bar_sec = INTERVAL_SEC.get(s.interval, 300)
    curve, peak, max_dd, last_exit = [], s.initial_balance, 0.0, -10**9
    for i in range(START, len(candles)):
        c = candles[i]
        score, atr, trend = pre[i] if pre[i] else (None, 0, 0)
        pos = b.positions.get(symbol)
        if pos and atr:
            sl_before = pos["sl"]
            for frac, price, reason in manage_position(pos, c["h"], c["l"], c["c"], atr, c["t"] + bar_sec, bar_sec, s):
                # gap: bila harga open sudah melewati level, order terisi di harga open
                if price == sl_before:
                    fill = min(c["o"], price)
                elif price > c["c"] or price >= pos["tp1"]:
                    fill = max(c["o"], price)
                else:
                    fill = price
                b.sell(symbol, fill, reason, ts=c["t"], fraction=frac)
            if symbol not in b.positions:
                last_exit = i
        if score is not None:
            pos = b.positions.get(symbol)
            if pos and score <= s.sell_threshold:
                b.sell(symbol, c["c"], f"Sinyal SELL ({score})", ts=c["t"])
                last_exit = i
            elif (not pos and score >= s.buy_threshold and i - last_exit >= s.cooldown_bars
                  and (not s.trend_filter or trend >= s.trend_min)):
                eq = b.equity({symbol: c["c"]})
                qty = position_size(eq, b.cash, c["c"], atr, s)
                sl, tp1, tp = initial_levels(c["c"], atr, s)
                b.buy(symbol, c["c"], qty, sl, tp, f"Sinyal BUY ({score})", ts=c["t"], tp1=tp1)
        eq = b.equity({symbol: c["c"]})
        curve.append({"t": c["t"], "v": round(eq, 2)})
        peak = max(peak, eq)
        max_dd = max(max_dd, (peak - eq) / peak * 100)
    if symbol in b.positions:
        b.sell(symbol, candles[-1]["c"], "Akhir backtest", ts=candles[-1]["t"])
    final = b.cash
    st = b.stats()
    return {
        "symbol": symbol, "candles": len(candles) - START,
        "from": candles[START]["t"], "to": candles[-1]["t"],
        "initial": s.initial_balance, "final": final,
        "return_pct": (final / s.initial_balance - 1) * 100,
        "buy_hold_pct": (candles[-1]["c"] / candles[START]["c"] - 1) * 100,
        "max_drawdown_pct": max_dd, **st,
        "equity_curve": curve, "trades": b.trades[-200:],
    }
