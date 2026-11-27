"""Manajemen risiko: ukuran posisi berbasis volatilitas (ATR), SL/TP, trailing stop."""


def initial_levels(price, atr, s):
    return price - s.atr_sl_mult * atr, price + s.atr_tp_mult * atr


def position_size(equity, cash, price, atr, s):
    stop_dist = s.atr_sl_mult * atr
    if stop_dist <= 0 or price <= 0:
        return 0.0
    qty = equity * s.risk_per_trade / stop_dist          # rugi di SL = risk_per_trade x equity
    max_val = min(equity * s.max_position_pct, cash * 0.98)
    return max(0.0, min(qty, max_val / price))


def trail_stop(pos, atr, s):
    if pos["highest"] - pos["entry"] >= atr * s.trail_activation:
        return pos["highest"] - s.trail_atr_mult * atr
    return pos["sl"]
