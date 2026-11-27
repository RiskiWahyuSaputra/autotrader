import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { api, cls, fmtClock, fmtCompact, fmtNum, fmtPct, fmtPrice, fmtTime, fmtUsd, scoreColor } from './api'
import { EquityChart, PriceChart } from './Charts'

/* ------------------------------------------------------------------ hooks */
function useLiveState() {
  const [state, setState] = useState(null)
  const [connected, setConnected] = useState(false)
  useEffect(() => {
    let ws, timer, alive = true
    const connect = () => {
      const proto = location.protocol === 'https:' ? 'wss' : 'ws'
      ws = new WebSocket(`${proto}://${location.host}/ws`)
      ws.onopen = () => setConnected(true)
      ws.onmessage = (e) => setState(JSON.parse(e.data))
      ws.onclose = () => { setConnected(false); if (alive) timer = setTimeout(connect, 2000) }
      ws.onerror = () => ws.close()
    }
    connect()
    return () => { alive = false; clearTimeout(timer); ws?.close() }
  }, [])
  return [state, connected, setState]
}

function useToast() {
  const [toasts, setToasts] = useState([])
  const push = useCallback((msg, type = 'info') => {
    const id = Math.random()
    setToasts((t) => [...t, { id, msg, type }])
    setTimeout(() => setToasts((t) => t.filter((x) => x.id !== id)), 3500)
  }, [])
  const view = (
    <div className="toasts">
      {toasts.map((t) => <div key={t.id} className={`toast ${t.type}`}>{t.msg}</div>)}
    </div>
  )
  return [push, view]
}

/* ------------------------------------------------------------- small ui */
const Badge = ({ signal }) => <span className={`badge ${signal?.toLowerCase() || ''}`}>{signal || '—'}</span>

function Stat({ label, value, sub, tone, icon }) {
  return (
    <div className="card stat">
      <div className="stat-top"><span className="stat-label">{label}</span><span className="stat-icon">{icon}</span></div>
      <div className={`stat-value ${tone || ''}`}>{value}</div>
      {sub && <div className="stat-sub">{sub}</div>}
    </div>
  )
}

function Gauge({ score = 0 }) {
  const angle = (Math.max(-100, Math.min(100, score)) / 100) * 90
  const color = scoreColor(score)
  return (
    <div className="gauge">
      <svg viewBox="0 0 200 115">
        <defs>
          <linearGradient id="g" x1="0" x2="1">
            <stop offset="0%" stopColor="#ea3943" /><stop offset="50%" stopColor="#6b7280" /><stop offset="100%" stopColor="#16c784" />
          </linearGradient>
        </defs>
        <path d="M20 100 A80 80 0 0 1 180 100" fill="none" stroke="url(#g)" strokeWidth="14" strokeLinecap="round" opacity="0.9" />
        <g style={{ transform: `rotate(${angle}deg)`, transformOrigin: '100px 100px', transition: 'transform .8s cubic-bezier(.2,.8,.2,1)' }}>
          <line x1="100" y1="100" x2="100" y2="32" stroke={color} strokeWidth="4" strokeLinecap="round" />
        </g>
        <circle cx="100" cy="100" r="7" fill={color} />
      </svg>
      <div className="gauge-val" style={{ color }}>{score > 0 ? '+' : ''}{score?.toFixed(1)}</div>
    </div>
  )
}

function Bar({ value }) {
  const w = Math.min(100, Math.abs(value)) / 2
  return (
    <div className="bar">
      <div className="bar-mid" />
      <div className="bar-fill" style={{ width: `${w}%`, left: value >= 0 ? '50%' : `${50 - w}%`, background: value >= 0 ? 'var(--green)' : 'var(--red)' }} />
    </div>
  )
}

