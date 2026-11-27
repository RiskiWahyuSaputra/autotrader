# Hasil Riset Strategi (27 Nov 2026)

Data real Binance, 5 pair (BTC, ETH, SOL, BNB, XRP). Biaya: fee 0,1% + slippage 0,05% per sisi (±0,3% bolak-balik).
Validasi **train/test**: parameter dicari di paruh pertama data, diuji di paruh kedua.

| Eksperimen | Skrip | Hasil terbaik | Catatan |
|---|---|---|---|
| Scalping awal (skor 25) | `tune.py` | −5,2% | terlalu sering trade, biaya memakan profit |
| Scalping final (skor 45, SL 2,5 ATR, partial 50%) | `tune.py` | **−0,08%**, win 72% | preset default, menjaga modal |
| Mengejar win rate tinggi (TP kecil, SL jauh) | `winrate.py` | win 88% → −2,2% | win rate tinggi ≠ profit |
| Profit-first (SL ketat, TP/trailing lebar), 15m/1h/4h, 432 kombinasi | `tune3.py` | −0,06% / −0,17% | 0 kombinasi profit di train **dan** test |
| Donchian breakout long / long+short | `breakout.py` | 4h: +1,0% / −2,3% | tidak konsisten di data test |

Kondisi pasar periode uji: **bearish** (4h: altcoin −50%, 15m: −25%).

## Kesimpulan
- Belum ditemukan konfigurasi yang profit konsisten setelah biaya pada data ini.
- Yang terbukti: filter ketat (jarang trade) + manajemen risiko menjaga modal jauh lebih baik daripada buy & hold di pasar turun.
- Tuas terbesar berikutnya: **biaya** (maker order / diskon BNB) dan **filter rezim pasar**.

Jalankan ulang: `cd research && ../backend/.venv/bin/python tune3.py` (butuh internet, data di-cache ke `*.pkl`).
