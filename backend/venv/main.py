import httpx
import numpy as np
import pandas as pd
from datetime import datetime, timezone
from typing import Optional
from contextlib import asynccontextmanager
from fastapi import FastAPI, Query, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from sqlmodel import Field, Session, SQLModel, create_engine, select  # type: ignore
try:
    # importlib used to avoid static analysis import warnings when package
    # isn't installed in the environment.
    import importlib

    _mod = importlib.import_module("apscheduler.schedulers.asyncio")
    AsyncIOScheduler = getattr(_mod, "AsyncIOScheduler", None)
except Exception:  # fallback when apscheduler not installed in this environment
    AsyncIOScheduler = None

DATABASE_URL = "sqlite:///./crypto.db"
engine = create_engine(DATABASE_URL, echo=False)


class MarketData(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    symbol: str
    name: str
    price: float
    volume: float
    market_cap: float
    price_change_24h: float
    rank: int
    timestamp: str


class StrategyResult(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    symbol: str
    name: str
    signal: str
    reason: str
    price: float
    price_change_24h: float
    momentum: float
    timestamp: str


async def fetch_and_store():
    url = "https://api.coingecko.com/api/v3/coins/markets"
    params = {
        "vs_currency": "usd",
        "order": "market_cap_desc",
        "per_page": 10,
        "page": 1,
        "sparkline": False,
        "price_change_percentage": "24h",
    }
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.get(url, params=params)
            resp.raise_for_status()
            coins = resp.json()
        now = datetime.now(timezone.utc).isoformat()
        with Session(engine) as session:
            for i, c in enumerate(coins):
                row = MarketData(
                    symbol=c["symbol"].upper(),
                    name=c["name"],
                    price=float(c.get("current_price") or 0),
                    volume=float(c.get("total_volume") or 0),
                    market_cap=float(c.get("market_cap") or 0),
                    price_change_24h=float(c.get("price_change_percentage_24h") or 0),
                    rank=i + 1,
                    timestamp=now,
                )
                session.add(row)
            session.commit()
        print(f"[{now}] Stored {len(coins)} coins.")
    except Exception as e:
        print(f"Fetch error: {e}")


if AsyncIOScheduler is None:
    class _DummyScheduler:
        def add_job(self, *a, **k):
            print("Scheduler not available: job not scheduled")

        def start(self):
            print("Scheduler not available: start skipped")

        def shutdown(self):
            print("Scheduler not available: shutdown skipped")

    scheduler = _DummyScheduler()
else:
    scheduler = AsyncIOScheduler()


@asynccontextmanager
async def lifespan(app: FastAPI):
    SQLModel.metadata.create_all(engine)
    await fetch_and_store()
    scheduler.add_job(fetch_and_store, "interval", minutes=5)
    scheduler.start()
    yield
    scheduler.shutdown()


app = FastAPI(title="Crypto Analytics API", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


def get_latest_rows(session: Session) -> list:
    all_rows = session.exec(
        select(MarketData).order_by(MarketData.id.desc())
    ).all()
    seen = set()
    result = []
    for r in all_rows:
        if r.symbol not in seen:
            seen.add(r.symbol)
            result.append(r)
    return result


@app.get("/markets")
async def get_markets():
    with Session(engine) as session:
        rows = get_latest_rows(session)
    if not rows:
        raise HTTPException(status_code=404, detail="No market data yet.")
    return [
        {
            "symbol": r.symbol,
            "name": r.name,
            "price": r.price,
            "volume": r.volume,
            "market_cap": r.market_cap,
            "price_change_24h": r.price_change_24h,
            "rank": r.rank,
            "timestamp": r.timestamp,
        }
        for r in sorted(rows, key=lambda x: x.rank)
    ]


@app.get("/prices")
async def get_price(symbol: str = Query(..., description="Coin symbol e.g. BTC")):
    sym = symbol.upper()
    with Session(engine) as session:
        row = session.exec(
            select(MarketData)
            .where(MarketData.symbol == sym)
            .order_by(MarketData.id.desc())
        ).first()
    if not row:
        raise HTTPException(status_code=404, detail=f"{sym} not found.")
    return {
        "symbol": row.symbol,
        "name": row.name,
        "price": row.price,
        "volume": row.volume,
        "price_change_24h": row.price_change_24h,
        "timestamp": row.timestamp,
    }


@app.get("/history")
async def get_history(
    symbol: str = Query(..., description="Coin symbol e.g. BTC"),
    limit: int = Query(100, ge=1, le=500),
):
    sym = symbol.upper()
    with Session(engine) as session:
        rows = session.exec(
            select(MarketData)
            .where(MarketData.symbol == sym)
            .order_by(MarketData.id.desc())
            .limit(limit)
        ).all()
    if not rows:
        raise HTTPException(status_code=404, detail=f"No history for {sym}.")
    return [
        {
            "symbol": r.symbol,
            "price": r.price,
            "volume": r.volume,
            "price_change_24h": r.price_change_24h,
            "timestamp": r.timestamp,
        }
        for r in reversed(rows)
    ]


@app.post("/refresh")
async def refresh_market():
    await fetch_and_store()
    return {"status": "ok", "message": "Market data refreshed."}


@app.get("/analytics")
async def get_analytics():
    with Session(engine) as session:
        rows = get_latest_rows(session)
    if not rows:
        raise HTTPException(status_code=404, detail="No data available.")

    df = pd.DataFrame([
        {
            "symbol": r.symbol,
            "name": r.name,
            "price": r.price,
            "volume": r.volume,
            "market_cap": r.market_cap,
            "price_change_24h": r.price_change_24h,
            "rank": r.rank,
        }
        for r in rows
    ])

    df["volume_rank"] = df["volume"].rank(ascending=False).astype(int)
    df["momentum"] = df["price_change_24h"].apply(lambda x: round(x * 1.5, 4))

    def get_trend(chg):
        if chg > 3:
            return "Strong Uptrend"
        elif chg > 0:
            return "Uptrend"
        elif chg > -3:
            return "Downtrend"
        else:
            return "Strong Downtrend"

    df["trend"] = df["price_change_24h"].apply(get_trend)
    result = df.sort_values("rank").to_dict(orient="records")
    return result


def moving_average_strategy(rows_by_symbol: dict) -> list:
    results = []
    for symbol, rows in rows_by_symbol.items():
        prices = np.array([r.price for r in rows])
        chg_24h = rows[-1].price_change_24h

        if len(prices) < 3:
            if chg_24h > 2.0:
                signal = "BUY"
                reason = f"24h momentum +{chg_24h:.2f}% above BUY threshold (+2%)"
            elif chg_24h < -2.0:
                signal = "SELL"
                reason = f"24h momentum {chg_24h:.2f}% below SELL threshold (-2%)"
            else:
                signal = "HOLD"
                reason = f"24h momentum {chg_24h:.2f}% within neutral range"
            momentum = round(chg_24h, 4)
        else:
            short_window = max(2, len(prices) // 3)
            short_ma = float(np.mean(prices[-short_window:]))
            long_ma = float(np.mean(prices))
            momentum = round(((short_ma - long_ma) / long_ma) * 100, 4)

            if short_ma > long_ma * 1.001:
                signal = "BUY"
                reason = f"Short MA {short_ma:.2f} > Long MA {long_ma:.2f} (upward crossover)"
            elif short_ma < long_ma * 0.999:
                signal = "SELL"
                reason = f"Short MA {short_ma:.2f} < Long MA {long_ma:.2f} (downward crossover)"
            else:
                signal = "HOLD"
                reason = f"Short MA {short_ma:.2f} ~ Long MA {long_ma:.2f} (no crossover)"

        results.append({
            "symbol": symbol,
            "name": rows[-1].name,
            "signal": signal,
            "reason": reason,
            "price": rows[-1].price,
            "price_change_24h": chg_24h,
            "momentum": momentum,
        })
    return results


@app.post("/strategy/run")
async def run_strategy():
    with Session(engine) as session:
        all_rows = session.exec(
            select(MarketData).order_by(MarketData.id.asc())
        ).all()

        if not all_rows:
            raise HTTPException(
                status_code=404,
                detail="No market data found. Click Refresh first."
            )

        groups = {}
        for r in all_rows:
            groups.setdefault(r.symbol, []).append(r)

        signals = moving_average_strategy(groups)
        now = datetime.now(timezone.utc).isoformat()

        for s in signals:
            session.add(StrategyResult(
                symbol=s["symbol"],
                name=s["name"],
                signal=s["signal"],
                reason=s["reason"],
                price=s["price"],
                price_change_24h=s["price_change_24h"],
                momentum=s["momentum"],
                timestamp=now,
            ))
        session.commit()

    return {"status": "ok", "results": signals}


@app.get("/strategy/results")
async def get_strategy_results():
    with Session(engine) as session:
        all_rows = session.exec(
            select(StrategyResult).order_by(StrategyResult.id.desc())
        ).all()

    seen = set()
    results = []
    for r in all_rows:
        if r.symbol not in seen:
            seen.add(r.symbol)
            results.append({
                "symbol": r.symbol,
                "name": r.name,
                "signal": r.signal,
                "reason": r.reason,
                "price": r.price,
                "price_change_24h": r.price_change_24h,
                "momentum": r.momentum,
                "timestamp": r.timestamp,
            })

    if not results:
        raise HTTPException(
            status_code=404,
            detail="No strategy results yet. Run strategy first."
        )