/* ------------------------------------------------------------- panels */
function Watchlist({ markets, selected, onSelect, positions }) {
  return (
    <div className="card watchlist">
      <div className="card-head"><h3>Market</h3><span className="muted small">Skor AI</span></div>
      <div className="wl-list">
        {markets.map((m) => (
          <button key={m.symbol} className={`wl-item ${selected === m.symbol ? 'active' : ''}`} onClick={() => onSelect(m.symbol)}>
            <div className="wl-left">
              <div className="wl-sym">{m.symbol.replace('USDT', '')}<span className="muted">/USDT</span>{positions[m.symbol] && <span className="dot-pos" title="Posisi terbuka" />}</div>
              <div className="muted small">Vol {fmtCompact(m.quote_volume)}</div>
            </div>
            <div className="wl-right">
              <div className="mono">{fmtPrice(m.price)}</div>
              <div className={`small ${cls(m.change_pct)}`}>{fmtPct(m.change_pct)}</div>
            </div>
            <div className="wl-score" style={{ color: scoreColor(m.score ?? 0) }}>
              {m.score != null ? (m.score > 0 ? '+' : '') + m.score.toFixed(0) : '…'}
              <Badge signal={m.signal} />
            </div>
          </button>
        ))}
      </div>
    </div>
  )
}

function AnalysisPanel({ a, settings }) {
  if (!a) return <div className="card analysis"><div className="empty">Memuat analisis…</div></div>
  const tech = a.components.filter((c) => c.group === 'technical')
  const dem = a.components.filter((c) => c.group === 'demand')
  const d = a.demand
  return (
    <div className="card analysis">
      <div className="card-head"><h3>Analisis {a.symbol}</h3><Badge signal={a.signal} /></div>
      <Gauge score={a.score} />
      <div className="thresholds muted small">
        <span>SELL ≤ {settings.sell_threshold}</span><span>BUY ≥ {settings.buy_threshold}</span>
      </div>
      <div className="split">
        <div><div className="muted small">Teknikal</div><div className="big" style={{ color: scoreColor(a.technical_score) }}>{a.technical_score > 0 ? '+' : ''}{a.technical_score}</div></div>
        <div><div className="muted small">Demand</div><div className="big" style={{ color: scoreColor(a.demand_score) }}>{a.demand_score > 0 ? '+' : ''}{a.demand_score}</div></div>
      </div>
      {a.reasons?.length > 0 && (
        <div className="reasons">{a.reasons.map((r, i) => <div key={i}>• {r}</div>)}</div>
      )}
      <div className="section-title">📊 Demand & Order Flow</div>
      <div className="flow">
        <div className="flow-label"><span className="up">Buyer {(d.taker_buy_ratio * 100).toFixed(1)}%</span><span className="down">Seller {((1 - d.taker_buy_ratio) * 100).toFixed(1)}%</span></div>
        <div className="flow-bar"><div style={{ width: `${d.taker_buy_ratio * 100}%` }} /></div>
        {d.ob_imbalance != null && <>
          <div className="flow-label"><span className="up">Bid {((d.ob_imbalance + 1) * 50).toFixed(0)}%</span><span className="muted small">Order book ±1%</span><span className="down">Ask {((1 - d.ob_imbalance) * 50).toFixed(0)}%</span></div>
          <div className="flow-bar"><div style={{ width: `${(d.ob_imbalance + 1) * 50}%` }} /></div>
        </>}
      </div>
      {[['Teknikal', tech], ['Demand', dem]].map(([title, list]) => (
        <div key={title}>
          <div className="section-title">{title === 'Teknikal' ? '📈' : '🔥'} Faktor {title}</div>
          {list.map((c) => (
            <div className="factor" key={c.key} title={c.detail}>
              <div className="factor-top"><span>{c.label}</span><span className="mono" style={{ color: scoreColor(c.score) }}>{c.score > 0 ? '+' : ''}{c.score}</span></div>
              <Bar value={c.score} />
              <div className="muted tiny">{c.detail}</div>
            </div>
          ))}
        </div>
      ))}
      <div className="section-title">🎯 Zona Supply / Demand</div>
      <div className="zones">
        {a.zones.supply.slice(0, 2).reverse().map((z, i) => <div key={'s' + i} className="zone supply"><span>Supply</span><span className="mono">{fmtPrice(z.low)} – {fmtPrice(z.high)}</span><span className="muted">{z.strength}x</span></div>)}
        <div className="zone now"><span>Harga</span><span className="mono">{fmtPrice(a.price)}</span><span /></div>
        {a.zones.demand.slice(0, 2).map((z, i) => <div key={'d' + i} className="zone demand"><span>Demand</span><span className="mono">{fmtPrice(z.low)} – {fmtPrice(z.high)}</span><span className="muted">{z.strength}x</span></div>)}
      </div>
    </div>
  )
}

