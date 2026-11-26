from __future__ import annotations

import asyncio
import json
import logging
from collections import defaultdict
from collections.abc import AsyncIterator, Callable
from concurrent.futures import ThreadPoolExecutor
from typing import Any

import redis

from app.config import Settings

logger = logging.getLogger(__name__)
QUEUE_KEY = "autottvideo:tasks"


class TaskQueue:
    """Task queue supporting Redis (Docker/distributed) and in-process fallback (desktop/tests)."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="autott-worker")
        self._subscribers: dict[str, set[asyncio.Queue[dict[str, Any]]]] = defaultdict(set)
        self._redis_client: redis.Redis | None = None
        if settings.redis_url.strip():
            self._redis_client = redis.Redis.from_url(settings.redis_url.strip(), decode_responses=True)

    @property
    def uses_redis(self) -> bool:
        return self._redis_client is not None

    def enqueue(self, task_type: str, payload: dict[str, Any], inline_handler: Callable[[dict[str, Any]], None] | None = None) -> None:
        message = {"type": task_type, "payload": payload}
        if self._redis_client is not None:
            self._redis_client.rpush(QUEUE_KEY, json.dumps(message))
            return
        if inline_handler is not None:
            self._executor.submit(self._run_safely, inline_handler, message)

    @staticmethod
    def _run_safely(handler: Callable[[dict[str, Any]], None], message: dict[str, Any]) -> None:
        try:
            handler(message)
        except Exception:
            logger.exception("Background task failed: %s", message)

    def publish_progress(self, project_id: str, event: dict[str, Any]) -> None:
        channel = f"project:{project_id}"
        if self._redis_client is not None:
            try:
                self._redis_client.publish(channel, json.dumps(event))
            except Exception:
                logger.warning("Failed to publish progress to Redis", exc_info=True)
        for q in list(self._subscribers.get(project_id, set())):
            try:
                q.put_nowait(event)
            except asyncio.QueueFull:
                pass

    async def subscribe_progress(self, project_id: str) -> AsyncIterator[dict[str, Any]]:
        if self._redis_client is not None:
            # Poll pubsub non-blocking in async generator
            pubsub = self._redis_client.pubsub()
            pubsub.subscribe(f"project:{project_id}")
            try:
                while True:
                    msg = pubsub.get_message(ignore_subscribe_messages=True, timeout=0.5)
                    if msg and msg.get("data"):
                        yield json.loads(str(msg["data"]))
                    await asyncio.sleep(0.15)
            finally:
                pubsub.close()
        else:
            q: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=100)
            self._subscribers[project_id].add(q)
            try:
                while True:
                    event = await q.get()
                    yield event
            finally:
                self._subscribers[project_id].discard(q)

    def shutdown(self) -> None:
        self._executor.shutdown(wait=False)
        if self._redis_client is not None:
            self._redis_client.close()
