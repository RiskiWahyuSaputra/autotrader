"""Uji cepat: Donchian breakout trend-following, long-only vs long+short, biaya realistis."""
import os, pickle, sys, itertools
sys.path.insert(0, __import__('os').path.join(__import__('os').path.dirname(__import__('os').path.abspath(__file__)), '..', 'backend'))
from app.indicators import ema, atr

data, pre = pickle.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data3.pkl'), 'rb'))
SYMS = ['BTCUSDT', 'ETHUSDT', 'SOLUSDT', 'BNBUSDT', 'XRPUSDT']


def sim(cs, n_in, sl_m, tr_m, allow_short, cost=0.003, risk=0.01):
    closes = [c['c'] for c in cs]
    e200 = ema(closes, 200); a = atr(cs)
    eq = 1.0; pos = None; trades = []
    for i in range(201, len(cs)):
        c = cs[i]
        if pos:
            d = pos['dir']
            if d == 1:
                pos['ext'] = max(pos['ext'], c['h']); pos['sl'] = max(pos['sl'], pos['ext'] - tr_m * a[i - 1])
                hit = c['l'] <= pos['sl']; px = min(c['o'], pos['sl'])
            else:
                pos['ext'] = min(pos['ext'], c['l']); pos['sl'] = min(pos['sl'], pos['ext'] + tr_m * a[i - 1])
                hit = c['h'] >= pos['sl']; px = max(c['o'], pos['sl'])
            if hit:
                ret = d * (px / pos['entry'] - 1) - cost
                eq *= 1 + ret * pos['size']; trades.append(ret); pos = None
            continue
        hh = max(x['h'] for x in cs[i - n_in:i]); ll = min(x['l'] for x in cs[i - n_in:i])
        stop_d = sl_m * a[i - 1]
        size = min(1.0, risk / (stop_d / c['c']))  # fraksi equity, risiko 1%
        if c['c'] > hh and c['c'] > e200[i]:
            pos = {'dir': 1, 'entry': c['c'], 'sl': c['c'] - stop_d, 'ext': c['h'], 'size': size}
        elif allow_short and c['c'] < ll and c['c'] < e200[i]:
            pos = {'dir': -1, 'entry': c['c'], 'sl': c['c'] + stop_d, 'ext': c['l'], 'size': size}
    return (eq - 1) * 100, trades


for iv in ['15m', '1h', '4h']:
    rows = []
    for n_in, sl_m, tr_m, sh in itertools.product([20, 55], [1.5, 2.5], [2.5, 4.0], [False, True]):
        tr_r, te_r, all_t = [], [], []
        for sym in SYMS:
            cs = data[(sym, iv)]; h = len(cs) // 2
            r1, t1 = sim(cs[:h], n_in, sl_m, tr_m, sh); r2, t2 = sim(cs[h - 210:], n_in, sl_m, tr_m, sh)
            tr_r.append(r1); te_r.append(r2); all_t += t1 + t2
        win = sum(1 for t in all_t if t > 0) / max(len(all_t), 1) * 100
        rows.append((sum(tr_r) / 5, sum(te_r) / 5, n_in, sl_m, tr_m, sh, len(all_t), win, [round(x, 1) for x in tr_r], [round(x, 1) for x in te_r]))
    rows.sort(key=lambda x: -min(x[0], x[1]))
    print('==', iv)
    for x in rows[:6]:
        print(f"train {x[0]:+6.2f}% test {x[1]:+6.2f}%  N{x[2]} sl{x[3]} trail{x[4]} short={x[5]} n={x[6]} win={x[7]:.0f}% tr={x[8]} te={x[9]}")
