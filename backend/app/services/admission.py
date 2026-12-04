"""Process-local FIFO admission for bounded asynchronous workloads."""

import asyncio
import math
from collections import deque
from contextlib import asynccontextmanager
from typing import AsyncIterator


class AdmissionBusyError(RuntimeError):
    """A retryable capacity or queue timeout response for a future HTTP 503."""


class AdmissionController:
    """Keep active work and waiting requests within explicit limits."""

    def __init__(
        self, max_active: int = 4, max_waiting: int = 8,
        wait_timeout: float = 30.0,
    ) -> None:
        if (
            type(max_active) is not int or max_active < 1
            or type(max_waiting) is not int or max_waiting < 0
            or type(wait_timeout) not in (int, float)
            or not math.isfinite(wait_timeout) or wait_timeout <= 0
        ):
            raise ValueError("Invalid admission policy.")
        self.max_active = max_active
        self.max_waiting = max_waiting
        self.wait_timeout = wait_timeout
        self._active = 0
        self._waiting: deque[asyncio.Future[None]] = deque()
        self._lock = asyncio.Lock()

    @property
    def counts(self) -> tuple[int, int]:
        """Expose active and waiting counts for offline checks and metrics."""
        return self._active, len(self._waiting)

    async def _acquire(self) -> None:
        loop = asyncio.get_running_loop()
        async with self._lock:
            if self._active < self.max_active and not self._waiting:
                self._active += 1
                return
            if len(self._waiting) >= self.max_waiting:
                raise AdmissionBusyError("Document service is busy.")
            waiter: asyncio.Future[None] = loop.create_future()
            self._waiting.append(waiter)
        try:
            await asyncio.wait_for(waiter, timeout=self.wait_timeout)
        except (asyncio.CancelledError, TimeoutError) as exc:
            async with self._lock:
                if waiter.done() and not waiter.cancelled():
                    self._transfer_locked()
                else:
                    try:
                        self._waiting.remove(waiter)
                    except ValueError:
                        pass
            if isinstance(exc, TimeoutError):
                raise AdmissionBusyError("Document admission timed out.") from None
            raise

    def _transfer_locked(self) -> None:
        """Transfer an active slot to the oldest live waiter or release it."""
        while self._waiting:
            waiter = self._waiting.popleft()
            if not waiter.done():
                waiter.set_result(None)
                return
        self._active -= 1

    async def _release(self) -> None:
        async with self._lock:
            self._transfer_locked()

    @asynccontextmanager
    async def slot(self) -> AsyncIterator[None]:
        """Own capacity throughout the full document operation."""
        await self._acquire()
        try:
            yield
        finally:
            await self._release()