function PositionsTable({ positions, onClose }) {
  if (!positions.length) return <div className="empty">Belum ada posisi terbuka. Bot akan membeli otomatis saat skor ≥ threshold BUY.</div>
  return (
    <table>
      <thead><tr><th>Pair</th><th>Qty</th><th>Entry</th><th>Harga</th><th>Stop Loss</th><th>TP1 (kecil)</th><th>TP Akhir</th><th>Nilai</th><th>P&L</th><th>Alasan</th><th /></tr></thead>
      <tbody>
        {positions.map((p) => {
          const prog = Math.max(0, Math.min(100, ((p.price - p.sl) / (p.tp - p.sl)) * 100))
          return (
            <tr key={p.symbol}>
              <td className="bold">{p.symbol}</td>
              <td className="mono">{fmtNum(p.qty, 6)}{p.tp1_hit && <span className="tag">sisa</span>}</td>
              <td className="mono">{fmtPrice(p.entry)}</td>
              <td className="mono">{fmtPrice(p.price)}</td>
              <td className="mono down">{fmtPrice(p.sl)}{p.sl >= p.entry ? <span className="tag green">aman</span> : p.sl > p.initial_sl && <span className="tag">trail</span>}</td>
              <td className="mono up">{p.tp1 && p.tp1 < p.tp ? <>{p.tp1_hit ? '✅ ' : ''}{fmtPrice(p.tp1)}<div className="small muted">{fmtPct((p.tp1 / p.entry - 1) * 100)}</div></> : '—'}</td>
              <td className="mono up">{fmtPrice(p.tp)}<div className="small muted">{fmtPct((p.tp / p.entry - 1) * 100)}</div></td>
              <td className="mono">{fmtUsd(p.value)}</td>
              <td className={`mono ${cls(p.pnl)}`}>{fmtUsd(p.pnl, true)}<div className="small">{fmtPct(p.pnl_pct)}</div>
                <div className="sltp"><div style={{ width: `${prog}%` }} /></div></td>
              <td className="muted small">{p.reason}</td>
              <td><button className="btn danger sm" onClick={() => onClose(p.symbol)}>Jual</button></td>
            </tr>
          )
        })}
      </tbody>
    </table>
  )
}

