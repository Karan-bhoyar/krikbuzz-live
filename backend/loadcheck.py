import asyncio, json, sys, time
import httpx, websockets

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8000"
CLIENTS, SECONDS = 50, 30


async def main():
    balls = httpx.get(f"{BASE}/api/matches/demo/balls?since=0", timeout=30).json()["balls"]
    since = balls[-1]["seq"] if balls else 0
    url = BASE.replace("http", "ws", 1) + f"/ws?matchId=demo&since={since}"
    sockets = await asyncio.gather(*(websockets.connect(url) for _ in range(CLIENTS)))
    ready = time.monotonic()
    seen = [{} for _ in sockets]

    async def listen(ws, got):
        while time.monotonic() - ready < SECONDS:
            try:
                msg = json.loads(await asyncio.wait_for(ws.recv(), 5))
            except asyncio.TimeoutError:
                continue
            if msg["type"] == "ball":
                got[msg["seq"]] = time.monotonic()

    await asyncio.gather(*(listen(ws, got) for ws, got in zip(sockets, seen)))
    await asyncio.gather(*(ws.close() for ws in sockets))

    end = min(max(got, default=since) for got in seen)
    expected = range(since + 1, end + 1)
    missed = sum(seq not in got for got in seen for seq in expected)
    spreads = [max(g[s] for g in seen) - min(g[s] for g in seen)
               for s in expected
               if all(s in g for g in seen) and min(g[s] for g in seen) > ready + 1]
    print(f"clients={CLIENTS} balls={len(expected)} missed={missed}")
    print(f"slowest gap between first and last client: {max(spreads, default=0):.3f}s")

asyncio.run(main())
