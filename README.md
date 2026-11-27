# AutoTrader — Bot Trading Crypto Otomatis Berbasis Demand

Paper trading bot (uang virtual, data **real-time Binance**) dengan analisis teknikal + demand/order flow, beli & jual otomatis, manajemen risiko, backtest, dan dashboard web.

## Menjalankan

```bash
./run.sh            # buka http://127.0.0.1:8800
```

Mode development (hot reload UI):
```bash
cd backend && .venv/bin/uvicorn app.main:app --port 8800 --reload
cd frontend && npm run dev     # http://localhost:5173
```
`SIMULATE=1` memaksa data simulasi (offline). Jika Binance tidak terjangkau, engine otomatis pindah ke simulasi dan kembali ke data real saat koneksi pulih.

## Cara bot mengambil keputusan

Setiap `loop_seconds` bot menghitung **skor −100..+100** per pair dari 9 faktor berbobot:

| Grup | Faktor | Bobot | Logika |
|---|---|---|---|
| Teknikal | Tren EMA 21/50/200 | 18% | Struktur tren + slope EMA50 |
| | MACD | 14% | Histogram, akselerasi, crossover baru |
| | RSI 14 | 10% | Oversold = bullish, overbought = bearish |
| | Bollinger %B | 6% | Mean reversion |
| Demand | Taker Buy Flow | 14% | % volume dari market buy agresif (5 candle) |
| | Order Book Imbalance | 14% | Bid vs ask dalam ±1% harga |
| | OBV | 10% | Akumulasi vs distribusi |
| | Lonjakan volume | 4% | Volume vs rata-rata 20, arah candle |
| | Zona Supply/Demand | 10% | Swing high/low ber-volume yang belum ditembus |

- **BUY** otomatis bila skor ≥ `buy_threshold` (scalping: 45), tren naik (filter tren), slot posisi tersedia, tidak cooldown, dan batas rugi harian belum tercapai. Kandidat dengan skor tertinggi didahulukan.
- **Ukuran posisi**: risiko 0,75% equity per trade (jarak SL), dibatasi 25% equity per posisi.

### Profil ⚡ Scalping (default) — ambil untung kecil tapi sering
1. **TP1 (untung kecil)** = maks(1×ATR, 0,4% bersih + biaya ±0,3%) → jual **50%** posisi.
2. Setelah TP1, stop loss sisa posisi digeser ke **break-even + biaya** → sisa posisi tidak bisa rugi.
3. Sisa posisi dikejar ke **TP akhir** (2×ATR) atau ditutup oleh **trailing stop** yang hanya mengunci profit bersih.
4. **Time exit**: posisi > 36 candle & sudah untung bersih → dijual untuk mengamankan profit.
5. **Stop loss** 2,5×ATR atau skor ≤ −45.

### Profil 🌊 Swing — target besar, jarang trade
SL 2×ATR, TP tunggal 3×ATR, trailing 1,5×ATR, timeframe 15m.

### Hasil tuning (data real Binance, 5 pair × 3000 candle, 27 Nov 2026)
| Konfigurasi | Rata-rata return | Win rate | Buy & hold |
|---|---|---|---|
| Scalping awal (skor 25, SL 1,5 ATR) | −5,2% | 38–58% | −2,4% |
| **Scalping final (skor 45, SL 2,5 ATR, partial 50%)** | **−0,08%** | **72%** | −2,4% |

Kesimpulan: biaya transaksi (±0,3% bolak-balik) adalah musuh utama scalping. Terlalu sering trade = rugi. Strategi final menjaga modal di pasar turun, tetapi **belum terbukti profit** — lakukan paper trading lebih lama sebelum memakai uang asli.
- Fee 0.1% dan slippage 0.05% disimulasikan. State disimpan di `backend/data/state.json`.

Semua parameter dapat diubah lewat tombol **⚙️ Pengaturan** di dashboard.

## Struktur
```
backend/app/
  market.py      data Binance publik + simulator fallback
  indicators.py  EMA, RSI, MACD, Bollinger, ATR, OBV
  analysis.py    scoring teknikal + demand + zona S/D
  risk.py        position sizing, SL/TP, trailing
  broker.py      paper broker (fee, slippage, statistik)
  engine.py      loop otomatis, persistence, broadcast WebSocket
  backtest.py    backtest strategi yang sama
  main.py        REST API + WebSocket + serve dashboard
frontend/src/    React dashboard (lightweight-charts)
```

## Langkah ke live trading (belum diaktifkan)
Ganti `PaperBroker` dengan broker yang memanggil API order Binance (signed request, API key **tanpa izin withdraw**), uji dulu di Binance Spot Testnet, dan backtest/paper trade minimal beberapa minggu.

> ⚠ Edukasi, bukan nasihat keuangan. Tidak ada strategi yang menjamin profit.
