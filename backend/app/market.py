"""Data pasar: Binance public API (tanpa API key) dengan fallback simulator otomatis."""
import asyncio
import json
import math
import random
import time

import httpx

from .config import INTERVAL_SEC

BASES = ["https://data-api.binance.vision", "https://api.binance.com"]
SIM_BASE = {"BTCUSDT": 95000, "ETHUSDT": 3500, "SOLUSDT": 200, "BNBUSDT": 650, "XRPUSDT": 2.2,
            "DOGEUSDT": 0.35, "ADAUSDT": 0.9, "AVAXUSDT": 40}


class MarketData:
    def __init__(self, force_sim=False):
        self.client = httpx.AsyncClient(timeout=httpx.Timeout(10, connect=5))
        self.force_sim = force_sim
        self.simulated = force_sim
        self.base = BASES[0]
        self._retry_at = 0.0
        self._sim = {}
        self._last_price = {}

    async def close(self):
        await self.client.aclose()

    # ---------- real ----------
    async def _get(self, path, params):
        last = None
        for b in [self.base] + [x for x in BASES if x != self.base]:
            try:
                r = await self.client.get(b + path, params=params)
                if r.status_code == 400:
                    raise ValueError(r.json().get("msg", "Bad request"))
                r.raise_for_status()
                self.base = b
                return r.json()
            except ValueError:
                raise
            except Exception as e:  # network / geo-block
                last = e
        raise last

    async def _fetch(self, real_fn, sim_fn):
        if not self.force_sim and time.time() >= self._retry_at:
            for attempt in range(3):
                try:
                    res = await real_fn()
                    self.simulated = False
                    return res
                except ValueError:
                    raise
                except Exception:
                    await asyncio.sleep(0.5 * (attempt + 1))
            self._retry_at = time.time() + 30
        self.simulated = True
        return sim_fn()

    async def klines(self, symbol, interval, limit=300):
        async def real():
            data = await self._get("/api/v3/klines", {"symbol": symbol, "interval": interval, "limit": limit})
            out = [{"t": int(x[0] // 1000), "o": float(x[1]), "h": float(x[2]), "l": float(x[3]),
                    "c": float(x[4]), "v": float(x[5]), "tb": float(x[9])} for x in data]
            if out:
                self._last_price[symbol] = out[-1]["c"]
                for k in [k for k in self._sim if k[0] == symbol]:
                    del self._sim[k]  # simulasi berikutnya di-seed ulang dari harga real terakhir
            return out
        return await self._fetch(real, lambda: self._sim_klines(symbol, interval, limit))

    async def orderbook(self, symbol, limit=100):
        async def real():
            d = await self._get("/api/v3/depth", {"symbol": symbol, "limit": limit})
            return {"bids": [(float(p), float(q)) for p, q in d["bids"]],
                    "asks": [(float(p), float(q)) for p, q in d["asks"]]}
        return await self._fetch(real, lambda: self._sim_orderbook(symbol))

    async def tickers(self, symbols):
        async def real():
            d = await self._get("/api/v3/ticker/24hr", {"symbols": json.dumps(symbols, separators=(",", ":"))})
            return {x["symbol"]: {"price": float(x["lastPrice"]), "change_pct": float(x["priceChangePercent"]),
                                  "high": float(x["highPrice"]), "low": float(x["lowPrice"]),
                                  "quote_volume": float(x["quoteVolume"])} for x in d}
        return await self._fetch(real, lambda: self._sim_tickers(symbols))

    # ---------- simulator ----------
    @staticmethod
    def _gen_candle(rng, t, prev, vol, trend):
        ret = trend + rng.gauss(0, vol)
        o, c = prev, prev * (1 + ret)
        h = max(o, c) * (1 + abs(rng.gauss(0, vol * 0.5)))
        l = min(o, c) * (1 - abs(rng.gauss(0, vol * 0.5)))
        v = 1000 * (0.5 + abs(rng.gauss(0, 1))) * (1 + abs(ret) / vol * 0.5)
        bf = min(0.95, max(0.05, 0.5 + ret / vol * 0.12 + rng.gauss(0, 0.05)))
        return {"t": t, "o": o, "h": h, "l": l, "c": c, "v": v, "tb": v * bf}

    def _sim_klines(self, symbol, interval, limit):
        sec = INTERVAL_SEC.get(interval, 300)
        key = (symbol, interval)
        cur = int(time.time() // sec * sec)
        vol = 0.0015 * math.sqrt(sec / 60)
        if key not in self._sim:
            rng = random.Random()
            price = self._last_price.get(symbol) or SIM_BASE.get(symbol, 100.0)
            n, p, trend, candles = max(limit, 500), 1.0, 0.0, []
            for i in range(n):
                trend = trend * 0.97 + rng.gauss(0, vol * 0.04)
                c = self._gen_candle(rng, cur - (n - 1 - i) * sec, p, vol, trend)
                p = c["c"]
                candles.append(c)
            scale = price / candles[-1]["c"]
            for c in candles:
                for k in "ohlc":
                    c[k] *= scale
            self._sim[key] = {"candles": candles, "trend": trend, "rng": rng}
        st = self._sim[key]
        candles, rng = st["candles"], st["rng"]
        while candles[-1]["t"] < cur:
            st["trend"] = st["trend"] * 0.97 + rng.gauss(0, vol * 0.04)
            candles.append(self._gen_candle(rng, candles[-1]["t"] + sec, candles[-1]["c"], vol, st["trend"]))
        if len(candles) > 1500:
            del candles[:500]
        last = candles[-1]
        np_ = last["c"] * (1 + rng.gauss(st["trend"] * 0.1, vol * 0.25))
        last["c"], last["h"], last["l"] = np_, max(last["h"], np_), min(last["l"], np_)
        add = abs(rng.gauss(0, 1)) * 100
        last["v"] += add
        last["tb"] += add * (0.6 if np_ >= last["o"] else 0.4)
        self._last_price[symbol] = np_
        return [dict(c) for c in candles[-limit:]]

    def _sim_orderbook(self, symbol):
        price = self._last_price.get(symbol) or SIM_BASE.get(symbol, 100.0)
        trend = next((v["trend"] for k, v in self._sim.items() if k[0] == symbol), 0.0)
        bias = max(-0.6, min(0.6, trend * 300 + random.gauss(0, 0.2)))
        step = price * 0.0002
        bids = [(price - step * (i + 1), random.uniform(0.5, 2) * (1 + bias)) for i in range(100)]
        asks = [(price + step * (i + 1), random.uniform(0.5, 2) * (1 - bias)) for i in range(100)]
        return {"bids": bids, "asks": asks}

    def _sim_tickers(self, symbols):
        out = {}
        for s in symbols:
            st = next((v for k, v in self._sim.items() if k[0] == s), None)
            if not st:
                continue
            cs = st["candles"]
            cutoff = cs[-1]["t"] - 86400
            day = [c for c in cs if c["t"] >= cutoff] or cs
            out[s] = {"price": cs[-1]["c"], "change_pct": (cs[-1]["c"] / day[0]["o"] - 1) * 100,
                      "high": max(c["h"] for c in day), "low": min(c["l"] for c in day),
                      "quote_volume": sum(c["v"] * c["c"] for c in day)}
        return out
