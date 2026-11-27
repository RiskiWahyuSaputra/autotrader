"""Paper broker: eksekusi simulasi dengan fee & slippage (spot, long-only)."""
import time
import uuid


class PaperBroker:
    MIN_NOTIONAL = 10.0

    def __init__(self, initial=10000.0, fee=0.001, slippage=0.0005):
        self.initial = initial
        self.cash = initial
        self.fee = fee
        self.slippage = slippage
        self.positions = {}
        self.trades = []

    def buy(self, symbol, price, qty, sl, tp, reason, ts=None, tp1=None):
        if symbol in self.positions or qty <= 0:
            return None
        fill = price * (1 + self.slippage)
        cost = fill * qty
        if cost * (1 + self.fee) > self.cash:
            qty = self.cash / (fill * (1 + self.fee)) * 0.999
            cost = fill * qty
        if cost < self.MIN_NOTIONAL:
            return None
        fee = cost * self.fee
        self.cash -= cost + fee
        pos = {
            "symbol": symbol, "qty": qty, "entry": fill, "cost": cost + fee,
            "sl": sl, "tp": tp, "tp1": tp1 if tp1 is not None else tp, "tp1_hit": False,
            "initial_sl": sl, "initial_qty": qty, "highest": fill,
            "opened_at": ts or time.time(), "reason": reason,
        }
        self.positions[symbol] = pos
        return pos

    def sell(self, symbol, price, reason, ts=None, fraction=1.0):
        pos = self.positions.get(symbol)
        if not pos:
            return None
        partial = fraction < 0.999 and pos["qty"] * (1 - fraction) * price >= self.MIN_NOTIONAL
        qty = pos["qty"] * fraction if partial else pos["qty"]
        cost = pos["cost"] * (qty / pos["qty"])
        fill = price * (1 - self.slippage)
        gross = fill * qty
        fee = gross * self.fee
        net = gross - fee
        self.cash += net
        pnl = net - cost
        if partial:
            pos["qty"] -= qty
            pos["cost"] -= cost
        else:
            self.positions.pop(symbol, None)
        trade = {
            "id": uuid.uuid4().hex[:8], "symbol": symbol, "side": "LONG", "qty": qty,
            "entry": pos["entry"], "exit": fill, "pnl": pnl, "pnl_pct": pnl / cost * 100,
            "opened_at": pos["opened_at"], "closed_at": ts or time.time(),
            "entry_reason": pos["reason"], "exit_reason": reason, "partial": partial,
            "fees": fee + (cost - pos["entry"] * qty),
        }
        self.trades.append(trade)
        return trade

    def equity(self, prices):
        return self.cash + sum(p["qty"] * prices.get(s, p["entry"]) for s, p in self.positions.items())

    def stats(self):
        t = self.trades
        wins = [x["pnl"] for x in t if x["pnl"] > 0]
        losses = [x["pnl"] for x in t if x["pnl"] <= 0]
        gl = abs(sum(losses))
        return {
            "total_trades": len(t),
            "wins": len(wins),
            "losses": len(losses),
            "win_rate": len(wins) / len(t) * 100 if t else 0.0,
            "realized_pnl": sum(x["pnl"] for x in t),
            "profit_factor": (sum(wins) / gl) if gl > 0 else (None if not wins else 999.0),
            "avg_win": sum(wins) / len(wins) if wins else 0.0,
            "avg_loss": sum(losses) / len(losses) if losses else 0.0,
            "fees_paid": sum(x["fees"] for x in t),
        }

    def to_dict(self):
        return {"initial": self.initial, "cash": self.cash, "positions": self.positions, "trades": self.trades[-1000:]}

    def load(self, d):
        self.initial = d.get("initial", self.initial)
        self.cash = d.get("cash", self.cash)
        self.positions = d.get("positions", {})
        self.trades = d.get("trades", [])
