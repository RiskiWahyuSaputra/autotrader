import asyncio, itertools, sys
sys.path.insert(0, __import__('os').path.join(__import__('os').path.dirname(__import__('os').path.abspath(__file__)), '..', 'backend'))
from app.market import MarketData
from app.backtest import run_backtest, precompute
from app.config import Settings


async def fetch(md, sym, iv, n):
    out, end = [], None
    while len(out) < n:
        p = {'symbol': sym, 'interval': iv, 'limit': 1000}
        if end: p['endTime'] = end
        d = await md._get('/api/v3/klines', p)
        cs = [{"t": int(x[0] // 1000), "o": float(x[1]), "h": float(x[2]), "l": float(x[3]), "c": float(x[4]), "v": float(x[5]), "tb": float(x[9])} for x in d]
        out = cs + out
        end = d[0][0] - 1
    return out[-n:]


async def main():
    md = MarketData()
    data = {}
    for iv in ['5m', '15m']:
        for sym in ['BTCUSDT', 'ETHUSDT', 'SOLUSDT', 'BNBUSDT', 'XRPUSDT']:
            data[(sym, iv)] = await fetch(md, sym, iv, 3000)
    await md.close()
    pre = {k: precompute(v) for k, v in data.items()}
    print('precomputed', flush=True)
    # diag: ATR% & a scalping trade sample
    s = Settings(); s.apply_preset('scalping')
    r = run_backtest('BTCUSDT', data[('BTCUSDT', '5m')], s, pre=pre[('BTCUSDT', '5m')])
    for t in r['trades'][:8]:
        print(f"{t['exit_reason'][:28]:28} {t['pnl_pct']:+.2f}% entry {t['entry']:.1f} exit {t['exit']:.1f}")
    grid = itertools.product(['5m', '15m'], [25, 35], [1.5, 2.5], [0.8, 1.5], [0.0015, 0.004], [0.5, 0.0])
    res = []
    for iv, bt, slm, tp1m, mp, part in grid:
        s = Settings(); s.apply_preset('scalping')
        s.update(dict(interval=iv, buy_threshold=bt, sell_threshold=-bt, atr_sl_mult=slm, tp1_atr_mult=tp1m, min_profit_pct=mp, partial_tp_pct=part))
        rets, n, w = [], 0, 0
        for sym in ['BTCUSDT', 'ETHUSDT', 'SOLUSDT', 'BNBUSDT', 'XRPUSDT']:
            r = run_backtest(sym, data[(sym, iv)], s, pre=pre[(sym, iv)])
            rets.append(r['return_pct']); n += r['total_trades']; w += r['wins']
        res.append((sum(rets) / len(rets), iv, bt, slm, tp1m, mp, part, n, w / max(n, 1) * 100, [round(x, 2) for x in rets]))
    res.sort(key=lambda x: -x[0])
    print('avg_ret iv thr sl tp1 minp part trades win% per-sym')
    for x in res[:12] + [None] + res[-4:]:
        print(x if x is None else f"{x[0]:+.2f}% {x[1]} {x[2]} {x[3]} {x[4]} {x[5]} {x[6]} n={x[7]} win={x[8]:.0f}% {x[9]}")
    for p in ['swing']:
        for iv in ['5m', '15m']:
            s = Settings(); s.apply_preset(p); s.interval = iv
            rets = [run_backtest(sym, data[(sym, iv)], s, pre=pre[(sym, iv)])['return_pct'] for sym in ['BTCUSDT', 'ETHUSDT', 'SOLUSDT', 'BNBUSDT', 'XRPUSDT']]
            print('swing', iv, [round(x, 2) for x in rets])
    bh = {k: round((v[-1]['c'] / v[200]['c'] - 1) * 100, 2) for k, v in data.items()}
    print('buy&hold', bh)

if __name__ == "__main__":
    asyncio.run(main())
