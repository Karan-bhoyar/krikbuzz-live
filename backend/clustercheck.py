import asyncio, json, time
import httpx, websockets


async def main():
    balls = httpx.get("http://localhost:8000/api/matches/demo/balls?since=0&limit=1").json()["balls"]
    since = balls[-1]["seq"]
    urls = [f"ws://localhost:{8000 + i % 2}/ws?matchId=demo&since={since}" for i in range(50)]
    sockets = await asyncio.gather(*(websockets.connect(u) for u in urls))
    end = time.monotonic() + 30

    async def listen(ws):
        seqs = []
        while time.monotonic() < end:
            try:
                msg = json.loads(await asyncio.wait_for(ws.recv(), 2))
            except asyncio.TimeoutError:
                continue
            if msg["type"] == "ball":
                seqs.append(msg["seq"])
        await ws.close()
        return seqs

    got = await asyncio.gather(*(listen(ws) for ws in sockets))
    last = min(max(s, default=since) for s in got)
    want = list(range(since + 1, last + 1))
    bad = sum([x for x in s if x <= last] != want for s in got)
    print(f"servers=2 clients=50 balls={len(want)} bad_clients={bad}")

asyncio.run(main())
