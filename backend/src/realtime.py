import asyncio
from collections import defaultdict
from fastapi import WebSocket

class MatchHub:
    def __init__(self):
        self.clients: dict[str, set[asyncio.Queue]] = defaultdict(set)
        self.lock = asyncio.Lock()

    async def subscribe(self, match_id: str) -> asyncio.Queue:
        queue = asyncio.Queue()
        async with self.lock:
            self.clients[match_id].add(queue)
        return queue

    async def unsubscribe(self, match_id: str, queue: asyncio.Queue):
        async with self.lock:
            self.clients[match_id].discard(queue)

    async def publish(self, match_id: str, event: dict):
        async with self.lock:
            queues = list(self.clients[match_id])
        for queue in queues:
            try:
                queue.put_nowait(event)
            except asyncio.QueueFull:
                pass

hub = MatchHub()
