import React, { useEffect, useRef } from 'react'
import { createChart, CrosshairMode, LineStyle } from 'lightweight-charts'

const base = (el) => ({
  width: el.clientWidth,
  height: el.clientHeight,
  layout: { background: { color: 'transparent' }, textColor: '#8b93a7', fontFamily: 'Inter, sans-serif' },
  grid: { vertLines: { color: 'rgba(255,255,255,0.04)' }, horzLines: { color: 'rgba(255,255,255,0.04)' } },
  rightPriceScale: { borderColor: 'rgba(255,255,255,0.08)' },
  timeScale: { borderColor: 'rgba(255,255,255,0.08)', timeVisible: true, secondsVisible: false },
  crosshair: { mode: CrosshairMode.Normal },
  localization: { timeFormatter: (t) => new Date(t * 1000).toLocaleString('id-ID', { day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit' }) },
})

function useResize(ref, chartRef) {
  useEffect(() => {
    const ro = new ResizeObserver(() => {
      if (chartRef.current && ref.current) chartRef.current.applyOptions({ width: ref.current.clientWidth, height: ref.current.clientHeight })
    })
    ro.observe(ref.current)
    return () => ro.disconnect()
  }, [])
}

export function PriceChart({ data, analysis, position }) {
  const el = useRef(null)
  const chart = useRef(null)
  const s = useRef({})
  const lines = useRef([])
  const lastSym = useRef(null)

  useEffect(() => {
    const c = createChart(el.current, base(el.current))
    chart.current = c
    s.current.candle = c.addCandlestickSeries({
      upColor: '#16c784', downColor: '#ea3943', borderVisible: false, wickUpColor: '#16c784', wickDownColor: '#ea3943',
    })
    s.current.vol = c.addHistogramSeries({ priceFormat: { type: 'volume' }, priceScaleId: 'vol' })
    c.priceScale('vol').applyOptions({ scaleMargins: { top: 0.82, bottom: 0 } })
    s.current.e21 = c.addLineSeries({ color: '#f5b84b', lineWidth: 1, priceLineVisible: false, lastValueVisible: false })
    s.current.e50 = c.addLineSeries({ color: '#7c6cff', lineWidth: 1, priceLineVisible: false, lastValueVisible: false })
    const bb = { color: 'rgba(96,165,250,0.35)', lineWidth: 1, lineStyle: LineStyle.Dashed, priceLineVisible: false, lastValueVisible: false }
    s.current.bu = c.addLineSeries(bb)
    s.current.bl = c.addLineSeries(bb)
    return () => c.remove()
  }, [])
  useResize(el, chart)

  useEffect(() => {
    if (!data?.candles?.length) return
    const cs = data.candles
    const prec = cs[cs.length - 1].c >= 1 ? 2 : cs[cs.length - 1].c >= 0.01 ? 5 : 8
    s.current.candle.applyOptions({ priceFormat: { type: 'price', precision: prec, minMove: 1 / 10 ** prec } })
    s.current.candle.setData(cs.map((c) => ({ time: c.t, open: c.o, high: c.h, low: c.l, close: c.c })))
    s.current.vol.setData(cs.map((c) => ({ time: c.t, value: c.v, color: c.c >= c.o ? 'rgba(22,199,132,0.35)' : 'rgba(234,57,67,0.35)' })))
    const ln = (arr) => cs.map((c, i) => (arr[i] == null ? { time: c.t } : { time: c.t, value: arr[i] }))
    s.current.e21.setData(ln(data.ema21))
    s.current.e50.setData(ln(data.ema50))
    s.current.bu.setData(ln(data.bb_upper))
    s.current.bl.setData(ln(data.bb_lower))
    s.current.candle.setMarkers(
      (data.markers || []).map((m) => ({
        time: m.t,
        position: m.side === 'BUY' ? 'belowBar' : 'aboveBar',
        color: m.side === 'BUY' ? '#16c784' : m.pnl > 0 ? '#60a5fa' : '#ea3943',
        shape: m.side === 'BUY' ? 'arrowUp' : 'arrowDown',
        text: m.side === 'BUY' ? 'BUY' : `SELL ${m.pnl >= 0 ? '+' : ''}${m.pnl?.toFixed(1)}`,
      }))
    )
    if (lastSym.current !== data.symbol + data.interval) {
      chart.current.timeScale().fitContent()
      lastSym.current = data.symbol + data.interval
    }
  }, [data])

  useEffect(() => {
    const ser = s.current.candle
    lines.current.forEach((l) => ser.removePriceLine(l))
    lines.current = []
    const add = (price, color, title, style = LineStyle.Dotted) =>
      lines.current.push(ser.createPriceLine({ price, color, lineWidth: 1, lineStyle: style, axisLabelVisible: true, title }))
    analysis?.zones?.demand?.slice(0, 2).forEach((z) => add((z.low + z.high) / 2, 'rgba(22,199,132,0.7)', 'Demand'))
    analysis?.zones?.supply?.slice(0, 2).forEach((z) => add((z.low + z.high) / 2, 'rgba(234,57,67,0.7)', 'Supply'))
    if (position) {
      add(position.entry, '#e5e7eb', 'Entry', LineStyle.Solid)
      add(position.sl, '#ea3943', 'SL', LineStyle.Dashed)
      add(position.tp, '#16c784', 'TP', LineStyle.Dashed)
    }
  }, [analysis, position, data])

  return <div ref={el} className="chart" />
}

export function EquityChart({ points, height = '100%' }) {
  const el = useRef(null)
  const chart = useRef(null)
  const ser = useRef(null)
  useEffect(() => {
    const c = createChart(el.current, { ...base(el.current), handleScroll: false, handleScale: false })
    chart.current = c
    ser.current = c.addAreaSeries({
      lineColor: '#7c6cff', topColor: 'rgba(124,108,255,0.35)', bottomColor: 'rgba(124,108,255,0.0)', lineWidth: 2,
    })
    return () => c.remove()
  }, [])
  useResize(el, chart)
  useEffect(() => {
    if (!points?.length) return
    const seen = new Map()
    points.forEach((p) => seen.set(p.t, p.v))
    ser.current.setData([...seen.entries()].sort((a, b) => a[0] - b[0]).map(([t, v]) => ({ time: t, value: v })))
    chart.current.timeScale().fitContent()
  }, [points])
  return <div ref={el} className="chart" style={{ height }} />
}
