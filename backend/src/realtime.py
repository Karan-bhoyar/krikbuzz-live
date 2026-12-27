import asyncio
import json
import os
import time
import uuid
from collections import defaultdict

CHANNEL = "krikbuzz:events"
LEADER = "krikbuzz:leader"
WATCHING = "krikbuzz:watching"
LEAD = ("local o=redis.call('GET',KEYS[1]) "
        "if not o or o==ARGV[1] then redis.call('SET',KEYS[1],ARGV[1],'PX',6000) return 1 end return 0")
LIMIT = ("redis.call('ZREMRANGEBYSCORE',KEYS[1],0,ARGV[1]-10000) "
         "if redis.call('ZCARD',KEYS[1])>=5 then return 0 end "
         "redis.call('ZADD',KEYS[1],ARGV[1],ARGV[2]) redis.call('PEXPIRE',KEYS[1],10000) return 1")


class MatchHub:
    def __init__(self):
        self.clients: dict[str, set[asyncio.Queue]] = defaultdict(set)
        self.lock = asyncio.Lock()
        self.redis = None
        self.tasks = []
        self.node = uuid.uuid4().hex
        self.remote_watching = False
        self.on_event = None

    async def start(self):
        url = os.getenv("REDIS_URL")
        if not url:
            return
        import redis.asyncio as redis
        self.redis = redis.from_url(url, decode_responses=True, socket_connect_timeout=3)
        self.tasks = [asyncio.create_task(self.listen()),
                      asyncio.create_task(self.presence())]

    async def stop(self):
        for task in self.tasks:
            task.cancel()
        await asyncio.gather(*self.tasks, return_exceptions=True)
        if self.redis:
            await self.redis.aclose()

    async def listen(self):
        while True:
            try:
                async with self.redis.pubsub() as pubsub:
                    await pubsub.subscribe(CHANNEL)
                    while True:
                        msg = await pubsub.get_message(ignore_subscribe_messages=True, timeout=1.0)
                        if msg:
                            data = json.loads(msg["data"])
                            await self.deliver(data["match"], data["event"])
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                print("Redis listener:", type(exc).__name__)
                await asyncio.sleep(1)

    async def presence(self):
        while True:
            try:
                if any(self.clients.values()):
                    await self.redis.set(WATCHING, 1, ex=10)
                self.remote_watching = bool(await self.redis.exists(WATCHING))
            except Exception:
                self.remote_watching = False
            await asyncio.sleep(3)

    def has_watchers(self) -> bool:
        return any(self.clients.values()) or self.remote_watching

    async def is_leader(self) -> bool:
        if not self.redis:
            return True
        try:
            return bool(await self.redis.eval(LEAD, 1, LEADER, self.node))
        except Exception:
            return True   # Redis down: keep the match live

    async def allow(self, user_id) -> bool:
        now = int(time.time() * 1000)
        return bool(await self.redis.eval(LIMIT, 1, f"krikbuzz:chat:{user_id}", now, uuid.uuid4().hex))

    async def subscribe(self, match_id: str) -> asyncio.Queue:
        queue = asyncio.Queue()
        async with self.lock:
            self.clients[match_id].add(queue)
        return queue

    async def unsubscribe(self, match_id: str, queue: asyncio.Queue):
        async with self.lock:
            self.clients[match_id].discard(queue)

    async def publish(self, match_id: str, event: dict):
        if self.redis:
            try:
                await self.redis.publish(CHANNEL, json.dumps({"match": match_id, "event": event}))
                return
            except Exception as exc:
                print("Redis publish:", type(exc).__name__)
        await self.deliver(match_id, event)

    async def deliver(self, match_id: str, event: dict):
        if self.on_event:
            self.on_event(event)
        async with self.lock:
            queues = list(self.clients[match_id])
        for queue in queues:
            queue.put_nowait(event)


hub = MatchHub()
