"""Analisis gabungan: teknikal + demand (aliran order) -> skor -100..100."""
from .indicators import ema, rsi, macd, bollinger, atr, obv

WEIGHTS = {
    "trend": 0.18,
    "momentum": 0.14,
    "rsi": 0.10,
    "bollinger": 0.06,
    "taker_flow": 0.14,
    "orderbook": 0.14,
    "obv": 0.10,
    "volume": 0.04,
    "zones": 0.10,
}
LABELS = {
    "trend": "Tren (EMA 21/50/200)",
    "momentum": "Momentum (MACD)",
    "rsi": "RSI 14",
    "bollinger": "Bollinger %B",
    "taker_flow": "Taker Buy Flow",
    "orderbook": "Order Book Imbalance",
    "obv": "OBV (Akumulasi)",
    "volume": "Lonjakan Volume",
    "zones": "Zona Supply/Demand",
}
GROUP = {
    "trend": "technical", "momentum": "technical", "rsi": "technical", "bollinger": "technical",
    "taker_flow": "demand", "orderbook": "demand", "obv": "demand", "volume": "demand", "zones": "demand",
}


def clamp(x, lo=-100.0, hi=100.0):
    return max(lo, min(hi, x))


def find_zones(candles, atr_val, lookback=150, w=3):
    """Zona demand = swing low (area akumulasi), supply = swing high (area distribusi)."""
    seg = candles[-lookback:]
    if len(seg) < 2 * w + 2:
        return [], []
    avgv = (sum(c["v"] for c in seg) / len(seg)) or 1.0
    price = candles[-1]["c"]
    min_thick = atr_val * 0.25
    demand, supply = [], []
    for i in range(w, len(seg) - w):
        c = seg[i]
        win = seg[i - w:i + w + 1]
        if all(c["l"] <= x["l"] for x in win):
            low, high = c["l"], min(c["o"], c["c"])
            if high - low < min_thick:
                high = low + min_thick
            if low < price:  # belum ditembus ke bawah
                demand.append({"low": low, "high": high, "strength": round(c["v"] / avgv, 2), "t": c["t"]})
        if all(c["h"] >= x["h"] for x in win):
            high, low = c["h"], max(c["o"], c["c"])
            if high - low < min_thick:
                low = high - min_thick
            if high > price:
                supply.append({"low": low, "high": high, "strength": round(c["v"] / avgv, 2), "t": c["t"]})
    demand.sort(key=lambda z: -z["high"])
    supply.sort(key=lambda z: z["low"])
    return demand[:3], supply[:3]


