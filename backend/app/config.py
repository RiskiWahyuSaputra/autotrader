from dataclasses import dataclass, field, fields

INTERVAL_SEC = {
    "1m": 60, "3m": 180, "5m": 300, "15m": 900, "30m": 1800,
    "1h": 3600, "4h": 14400, "1d": 86400,
}


@dataclass
class Settings:
    symbols: list = field(default_factory=lambda: ["BTCUSDT", "ETHUSDT", "SOLUSDT", "BNBUSDT", "XRPUSDT"])
    interval: str = "5m"
    initial_balance: float = 10000.0
    # Risk management
    risk_per_trade: float = 0.01        # % equity dipertaruhkan per trade (jarak ke stop loss)
    max_position_pct: float = 0.25      # nilai posisi maksimum relatif terhadap equity
    max_open_positions: int = 3
    atr_sl_mult: float = 2.0            # Stop loss = entry - 2 x ATR
    atr_tp_mult: float = 3.0            # Take profit = entry + 3 x ATR  (R:R 1:1.5)
    trailing: bool = True
    trail_activation: float = 1.0       # trailing aktif setelah profit >= 1 ATR
    trail_atr_mult: float = 1.5
    daily_loss_limit: float = 0.05      # stop entry baru bila rugi harian > 5%
    cooldown_bars: int = 3
    # Signal thresholds (skor -100..100)
    buy_threshold: float = 35.0
    sell_threshold: float = -35.0
    # Execution simulation
    fee_rate: float = 0.001
    slippage: float = 0.0005
    loop_seconds: int = 15

    def update(self, data: dict):
        known = {f.name: f for f in fields(self)}
        for k, v in data.items():
            if k not in known or v is None:
                continue
            cur = getattr(self, k)
            if k == "symbols":
                if isinstance(v, str):
                    v = v.split(",")
                v = [s.strip().upper() for s in v if s and s.strip()]
                if not v:
                    raise ValueError("Minimal 1 simbol")
            elif k == "interval":
                if v not in INTERVAL_SEC:
                    raise ValueError(f"Interval tidak valid: {v}")
            elif isinstance(cur, bool):
                v = bool(v)
            elif isinstance(cur, int):
                v = int(v)
            elif isinstance(cur, float):
                v = float(v)
            setattr(self, k, v)
        self.loop_seconds = max(5, self.loop_seconds)
        self.max_open_positions = max(1, self.max_open_positions)
