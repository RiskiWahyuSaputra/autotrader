import asyncio
import os
from contextlib import asynccontextmanager
from typing import Optional

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from .backtest import run_backtest
from .config import INTERVAL_SEC, Settings
from .engine import Engine
from .indicators import bollinger, ema

engine = Engine()


@asynccontextmanager
async def lifespan(app):
    task = asyncio.create_task(engine.run())
    yield
    task.cancel()
    engine.save()
    await engine.market.close()


app = FastAPI(title="AutoTrader", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


class TradeReq(BaseModel):
    symbol: str
    side: str
    amount_usdt: Optional[float] = None


class BacktestReq(BaseModel):
    symbol: str
    interval: Optional[str] = None
    limit: int = 1000


def _guard(fn, *a, **kw):
    try:
        return fn(*a, **kw)
    except ValueError as e:
        raise HTTPException(400, str(e))


@app.get("/api/state")
def state():
    return engine.snapshot()


@app.get("/api/candles/{symbol}")
async def candles(symbol: str, limit: int = 300):
    symbol = symbol.upper()
    cs = engine.candles.get(symbol)
    if not cs:
        try:
            cs = await engine.market.klines(symbol, engine.settings.interval, 300)
        except ValueError as e:
            raise HTTPException(400, str(e))
    closes = [c["c"] for c in cs]
    e21, e50 = ema(closes, 21), ema(closes, 50)
    _, bu, bl = bollinger(closes)
    sec = INTERVAL_SEC.get(engine.settings.interval, 300)
    first = cs[0]["t"] if cs else 0
    markers = []
    trades = [t for t in engine.broker.trades if t["symbol"] == symbol]
    for t in trades:
        markers.append({"t": int(t["opened_at"] // sec * sec), "side": "BUY", "price": t["entry"]})
        markers.append({"t": int(t["closed_at"] // sec * sec), "side": "SELL", "price": t["exit"],
                        "pnl": t["pnl"], "reason": t["exit_reason"]})
    pos = engine.broker.positions.get(symbol)
    if pos:
        markers.append({"t": int(pos["opened_at"] // sec * sec), "side": "BUY", "price": pos["entry"]})
    markers = sorted((m for m in markers if m["t"] >= first), key=lambda m: m["t"])
    n = min(limit, len(cs))
    sl = slice(len(cs) - n, len(cs))
    return {"symbol": symbol, "interval": engine.settings.interval, "candles": cs[sl],
            "ema21": e21[sl], "ema50": e50[sl], "bb_upper": bu[sl], "bb_lower": bl[sl], "markers": markers}


@app.post("/api/bot/start")
def start():
    engine.set_running(True)
    engine.wake()
    return {"running": True}


@app.post("/api/bot/stop")
def stop():
    engine.set_running(False)
    return {"running": False}


@app.post("/api/trade")
async def trade(req: TradeReq):
    sym, side = req.symbol.upper(), req.side.upper()
    if side == "BUY":
        pos = _guard(engine.open_position, sym, "Manual BUY", req.amount_usdt)
        res = {"ok": True, "position": pos}
    elif side == "SELL":
        res = {"ok": True, "trade": _guard(engine.close_position, sym, "Manual SELL")}
    else:
        raise HTTPException(400, "side harus BUY atau SELL")
    engine.save()
    await engine.broadcast()
    return res


@app.put("/api/settings")
async def put_settings(data: dict):
    _guard(engine.update_settings, data)
    return engine.snapshot()["settings"]


@app.post("/api/reset")
async def reset():
    engine.reset()
    await engine.broadcast()
    return {"ok": True}


@app.post("/api/backtest")
async def backtest(req: BacktestReq):
    s = Settings(**{**engine.settings.__dict__})
    if req.interval:
        _guard(s.update, {"interval": req.interval})
    try:
        cs = await engine.market.klines(req.symbol.upper(), s.interval, max(300, min(req.limit, 1000)))
    except ValueError as e:
        raise HTTPException(400, str(e))
    try:
        res = await asyncio.to_thread(run_backtest, req.symbol.upper(), cs, s)
    except ValueError as e:
        raise HTTPException(400, str(e))
    res["simulated"] = engine.market.simulated
    res["interval"] = s.interval
    return res


@app.websocket("/ws")
async def ws(websocket: WebSocket):
    await websocket.accept()
    engine.subscribers.add(websocket)
    try:
        await websocket.send_json(engine.snapshot())
        while True:
            await websocket.receive_text()
    except (WebSocketDisconnect, Exception):
        pass
    finally:
        engine.subscribers.discard(websocket)


DIST = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "frontend", "dist")
if os.path.isdir(DIST):
    app.mount("/", StaticFiles(directory=DIST, html=True), name="static")
