"""Trading engine: loop analisis -> manajemen posisi -> entry otomatis -> broadcast ke dashboard."""
import asyncio
import json
import os
import time
from collections import deque
from dataclasses import asdict

from .analysis import analyze
from .broker import PaperBroker
from .config import INTERVAL_SEC, PRESETS, Settings
from .market import MarketData
from .risk import initial_levels, manage_position, position_size

DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")
STATE_FILE = os.path.join(DATA_DIR, "state.json")


class Engine:
    def __init__(self):
        self.settings = Settings()
        self.broker = PaperBroker(self.settings.initial_balance, self.settings.fee_rate, self.settings.slippage)
        self.market = MarketData(force_sim=os.getenv("SIMULATE") == "1")
        self.running = False
        self.halted = False
        self.analysis, self.candles, self.tickers = {}, {}, {}
        self.equity_curve = []
        self.logs = deque(maxlen=300)
        self.last_trade_time = {}
        self.day, self.day_start_equity = None, None
        self.subscribers = set()
        self.updated_at = 0
        self._wake = asyncio.Event()
        self._load()

    # ---------------- util ----------------
    def log(self, msg, level="info"):
        self.logs.appendleft({"t": time.time(), "level": level, "msg": msg})

    def prices(self):
        p = {s: a["price"] for s, a in self.analysis.items()}
        return p

    def watched(self):
        return list(dict.fromkeys(self.settings.symbols + list(self.broker.positions.keys())))

    # ---------------- loop ----------------
    async def run(self):
        self.log(f"Engine dimulai — PAPER TRADING, interval {self.settings.interval}")
        while True:
            start = time.time()
            try:
                await self.tick()
            except Exception as e:
                self.log(f"Error tick: {e!r}", "error")
            self._wake.clear()
            try:
                await asyncio.wait_for(self._wake.wait(), max(1, self.settings.loop_seconds - (time.time() - start)))
            except asyncio.TimeoutError:
                pass

    def wake(self):
        self._wake.set()

    async def _update_symbol(self, sym):
        s = self.settings
        candles = await self.market.klines(sym, s.interval, 300)
        ob = await self.market.orderbook(sym)
        res = analyze(candles, ob, s.buy_threshold, s.sell_threshold)
        if res:
            res["symbol"] = sym
            self.analysis[sym] = res
            self.candles[sym] = candles

    async def tick(self):
        s = self.settings
        syms = self.watched()
        was_sim = self.market.simulated
        results = await asyncio.gather(*[self._update_symbol(x) for x in syms], return_exceptions=True)
        for sym, r in zip(syms, results):
            if isinstance(r, Exception):
                self.log(f"Gagal update {sym}: {r}", "error")
        for sym in list(self.analysis):
            if sym not in syms:
                self.analysis.pop(sym, None)
                self.candles.pop(sym, None)
        try:
            self.tickers = await self.market.tickers(s.symbols)
        except Exception:
            pass
        if self.market.simulated != was_sim or not self.updated_at:
            self.log("Sumber data: " + ("SIMULASI (Binance tidak terjangkau)" if self.market.simulated
                                         else "Binance real-time"), "warn" if self.market.simulated else "info")

        now = time.time()
        self._check_day(self.broker.equity(self.prices()))
        self._manage_positions(now)
        if self.running and not self.halted:
            self._find_entries(now)

        self.equity_curve.append({"t": int(now), "v": round(self.broker.equity(self.prices()), 2)})
        self.equity_curve = self.equity_curve[-3000:]
        self.updated_at = now
        self.save()
        await self.broadcast()

    def _check_day(self, equity):
        today = time.strftime("%Y-%m-%d")
        if self.day != today or self.day_start_equity is None:
            self.day, self.day_start_equity = today, equity
            if self.halted:
                self.log("Hari baru — batas rugi harian direset")
            self.halted = False
        if not self.halted and equity < self.day_start_equity * (1 - self.settings.daily_loss_limit):
            self.halted = True
            self.log(f"⚠ Batas rugi harian {self.settings.daily_loss_limit * 100:.1f}% tercapai — entry baru dihentikan", "warn")

    def _manage_positions(self, now):
        s = self.settings
        bar_sec = INTERVAL_SEC.get(s.interval, 300)
        for sym, pos in list(self.broker.positions.items()):
            a = self.analysis.get(sym)
            if not a:
                continue
            price = a["price"]
            pos.setdefault("tp1", pos["tp"])
            pos.setdefault("tp1_hit", False)
            pos.setdefault("initial_qty", pos["qty"])
            for frac, _lvl, reason in manage_position(pos, price, price, price, a["atr"], now, bar_sec, s):
                if sym in self.broker.positions:
                    self.close_position(sym, reason, frac)
            if sym in self.broker.positions and self.running and a["signal"] == "SELL":
                self.close_position(sym, f"Sinyal SELL (skor {a['score']})")

    def _find_entries(self, now):
        s = self.settings
        cooldown = s.cooldown_bars * INTERVAL_SEC.get(s.interval, 300)
        def trend_ok(a):
            t = next((c["score"] for c in a["components"] if c["key"] == "trend"), 0)
            return not s.trend_filter or t >= s.trend_min
        cands = sorted((a for sym, a in self.analysis.items()
                        if sym in s.symbols and a["signal"] == "BUY" and sym not in self.broker.positions and trend_ok(a)),
                       key=lambda a: -a["score"])
        for a in cands:
            if len(self.broker.positions) >= s.max_open_positions:
                break
            if now - self.last_trade_time.get(a["symbol"], 0) < cooldown:
                continue
            self.open_position(a["symbol"], f"Sinyal BUY (skor {a['score']})")

    # ---------------- actions ----------------
    def open_position(self, sym, reason, amount_usdt=None):
        a = self.analysis.get(sym)
        if not a:
            raise ValueError(f"Belum ada data untuk {sym}")
        if sym in self.broker.positions:
            raise ValueError(f"Sudah ada posisi {sym}")
        s, price = self.settings, a["price"]
        eq = self.broker.equity(self.prices())
        qty = amount_usdt / price if amount_usdt else position_size(eq, self.broker.cash, price, a["atr"], s)
        sl, tp1, tp = initial_levels(price, a["atr"], s)
        pos = self.broker.buy(sym, price, qty, sl, tp, reason, tp1=tp1)
        if not pos:
            raise ValueError("Order gagal (saldo kurang / di bawah minimum $10)")
        self.last_trade_time[sym] = time.time()
        tp_txt = f"TP1 {tp1:.6g} ({(tp1 / pos['entry'] - 1) * 100:.2f}%) TP {tp:.6g}" if tp1 < tp else f"TP {tp:.6g}"
        self.log(f"🟢 BUY {sym} {pos['qty']:.6g} @ {pos['entry']:.6g} — {reason} | SL {sl:.6g} {tp_txt}", "buy")
        return pos

    def close_position(self, sym, reason, fraction=1.0):
        a = self.analysis.get(sym)
        pos = self.broker.positions.get(sym)
        if not pos:
            raise ValueError(f"Tidak ada posisi {sym}")
        price = a["price"] if a else pos["entry"]
        t = self.broker.sell(sym, price, reason, fraction=fraction)
        self.last_trade_time[sym] = time.time()
        label = "💰 PARTIAL SELL" if t.get("partial") else "🔴 SELL"
        self.log(f"{label} {sym} {t['qty']:.6g} @ {t['exit']:.6g} — {reason} | P&L {t['pnl']:+.2f} USDT ({t['pnl_pct']:+.2f}%)",
                 "win" if t["pnl"] > 0 else "loss")
        return t

    def set_running(self, on):
        self.running = on
        self.log("▶ Auto-trading AKTIF" if on else "⏸ Auto-trading DIHENTIKAN", "info")
        self.save()

    def update_settings(self, data):
        old_interval = self.settings.interval
        if data.get("profile") and data["profile"] != self.settings.profile and len(data) == 1:
            self.settings.apply_preset(data["profile"])
        else:
            self.settings.update(data)
        self.broker.fee, self.broker.slippage = self.settings.fee_rate, self.settings.slippage
        self.log(f"Pengaturan diperbarui — profil {self.settings.profile}" + (f" (interval {old_interval} → {self.settings.interval})"
                                            if old_interval != self.settings.interval else ""))
        self.save()
        self.wake()

    def reset(self):
        s = self.settings
        self.broker = PaperBroker(s.initial_balance, s.fee_rate, s.slippage)
        self.equity_curve, self.last_trade_time = [], {}
        self.day_start_equity, self.halted = s.initial_balance, False
        self.log(f"Portofolio direset ke {s.initial_balance:,.2f} USDT", "warn")
        self.save()

    # ---------------- output ----------------
    def snapshot(self):
        s = self.settings
        prices = self.prices()
        eq = self.broker.equity(prices)
        st = self.broker.stats()
        positions = []
        for sym, p in self.broker.positions.items():
            price = prices.get(sym, p["entry"])
            val = p["qty"] * price
            pnl = val * (1 - self.broker.fee) - p["cost"]
            positions.append({**p, "price": price, "value": val, "pnl": pnl, "pnl_pct": pnl / p["cost"] * 100})
        markets = []
        for sym in s.symbols:
            a, tk = self.analysis.get(sym), self.tickers.get(sym, {})
            markets.append({"symbol": sym, "price": a["price"] if a else tk.get("price"),
                            "change_pct": tk.get("change_pct"), "quote_volume": tk.get("quote_volume"),
                            "high": tk.get("high"), "low": tk.get("low"),
                            "score": a["score"] if a else None, "signal": a["signal"] if a else None})
        init = self.broker.initial
        return {
            "type": "snapshot", "running": self.running, "halted": self.halted,
            "simulated": self.market.simulated, "updated_at": self.updated_at,
            "settings": asdict(s),
            "presets": {k: v["label"] for k, v in PRESETS.items()},
            "account": {
                "initial": init, "cash": self.broker.cash, "equity": eq,
                "pnl": eq - init, "pnl_pct": (eq / init - 1) * 100,
                "unrealized_pnl": sum(p["pnl"] for p in positions),
                "day_pnl": eq - (self.day_start_equity or eq),
                **st,
            },
            "positions": positions,
            "trades": list(reversed(self.broker.trades[-100:])),
            "equity_curve": self.equity_curve[-1500:],
            "markets": markets,
            "analysis": self.analysis,
            "logs": list(self.logs)[:120],
        }

    async def broadcast(self):
        if not self.subscribers:
            return
        msg = json.dumps(self.snapshot())
        dead = []
        for ws in list(self.subscribers):
            try:
                await ws.send_text(msg)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.subscribers.discard(ws)

    def save(self):
        os.makedirs(DATA_DIR, exist_ok=True)
        data = {"settings": asdict(self.settings), "broker": self.broker.to_dict(), "running": self.running,
                "equity_curve": self.equity_curve, "last_trade_time": self.last_trade_time,
                "day": self.day, "day_start_equity": self.day_start_equity, "logs": list(self.logs)[:100]}
        tmp = STATE_FILE + ".tmp"
        with open(tmp, "w") as f:
            json.dump(data, f)
        os.replace(tmp, STATE_FILE)

    def _load(self):
        if not os.path.exists(STATE_FILE):
            return
        try:
            with open(STATE_FILE) as f:
                d = json.load(f)
            self.settings.update(d.get("settings", {}))
            self.broker.load(d.get("broker", {}))
            self.broker.fee, self.broker.slippage = self.settings.fee_rate, self.settings.slippage
            self.running = bool(d.get("running", False))
            self.equity_curve = d.get("equity_curve", [])
            self.last_trade_time = d.get("last_trade_time", {})
            self.day, self.day_start_equity = d.get("day"), d.get("day_start_equity")
            for item in reversed(d.get("logs", [])):
                self.logs.appendleft(item)
        except Exception as e:
            self.log(f"Gagal memuat state: {e}", "error")
