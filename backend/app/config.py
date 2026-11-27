from dataclasses import dataclass, field, fields

INTERVAL_SEC = {
    "1m": 60, "3m": 180, "5m": 300, "15m": 900, "30m": 1800,
    "1h": 3600, "4h": 14400, "1d": 86400,
}

# Profil strategi siap pakai
PRESETS = {
    "scalping": {
        "label": "Scalping — untung kecil tapi sering",
        "interval": "5m",
        "buy_threshold": 45.0, "sell_threshold": -45.0, "trend_filter": True,
        "risk_per_trade": 0.0075, "max_position_pct": 0.25, "max_open_positions": 4,
        "atr_sl_mult": 2.5, "tp1_atr_mult": 1.0, "atr_tp_mult": 2.0,
        "partial_tp_pct": 0.5, "min_profit_pct": 0.004,
        "break_even": True, "be_trigger": 0.6,
        "trailing": True, "trail_activation": 1.0, "trail_atr_mult": 1.0,
        "max_hold_bars": 36, "cooldown_bars": 2,
    },
    "swing": {
        "label": "Swing — target besar, jarang trade",
        "interval": "15m",
        "buy_threshold": 35.0, "sell_threshold": -35.0, "trend_filter": True,
        "risk_per_trade": 0.01, "max_position_pct": 0.25, "max_open_positions": 3,
        "atr_sl_mult": 2.0, "tp1_atr_mult": 0.0, "atr_tp_mult": 3.0,
        "partial_tp_pct": 0.0, "min_profit_pct": 0.004,
        "break_even": False, "be_trigger": 1.0,
        "trailing": True, "trail_activation": 1.0, "trail_atr_mult": 1.5,
        "max_hold_bars": 0, "cooldown_bars": 3,
    },
}


@dataclass
class Settings:
    profile: str = "scalping"
    symbols: list = field(default_factory=lambda: ["BTCUSDT", "ETHUSDT", "SOLUSDT", "BNBUSDT", "XRPUSDT"])
    interval: str = "5m"
    initial_balance: float = 10000.0
    # Risk management
    risk_per_trade: float = 0.0075      # % equity dipertaruhkan per trade (jarak ke stop loss)
    max_position_pct: float = 0.25      # nilai posisi maksimum relatif terhadap equity
    max_open_positions: int = 4
    atr_sl_mult: float = 2.5            # Stop loss = entry - 2.5 x ATR
    # Take profit bertingkat
    tp1_atr_mult: float = 1.0           # TP1 (untung kecil) = entry + 1 x ATR
    partial_tp_pct: float = 0.5         # porsi yang dijual di TP1 (0 = jual semua di TP1)
    atr_tp_mult: float = 2.0            # TP akhir untuk sisa posisi
    min_profit_pct: float = 0.004       # target minimal 0.4% BERSIH di atas biaya
    break_even: bool = True             # geser SL ke modal+biaya setelah profit >= be_trigger ATR
    be_trigger: float = 0.6
    trailing: bool = True
    trail_activation: float = 1.0       # trailing aktif setelah profit >= 1 ATR
    trail_atr_mult: float = 1.0
    max_hold_bars: int = 36             # jual bila posisi > N candle & sudah untung (0 = off)
    daily_loss_limit: float = 0.05      # stop entry baru bila rugi harian > 5%
    cooldown_bars: int = 2
    trend_filter: bool = True           # hanya BUY bila komponen tren >= trend_min (hindari pasar turun)
    trend_min: float = 50.0
    # Signal thresholds (skor -100..100)
    buy_threshold: float = 45.0
    sell_threshold: float = -45.0
    # Execution simulation
    fee_rate: float = 0.001
    slippage: float = 0.0005
    loop_seconds: int = 15

    def apply_preset(self, name):
        if name not in PRESETS:
            raise ValueError(f"Profil tidak dikenal: {name}")
        self.update({k: v for k, v in PRESETS[name].items() if k != "label"})
        self.profile = name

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
            elif k == "profile":
                v = str(v)
            elif isinstance(cur, bool):
                v = v if isinstance(v, bool) else str(v).lower() in ("1", "true", "yes", "on")
            elif isinstance(cur, int):
                v = int(float(v))
            elif isinstance(cur, float):
                v = float(v)
            setattr(self, k, v)
        self.loop_seconds = max(5, self.loop_seconds)
        self.max_open_positions = max(1, self.max_open_positions)
        self.partial_tp_pct = min(max(self.partial_tp_pct, 0.0), 0.95)
