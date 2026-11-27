"""Cari konfigurasi dengan EXPECTANCY positif (untung bersih), validasi train/test."""
import asyncio, itertools, os, pickle, sys
sys.path.insert(0, __import__('os').path.join(__import__('os').path.dirname(__import__('os').path.abspath(__file__)), '..', 'backend'))
from app.market import MarketData
from app.backtest import run_backtest, precompute
from app.config import Settings
from tune import fetch

SYMS = ['BTCUSDT', 'ETHUSDT', 'SOLUSDT', 'BNBUSDT', 'XRPUSDT']
CACHE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data3.pkl')
SETS = {'15m': 6000, '1h': 6000, '4h': 3000}


async def load():
    if os.path.exists(CACHE):
        return pickle.load(open(CACHE, 'rb'))
    md = MarketData()
    data = {}
    for iv, n in SETS.items():
        for sym in SYMS:
            data[(sym, iv)] = await fetch(md, sym, iv, n)
            print('fetched', sym, iv, len(data[(sym, iv)]), flush=True)
    await md.close()
    pre = {}
    for k, v in data.items():
        pre[k] = precompute(v)
        print('pre', k, flush=True)
    pickle.dump((data, pre), open(CACHE, 'wb'))
    return data, pre


def split(cs, pr):
    h = len(cs) // 2
    # paruh kedua butuh 200 candle warmup -> overlap 200
    return (cs[:h], pr[:h]), (cs[h - 200:], [None] * 200 + pr[h:])


def evaluate(data, pre, iv, s):
    out = {'train': [], 'test': [], 'trades': 0, 'wins': 0, 'pf': []}
    for sym in SYMS:
        (a, pa), (b, pb) = split(data[(sym, iv)], pre[(sym, iv)])
        pb = pb[:len(b)]
        for name, cs, pr in (('train', a, pa), ('test', b, pb)):
            r = run_backtest(sym, cs, s, pre=pr)
            out[name].append(r['return_pct'])
            out['trades'] += r['total_trades']; out['wins'] += r['wins']
    return out


def main():
    data, pre = asyncio.run(load())
    print('ready', flush=True)
    grid = itertools.product(
        ['15m', '1h', '4h'],          # timeframe
        [35, 45, 55],                 # buy threshold
        [1.5, 2.5],                   # SL x ATR
        [4.0, 8.0, 50.0],             # TP x ATR (50 = praktis tanpa TP, keluar via trailing)
        [2.0, 3.0],                   # trailing distance x ATR
        [True, False],                # keluar saat sinyal SELL
        [0.001, 0.00075],             # fee (normal vs BNB discount)
    )
    res = []
    for iv, thr, sl, tp, tr, sell_exit, fee in grid:
        s = Settings(); s.apply_preset('swing')
        s.update(dict(interval=iv, buy_threshold=thr, sell_threshold=-thr if sell_exit else -101,
                      atr_sl_mult=sl, atr_tp_mult=tp, tp1_atr_mult=0, partial_tp_pct=0,
                      trailing=True, trail_activation=1.5, trail_atr_mult=tr, break_even=True, be_trigger=1.0,
                      max_hold_bars=0, fee_rate=fee, trend_filter=True))
        e = evaluate(data, pre, iv, s)
        tr_avg = sum(e['train']) / 5; te_avg = sum(e['test']) / 5
        pos_syms = sum(1 for x in e['train'] + e['test'] if x > 0)
        res.append((tr_avg, te_avg, pos_syms, iv, thr, sl, tp, tr, sell_exit, fee, e['trades'], e['wins'] / max(e['trades'], 1) * 100,
                    [round(x, 1) for x in e['train']], [round(x, 1) for x in e['test']]))
    # robust: rank by min(train, test)
    res.sort(key=lambda x: -min(x[0], x[1]))
    print('train  test  +sym  iv thr sl tp trail sellExit fee  n  win%')
    for x in res[:20]:
        print(f"{x[0]:+6.2f} {x[1]:+6.2f} {x[2]:2d}/10 {x[3]:>3} {x[4]} {x[5]} {x[6]:>4} {x[7]} {str(x[8]):5} {x[9]} n={x[10]} win={x[11]:.0f}% tr={x[12]} te={x[13]}")
    pickle.dump(res, open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'res3.pkl'), 'wb'))
    for iv in SETS:
        bh = []
        for sym in SYMS:
            (a, _), (b, _) = split(data[(sym, iv)], pre[(sym, iv)])
            bh.append((round((a[-1]['c'] / a[200]['c'] - 1) * 100, 1), round((b[-1]['c'] / b[200]['c'] - 1) * 100, 1)))
        print('buy&hold', iv, '(train,test)', bh)


main()
