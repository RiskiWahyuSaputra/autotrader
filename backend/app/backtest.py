"""Backtest strategi yang sama dengan engine live pada data historis."""
from .analysis import analyze
from .broker import PaperBroker
from .risk import initial_levels, position_size, trail_stop


def run_backtest(symbol, candles, s, window=250):
    if len(candles) < 260:
        raise ValueError("Data historis kurang (minimal 260 candle)")
    b = PaperBroker(s.initial_balance, s.fee_rate, s.slippage)
    curve, peak, max_dd, last_exit = [], s.initial_balance, 0.0, -10**9
    start = 200
    for i in range(start, len(candles)):
        c = candles[i]
        pos = b.positions.get(symbol)
        if pos:  # cek SL/TP intrabar dulu (konservatif: SL diprioritaskan)
            if c["l"] <= pos["sl"]:
                reason = "Trailing Stop" if pos["sl"] > pos["initial_sl"] else "Stop Loss"
                b.sell(symbol, min(c["o"], pos["sl"]), reason, ts=c["t"])
                last_exit = i
            elif c["h"] >= pos["tp"]:
                b.sell(symbol, max(c["o"], pos["tp"]), "Take Profit", ts=c["t"])
                last_exit = i
        a = analyze(candles[max(0, i - window + 1):i + 1], None, s.buy_threshold, s.sell_threshold)
        if a:
            pos = b.positions.get(symbol)
            if pos:
                pos["highest"] = max(pos["highest"], c["h"])
                if s.trailing:
                    pos["sl"] = max(pos["sl"], trail_stop(pos, a["atr"], s))
                if a["signal"] == "SELL":
                    b.sell(symbol, c["c"], f"Sinyal SELL ({a['score']})", ts=c["t"])
                    last_exit = i
            elif a["signal"] == "BUY" and i - last_exit >= s.cooldown_bars:
                eq = b.equity({symbol: c["c"]})
                qty = position_size(eq, b.cash, c["c"], a["atr"], s)
                sl, tp = initial_levels(c["c"], a["atr"], s)
                b.buy(symbol, c["c"], qty, sl, tp, f"Sinyal BUY ({a['score']})", ts=c["t"])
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
