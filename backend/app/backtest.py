"""Backtest strategi yang sama dengan engine live pada data historis."""
from .analysis import analyze
from .broker import PaperBroker
from .config import INTERVAL_SEC
from .risk import initial_levels, manage_position, position_size


def run_backtest(symbol, candles, s, window=250):
    if len(candles) < 260:
        raise ValueError("Data historis kurang (minimal 260 candle)")
    b = PaperBroker(s.initial_balance, s.fee_rate, s.slippage)
    bar_sec = INTERVAL_SEC.get(s.interval, 300)
    curve, peak, max_dd, last_exit = [], s.initial_balance, 0.0, -10**9
    start = 200
    for i in range(start, len(candles)):
        c = candles[i]
        a = analyze(candles[max(0, i - window + 1):i + 1], None, s.buy_threshold, s.sell_threshold)
        atr = a["atr"] if a else 0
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
        if a:
            pos = b.positions.get(symbol)
            if pos and a["signal"] == "SELL":
                b.sell(symbol, c["c"], f"Sinyal SELL ({a['score']})", ts=c["t"])
                last_exit = i
            elif not pos and a["signal"] == "BUY" and i - last_exit >= s.cooldown_bars:
                eq = b.equity({symbol: c["c"]})
                qty = position_size(eq, b.cash, c["c"], atr, s)
                sl, tp1, tp = initial_levels(c["c"], atr, s)
                b.buy(symbol, c["c"], qty, sl, tp, f"Sinyal BUY ({a['score']})", ts=c["t"], tp1=tp1)
        eq = b.equity({symbol: c["c"]})
        curve.append({"t": c["t"], "v": round(eq, 2)})
        peak = max(peak, eq)
        max_dd = max(max_dd, (peak - eq) / peak * 100)
    if symbol in b.positions:
        b.sell(symbol, candles[-1]["c"], "Akhir backtest", ts=candles[-1]["t"])
    final = b.cash
    st = b.stats()
    return {
        "symbol": symbol, "candles": len(candles) - start,
        "from": candles[start]["t"], "to": candles[-1]["t"],
        "initial": s.initial_balance, "final": final,
        "return_pct": (final / s.initial_balance - 1) * 100,
        "buy_hold_pct": (candles[-1]["c"] / candles[start]["c"] - 1) * 100,
        "max_drawdown_pct": max_dd, **st,
        "equity_curve": curve, "trades": b.trades[-200:],
    }