def analyze(candles, orderbook=None, buy_th=35.0, sell_th=-35.0):
    if not candles or len(candles) < 60:
        return None
    closes = [c["c"] for c in candles]
    price = closes[-1]
    e21, e50, e200 = ema(closes, 21), ema(closes, 50), ema(closes, 200)
    r = rsi(closes)[-1] or 50.0
    _, _, mh = macd(closes)
    _, bu, bl = bollinger(closes)
    a = atr(candles)[-1] or price * 0.001
    comps, details = {}, {}

    # 1. Trend
    t = 35 if e21[-1] > e50[-1] else -35
    t += 25 if price > e21[-1] else -25
    has200 = len(closes) >= 200
    if has200:
        t += 25 if price > e200[-1] else -25
    slope = (e50[-1] - e50[-6]) / a
    t += clamp(slope * 15, -15, 15)
    comps["trend"] = clamp(t)
    details["trend"] = (f"EMA21 {'>' if e21[-1] > e50[-1] else '<'} EMA50"
                        + (f", harga {'di atas' if price > e200[-1] else 'di bawah'} EMA200" if has200 else ""))

    # 2. Momentum
    m = 40 if mh[-1] > 0 else -40
    m += 30 if mh[-1] > mh[-2] else -30
    cross_up = any(mh[-i - 1] <= 0 < mh[-i] for i in range(1, 4))
    cross_dn = any(mh[-i - 1] >= 0 > mh[-i] for i in range(1, 4))
    m += 30 if cross_up else 0
    m -= 30 if cross_dn else 0
    comps["momentum"] = clamp(m)
    details["momentum"] = ("Golden cross MACD baru terjadi" if cross_up else
                           "Death cross MACD baru terjadi" if cross_dn else
                           f"Histogram {'positif' if mh[-1] > 0 else 'negatif'}, {'menguat' if mh[-1] > mh[-2] else 'melemah'}")

    # 3. RSI (mean reversion)
    rs = (80 if r < 25 else 45 if r < 35 else 15 if r < 45 else
          -80 if r > 75 else -45 if r > 65 else -15 if r > 55 else 0)
    comps["rsi"] = rs
    details["rsi"] = f"RSI {r:.1f}" + (" (oversold)" if r < 30 else " (overbought)" if r > 70 else "")

    # 4. Bollinger %B
    pb = (price - bl[-1]) / (bu[-1] - bl[-1]) if bu[-1] != bl[-1] else 0.5
    comps["bollinger"] = clamp((0.5 - pb) * 160)
    details["bollinger"] = f"%B {pb:.2f}" + (" (di bawah band bawah)" if pb < 0 else " (di atas band atas)" if pb > 1 else "")

    # 5. Taker buy flow — siapa yang agresif: pembeli market atau penjual market
    recent = candles[-5:]
    tv = sum(c["v"] for c in recent) or 1.0
    tbr = sum(c.get("tb", c["v"] / 2) for c in recent) / tv
    comps["taker_flow"] = clamp((tbr - 0.5) * 400)
    details["taker_flow"] = f"{tbr * 100:.1f}% volume dari pembeli agresif (5 candle)"

    # 6. OBV — akumulasi vs distribusi
    obs = obv(candles)
    avgv = (sum(c["v"] for c in candles[-21:-1]) / 20) or 1.0
    obv_chg = (obs[-1] - obs[-15]) / (avgv * 14)
    comps["obv"] = clamp(obv_chg * 150)
    details["obv"] = "Akumulasi" if obv_chg > 0.1 else "Distribusi" if obv_chg < -0.1 else "Netral"

    # 7. Volume spike pada candle terakhir yang sudah close
    lc = candles[-2]
    vol_ratio = lc["v"] / avgv
    direction = 1 if lc["c"] >= lc["o"] else -1
    comps["volume"] = clamp(direction * max(0.0, vol_ratio - 1) * 50)
    details["volume"] = f"Volume {vol_ratio:.2f}x rata-rata, candle {'hijau' if direction > 0 else 'merah'}"

    # 8. Order book imbalance (±1% dari harga)
    bid_vol = ask_vol = None
    ob_imb = None
    if orderbook and orderbook.get("bids") and orderbook.get("asks"):
        bid_vol = sum(q for p, q in orderbook["bids"] if p >= price * 0.99)
        ask_vol = sum(q for p, q in orderbook["asks"] if p <= price * 1.01)
        if bid_vol + ask_vol > 0:
            ob_imb = (bid_vol - ask_vol) / (bid_vol + ask_vol)
            comps["orderbook"] = clamp(ob_imb * 150)
            details["orderbook"] = f"Bid {ob_imb * 50 + 50:.0f}% vs Ask {50 - ob_imb * 50:.0f}% (±1%)"

    # 9. Supply/Demand zones
    dz, sz = find_zones(candles, a)
    zs = 0.0
    zdet = "Harga jauh dari zona"
    if dz and (price - dz[0]["high"]) / a <= 0.5:
        zs += 40 + 15 * min(dz[0]["strength"], 2)
        zdet = "Harga di/dekat zona DEMAND"
    if sz and (sz[0]["low"] - price) / a <= 0.5:
        zs -= 40 + 15 * min(sz[0]["strength"], 2)
        zdet = "Harga di/dekat zona SUPPLY" if zs < 0 else zdet + " & SUPPLY"
    comps["zones"] = clamp(zs)
    details["zones"] = zdet

    wsum = sum(WEIGHTS[k] for k in comps)
    score = sum(comps[k] * WEIGHTS[k] for k in comps) / wsum
    tech = [k for k in comps if GROUP[k] == "technical"]
    dem = [k for k in comps if GROUP[k] == "demand"]
    tech_score = sum(comps[k] * WEIGHTS[k] for k in tech) / sum(WEIGHTS[k] for k in tech)
    demand_score = sum(comps[k] * WEIGHTS[k] for k in dem) / sum(WEIGHTS[k] for k in dem)

    signal = "BUY" if score >= buy_th else "SELL" if score <= sell_th else "HOLD"
    components = [
        {"key": k, "label": LABELS[k], "group": GROUP[k], "score": round(comps[k], 1),
         "weight": WEIGHTS[k], "detail": details.get(k, "")}
        for k in WEIGHTS if k in comps
    ]
    ranked = sorted(components, key=lambda c: -abs(c["score"] * c["weight"]))
    reasons = [f"{c['label']}: {c['detail']}" for c in ranked[:3] if abs(c["score"]) >= 15]

    return {
        "price": price,
        "time": candles[-1]["t"],
        "score": round(score, 1),
        "technical_score": round(tech_score, 1),
        "demand_score": round(demand_score, 1),
        "signal": signal,
        "atr": a,
        "components": components,
        "reasons": reasons,
        "indicators": {
            "rsi": round(r, 2), "macd_hist": mh[-1], "ema21": e21[-1], "ema50": e50[-1],
            "ema200": e200[-1] if has200 else None, "bb_upper": bu[-1], "bb_lower": bl[-1],
            "bb_pct": round(pb, 3), "atr": a, "atr_pct": round(a / price * 100, 3),
        },
        "demand": {
            "volume_ratio": round(vol_ratio, 2), "taker_buy_ratio": round(tbr, 4),
            "ob_imbalance": round(ob_imb, 4) if ob_imb is not None else None,
            "bid_volume": bid_vol, "ask_volume": ask_vol, "obv_change": round(obv_chg, 3),
        },
        "zones": {"demand": dz, "supply": sz},
    }
