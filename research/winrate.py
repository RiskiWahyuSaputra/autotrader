import pickle, sys, os
sys.path.insert(0, __import__('os').path.join(__import__('os').path.dirname(__import__('os').path.abspath(__file__)), '..', 'backend'))
from app.backtest import run_backtest
from app.config import Settings

data, pre = pickle.load(open(os.path.join(os.path.dirname(__file__), 'data3.pkl'), 'rb'))
SYMS = ['BTCUSDT', 'ETHUSDT', 'SOLUSDT', 'BNBUSDT', 'XRPUSDT']
configs = [
    ("Sekarang (scalping)", dict()),
    ("Win rate tinggi: TP 0.15%, SL 3x ATR", dict(tp1_atr_mult=0.3, min_profit_pct=0.0015, partial_tp_pct=0, atr_sl_mult=3.0, buy_threshold=25, break_even=False, trailing=False, max_hold_bars=0)),
    ("Win rate ekstrem: TP 0.1%, SL 6x ATR", dict(tp1_atr_mult=0.2, min_profit_pct=0.001, partial_tp_pct=0, atr_sl_mult=6.0, buy_threshold=25, break_even=False, trailing=False, max_hold_bars=0)),
    ("Win rate ekstrem + tanpa SL (SL 15x ATR)", dict(tp1_atr_mult=0.2, min_profit_pct=0.001, partial_tp_pct=0, atr_sl_mult=15.0, buy_threshold=25, break_even=False, trailing=False, max_hold_bars=0, sell_threshold=-101)),
]
for iv in ['5m', '15m']:
    print('==', iv)
    for name, cfg in configs:
        s = Settings(); s.apply_preset('scalping'); s.update({**cfg, 'interval': iv})
        n = w = 0; rets = []; wins = []; losses = []
        for sym in SYMS:
            r = run_backtest(sym, data[(sym, iv)], s, pre=pre[(sym, iv)])
            n += r['total_trades']; w += r['wins']; rets.append(r['return_pct'])
            wins += [t['pnl'] for t in r['trades'] if t['pnl'] > 0]; losses += [t['pnl'] for t in r['trades'] if t['pnl'] <= 0]
        aw = sum(wins) / len(wins) if wins else 0; al = sum(losses) / len(losses) if losses else 0
        print(f"{name:42} win {w / max(n, 1) * 100:5.1f}%  n={n:4d}  avg win ${aw:6.2f}  avg loss ${al:7.2f}  return {sum(rets) / 5:+.2f}%")
