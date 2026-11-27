"""Manajemen risiko: ukuran posisi (ATR), SL/TP bertingkat, break-even, trailing, time-exit.

Dipakai bersama oleh engine live dan backtest supaya perilakunya identik.
"""


def cost_rate(s):
    """Biaya bolak-balik (fee beli + fee jual + slippage 2x) sebagai fraksi harga."""
    return 2 * s.fee_rate + 2 * s.slippage


def initial_levels(price, atr, s):
    """Return (sl, tp1, tp). tp1 = target untung kecil (partial), tp = target akhir."""
    sl = price - s.atr_sl_mult * atr
    min_tp = price * (1 + s.min_profit_pct + cost_rate(s))  # target minimal harus > biaya
    tp1 = max(price + s.tp1_atr_mult * atr, min_tp)
    tp = max(price + s.atr_tp_mult * atr, tp1 * (1 + s.min_profit_pct / 2))
    if s.partial_tp_pct <= 0:  # tanpa partial: TP tunggal = tp1 (scalp) bila tp1 aktif
        tp = tp1 if s.tp1_atr_mult > 0 else max(price + s.atr_tp_mult * atr, min_tp)
    return sl, tp1, tp


def position_size(equity, cash, price, atr, s):
    stop_dist = s.atr_sl_mult * atr
    if stop_dist <= 0 or price <= 0:
        return 0.0
    qty = equity * s.risk_per_trade / stop_dist          # rugi di SL = risk_per_trade x equity
    max_val = min(equity * s.max_position_pct, cash * 0.98)
    return max(0.0, min(qty, max_val / price))


def manage_position(pos, hi, lo, close, atr, now, bar_sec, s):
    """Evaluasi exit untuk satu posisi pada satu bar/tick.

    hi/lo = harga tertinggi/terendah sejak evaluasi terakhir (live: hi=lo=close).
    Return list aksi [(fraction, price, reason)]; pos dimutasi (sl, highest, tp1_hit).
    SL dicek lebih dulu (asumsi konservatif).
    """
    actions = []
    if lo <= pos["sl"]:
        if pos.get("tp1_hit") and pos["sl"] >= pos["entry"]:
            reason = "Break-even / Trailing (sisa posisi)"
        elif pos["sl"] > pos["initial_sl"]:
            reason = "Trailing Stop" if pos["sl"] > pos["entry"] else "Stop Loss (dinaikkan)"
        else:
            reason = "Stop Loss"
        return [(1.0, pos["sl"], reason)]

    # Target untung kecil (TP1): jual sebagian, sisanya dibiarkan jalan
    if s.partial_tp_pct > 0 and not pos.get("tp1_hit") and hi >= pos["tp1"]:
        pos["tp1_hit"] = True
        actions.append((s.partial_tp_pct, pos["tp1"], f"TP1 — ambil untung {s.partial_tp_pct * 100:.0f}%"))
        pos["sl"] = max(pos["sl"], pos["entry"] * (1 + cost_rate(s)))  # sisa posisi tidak boleh rugi

    if hi >= pos["tp"]:
        return actions + [(1.0, pos["tp"], "Take Profit")]

    pos["highest"] = max(pos["highest"], hi)
    be_level = pos["entry"] * (1 + cost_rate(s))  # harga jual minimal agar tidak rugi setelah biaya
    # Break-even: hanya aktif bila harga sudah jauh di atas level BE (bukan sekadar di atas entry)
    if s.break_even and pos["highest"] >= be_level + s.be_trigger * atr:
        pos["sl"] = max(pos["sl"], be_level)
    # Trailing: stop hanya dinaikkan ke level yang tetap untung bersih
    if s.trailing and pos["highest"] - pos["entry"] >= s.trail_activation * atr:
        cand = pos["highest"] - s.trail_atr_mult * atr
        if cand > be_level:
            pos["sl"] = max(pos["sl"], cand)

    # Time exit: posisi sudah lama & sudah untung bersih -> amankan
    if s.max_hold_bars > 0 and (now - pos["opened_at"]) >= s.max_hold_bars * bar_sec:
        if close >= pos["entry"] * (1 + cost_rate(s)):
            return actions + [(1.0, close, f"Time exit — amankan profit ({s.max_hold_bars} candle)")]
    return actions