function TradesTable({ trades }) {
  if (!trades.length) return <div className="empty">Belum ada riwayat transaksi.</div>
  return (
    <table>
      <thead><tr><th>Waktu Tutup</th><th>Pair</th><th>Entry</th><th>Exit</th><th>P&L</th><th>Masuk</th><th>Keluar</th></tr></thead>
      <tbody>
        {trades.map((t) => (
          <tr key={t.id}>
            <td className="muted">{fmtTime(t.closed_at)}</td>
            <td className="bold">{t.symbol}</td>
            <td className="mono">{fmtPrice(t.entry)}</td>
            <td className="mono">{fmtPrice(t.exit)}</td>
            <td className={`mono ${cls(t.pnl)}`}>{fmtUsd(t.pnl, true)} <span className="small">({fmtPct(t.pnl_pct)})</span></td>
            <td className="small muted">{t.entry_reason}</td>
            <td className="small">{t.exit_reason}{t.partial && <span className="tag green">partial</span>}</td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}

function Logs({ logs }) {
  return (
    <div className="logs">
      {logs.map((l, i) => (
        <div key={i} className={`log ${l.level}`}><span className="muted mono">{fmtClock(l.t)}</span><span>{l.msg}</span></div>
      ))}
    </div>
  )
}

/* ------------------------------------------------------------- settings */
const FIELDS = [
  ['Umum', [
    ['symbols', 'Pair (pisahkan koma)', 'text'],
    ['interval', 'Timeframe', 'select', ['1m', '3m', '5m', '15m', '30m', '1h', '4h', '1d']],
    ['loop_seconds', 'Interval analisis (detik)', 'number'],
    ['initial_balance', 'Modal awal (USDT, berlaku saat reset)', 'number'],
  ]],
  ['Sinyal', [
    ['buy_threshold', 'Threshold BUY (skor)', 'number'],
    ['sell_threshold', 'Threshold SELL (skor)', 'number'],
    ['cooldown_bars', 'Cooldown setelah trade (candle)', 'number'],
    ['trend_filter', 'Filter tren (hanya beli saat tren naik)', 'bool'],
    ['trend_min', 'Skor tren minimal', 'number'],
  ]],
  ['Ambil Untung', [
    ['tp1_atr_mult', 'TP1 untung kecil (x ATR, 0 = off)', 'number'],
    ['partial_tp_pct', 'Porsi dijual di TP1 (0.5 = 50%)', 'number'],
    ['atr_tp_mult', 'TP akhir sisa posisi (x ATR)', 'number'],
    ['min_profit_pct', 'Untung bersih minimal (0.004 = 0.4%)', 'number'],
    ['break_even', 'Break-even otomatis', 'bool'],
    ['be_trigger', 'Aktivasi break-even (x ATR profit)', 'number'],
    ['trailing', 'Trailing stop', 'bool'],
    ['trail_activation', 'Aktivasi trailing (x ATR profit)', 'number'],
    ['trail_atr_mult', 'Jarak trailing (x ATR)', 'number'],
    ['max_hold_bars', 'Time exit bila untung (candle, 0 = off)', 'number'],
  ]],
  ['Manajemen Risiko', [
    ['risk_per_trade', 'Risiko per trade (0.01 = 1%)', 'number'],
    ['max_position_pct', 'Maks nilai posisi (0.25 = 25%)', 'number'],
    ['max_open_positions', 'Maks posisi terbuka', 'number'],
    ['atr_sl_mult', 'Stop loss (x ATR)', 'number'],
    ['daily_loss_limit', 'Batas rugi harian (0.05 = 5%)', 'number'],
  ]],
  ['Simulasi Eksekusi', [
    ['fee_rate', 'Fee (0.001 = 0.1%)', 'number'],
    ['slippage', 'Slippage (0.0005 = 0.05%)', 'number'],
  ]],
]

function SettingsModal({ settings, presets, onClose, toast }) {
  const [form, setForm] = useState({ ...settings, symbols: settings.symbols.join(', ') })
  const applyPreset = async (name) => {
    try {
      const s = await api('/api/settings', 'PUT', { profile: name })
      setForm({ ...s, symbols: s.symbols.join(', ') })
      toast(`Profil ${name} diterapkan`, 'success')
    } catch (e) { toast(e.message, 'error') }
  }
  const save = async () => {
    try {
      await api('/api/settings', 'PUT', { ...form, profile: 'custom' })
      toast('Pengaturan disimpan', 'success')
      onClose()
    } catch (e) { toast(e.message, 'error') }
  }
  return (
    <div className="modal-bg" onClick={onClose}>
      <div className="modal" onClick={(e) => e.stopPropagation()}>
        <div className="card-head"><h3>⚙️ Pengaturan Strategi</h3><button className="btn ghost sm" onClick={onClose}>✕</button></div>
        <div className="modal-body">
          <div className="section-title">Profil Cepat</div>
          <div className="presets">
            {Object.entries(presets || {}).map(([k, label]) => (
              <button key={k} className={`preset ${form.profile === k ? 'active' : ''}`} onClick={() => applyPreset(k)}>
                <b>{k === 'scalping' ? '⚡ ' : '🌊 '}{k}</b><span>{label.split('—')[1]}</span>
              </button>
            ))}
          </div>
          {FIELDS.map(([group, fields]) => (
            <div key={group} className="form-group">
              <div className="section-title">{group}</div>
              <div className="form-grid">
                {fields.map(([k, label, type, opts]) => (
                  <label key={k} className={type === 'text' ? 'full' : ''}>
                    <span>{label}</span>
                    {type === 'select' ? (
                      <select value={form[k]} onChange={(e) => setForm({ ...form, [k]: e.target.value })}>{opts.map((o) => <option key={o}>{o}</option>)}</select>
                    ) : type === 'bool' ? (
                      <input type="checkbox" checked={!!form[k]} onChange={(e) => setForm({ ...form, [k]: e.target.checked })} />
                    ) : (
                      <input type={type} step="any" value={form[k]} onChange={(e) => setForm({ ...form, [k]: e.target.value })} />
                    )}
                  </label>
                ))}
              </div>
            </div>
          ))}
        </div>
        <div className="modal-foot"><button className="btn ghost" onClick={onClose}>Batal</button><button className="btn primary" onClick={save}>Simpan</button></div>
      </div>
    </div>
  )
}

/* ------------------------------------------------------------- backtest */
function Backtest({ symbols, interval, toast }) {
  const [sym, setSym] = useState(symbols[0])
  const [iv, setIv] = useState(interval)
  const [res, setRes] = useState(null)
  const [loading, setLoading] = useState(false)
  const run = async () => {
    setLoading(true)
    try { setRes(await api('/api/backtest', 'POST', { symbol: sym, interval: iv, limit: 1000 })) }
    catch (e) { toast(e.message, 'error') }
    setLoading(false)
  }
  return (
    <div className="backtest">
      <div className="bt-controls">
        <select value={sym} onChange={(e) => setSym(e.target.value)}>{symbols.map((s) => <option key={s}>{s}</option>)}</select>
        <select value={iv} onChange={(e) => setIv(e.target.value)}>{['5m', '15m', '30m', '1h', '4h', '1d'].map((s) => <option key={s}>{s}</option>)}</select>
        <button className="btn primary" onClick={run} disabled={loading}>{loading ? 'Menjalankan…' : '▶ Jalankan Backtest (1000 candle)'}</button>
        <span className="muted small">Memakai strategi & pengaturan risiko yang sama dengan bot live.</span>
      </div>
      {res && (
        <div className="bt-result">
          <div className="bt-stats">
            <Stat label="Return Strategi" value={fmtPct(res.return_pct)} tone={cls(res.return_pct)} sub={`${fmtUsd(res.initial)} → ${fmtUsd(res.final)}`} />
            <Stat label="Buy & Hold" value={fmtPct(res.buy_hold_pct)} tone={cls(res.buy_hold_pct)} sub={`${fmtTime(res.from)} – ${fmtTime(res.to)}`} />
            <Stat label="Win Rate" value={fmtPct(res.win_rate, false)} sub={`${res.wins}W / ${res.losses}L dari ${res.total_trades} trade`} />
            <Stat label="Max Drawdown" value={fmtPct(-res.max_drawdown_pct)} tone="down" sub={`Profit factor ${res.profit_factor ? fmtNum(res.profit_factor) : '—'}`} />
          </div>
          {res.simulated && <div className="warn-box">⚠ Backtest memakai data SIMULASI karena Binance tidak terjangkau.</div>}
          <div className="bt-chart"><EquityChart points={res.equity_curve} /></div>
          <div className="table-wrap"><TradesTable trades={[...res.trades].reverse()} /></div>
        </div>
      )}
    </div>
  )
}

/* ------------------------------------------------------------- app */
export default function App() {
  const [state, connected] = useLiveState()
  const [toast, toastView] = useToast()
  const [selected, setSelected] = useState(null)
  const [candles, setCandles] = useState(null)
  const [tab, setTab] = useState('positions')
  const [view, setView] = useState('live')
  const [showSettings, setShowSettings] = useState(false)
  const [busy, setBusy] = useState(false)

  const symbols = state?.settings?.symbols || []
  const sym = selected && symbols.includes(selected) ? selected : symbols[0]

  const loadCandles = useCallback(async () => {
    if (!sym) return
    try { setCandles(await api(`/api/candles/${sym}`)) } catch (e) { /* ignore */ }
  }, [sym])
  useEffect(() => { loadCandles() }, [loadCandles, state?.updated_at])

  const act = async (fn, okMsg) => {
    setBusy(true)
    try { await fn(); okMsg && toast(okMsg, 'success') } catch (e) { toast(e.message, 'error') }
    setBusy(false)
  }

  const positionsMap = useMemo(() => Object.fromEntries((state?.positions || []).map((p) => [p.symbol, p])), [state?.positions])

  if (!state) return <div className="loading"><div className="spinner" /> Menghubungkan ke engine… {!connected && <span className="muted">(pastikan backend berjalan di port 8800)</span>}</div>

  const acc = state.account
  const a = state.analysis[sym]
  const pos = positionsMap[sym]

  return (
    <div className="app">
      <header>
        <div className="brand"><div className="logo">◆</div><div><div className="title">AutoTrader</div><div className="muted tiny">Demand-driven crypto bot</div></div></div>
        <div className="nav">
          <button className={view === 'live' ? 'active' : ''} onClick={() => setView('live')}>Dashboard</button>
          <button className={view === 'backtest' ? 'active' : ''} onClick={() => setView('backtest')}>Backtest</button>
        </div>
        <div className="header-right">
          <span className="pill paper">PAPER TRADING</span>
          <span className="pill">{state.settings.profile === 'scalping' ? '⚡ Scalping' : state.settings.profile === 'swing' ? '🌊 Swing' : '🛠 Custom'}</span>
          <span className={`pill ${state.simulated ? 'warn' : 'ok'}`}>{state.simulated ? '● Data Simulasi' : '● Binance Live'}</span>
          <span className={`pill ${connected ? 'ok' : 'err'}`}>{connected ? 'Terhubung' : 'Terputus'}</span>
          {state.halted && <span className="pill err">Batas rugi harian</span>}
          <button className="btn ghost" onClick={() => setShowSettings(true)}>⚙️ Pengaturan</button>
          <button className={`btn ${state.running ? 'danger' : 'success'} bot-btn`} disabled={busy}
            onClick={() => act(() => api(state.running ? '/api/bot/stop' : '/api/bot/start', 'POST'), state.running ? 'Bot dihentikan' : 'Bot aktif — trading otomatis berjalan')}>
            {state.running ? <><span className="pulse" /> Stop Bot</> : '▶ Start Bot'}
          </button>
        </div>
      </header>

      <section className="stats">
        <Stat icon="💼" label="Total Equity" value={fmtUsd(acc.equity)} sub={<span className={cls(acc.pnl)}>{fmtUsd(acc.pnl, true)} ({fmtPct(acc.pnl_pct)})</span>} />
        <Stat icon="💵" label="Saldo Tersedia" value={fmtUsd(acc.cash)} sub={`${state.positions.length}/${state.settings.max_open_positions} posisi terbuka`} />
        <Stat icon="📈" label="P&L Belum Terealisasi" value={fmtUsd(acc.unrealized_pnl, true)} tone={cls(acc.unrealized_pnl)} sub={<>Hari ini: <span className={cls(acc.day_pnl)}>{fmtUsd(acc.day_pnl, true)}</span></>} />
        <Stat icon="✅" label="P&L Terealisasi" value={fmtUsd(acc.realized_pnl, true)} tone={cls(acc.realized_pnl)} sub={`Fee: ${fmtUsd(acc.fees_paid)}`} />
        <Stat icon="🎯" label="Win Rate" value={fmtPct(acc.win_rate, false)} sub={`${acc.wins}W / ${acc.losses}L · PF ${acc.profit_factor ? fmtNum(acc.profit_factor) : '—'}`} />
      </section>

      {view === 'backtest' ? (
        <div className="card"><Backtest symbols={symbols} interval={state.settings.interval} toast={toast} /></div>
      ) : (
        <>
          <section className="main-grid">
            <Watchlist markets={state.markets} selected={sym} onSelect={setSelected} positions={positionsMap} />
            <div className="card chart-card">
              <div className="card-head">
                <div className="chart-title">
                  <h3>{sym}</h3>
                  <span className="mono big">{fmtPrice(a?.price)}</span>
                  <Badge signal={a?.signal} />
                  <span className="muted small">{state.settings.interval} · RSI {a?.indicators.rsi} · ATR {a?.indicators.atr_pct}%</span>
                </div>
                <div className="legend small">
                  <span><i style={{ background: '#f5b84b' }} />EMA21</span><span><i style={{ background: '#7c6cff' }} />EMA50</span><span><i style={{ background: '#60a5fa' }} />BB</span>
                  {pos ? <button className="btn danger sm" disabled={busy} onClick={() => act(() => api('/api/trade', 'POST', { symbol: sym, side: 'SELL' }), `${sym} dijual`)}>Jual Manual</button>
                    : <button className="btn success sm" disabled={busy} onClick={() => act(() => api('/api/trade', 'POST', { symbol: sym, side: 'BUY' }), `${sym} dibeli`)}>Beli Manual</button>}
                </div>
              </div>
              <PriceChart data={candles} analysis={a} position={pos} />
            </div>
            <AnalysisPanel a={a} settings={state.settings} />
          </section>

          <section className="bottom-grid">
            <div className="card">
              <div className="tabs">
                <button className={tab === 'positions' ? 'active' : ''} onClick={() => setTab('positions')}>Posisi Terbuka <span className="count">{state.positions.length}</span></button>
                <button className={tab === 'trades' ? 'active' : ''} onClick={() => setTab('trades')}>Riwayat Trade <span className="count">{acc.total_trades}</span></button>
                <button className={tab === 'equity' ? 'active' : ''} onClick={() => setTab('equity')}>Kurva Equity</button>
                <div className="spacer" />
                <button className="btn ghost sm" onClick={() => confirm('Reset portofolio paper trading?') && act(() => api('/api/reset', 'POST'), 'Portofolio direset')}>↺ Reset</button>
              </div>
              <div className="table-wrap">
                {tab === 'positions' && <PositionsTable positions={state.positions} onClose={(s) => act(() => api('/api/trade', 'POST', { symbol: s, side: 'SELL' }), `${s} dijual`)} />}
                {tab === 'trades' && <TradesTable trades={state.trades} />}
                {tab === 'equity' && <div style={{ height: 260 }}>{state.equity_curve.length > 1 ? <EquityChart points={state.equity_curve} /> : <div className="empty">Data equity sedang dikumpulkan…</div>}</div>}
              </div>
            </div>
            <div className="card">
              <div className="card-head"><h3>Aktivitas Bot</h3><span className="muted small">Update {fmtClock(state.updated_at)}</span></div>
              <Logs logs={state.logs} />
            </div>
          </section>
        </>
      )}
      <footer className="muted tiny">⚠ Simulasi paper trading untuk edukasi — bukan nasihat keuangan. Performa masa lalu tidak menjamin hasil masa depan.</footer>
      {showSettings && <SettingsModal settings={state.settings} presets={state.presets} onClose={() => setShowSettings(false)} toast={toast} />}
      {toastView}
    </div>
  )
}
