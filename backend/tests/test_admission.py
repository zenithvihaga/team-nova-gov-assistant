"""Deterministic tests for FIFO document admission and slot ownership."""

import asyncio

import pytest

from app.services.admission import AdmissionBusyError, AdmissionController


def test_four_active_eight_waiting_and_thirteenth_rejected() -> None:
    """Enforce the approved 4+8 process-local document capacity."""
    async def run() -> None:
        controller = AdmissionController()
        gates = [asyncio.Event() for _ in range(12)]
        entered = [asyncio.Event() for _ in range(12)]

        async def work(index: int) -> None:
            async with controller.slot():
                entered[index].set()
                await gates[index].wait()

        tasks = [asyncio.create_task(work(i)) for i in range(12)]
        for event in entered[:4]:
            await event.wait()
        while controller.counts != (4, 8):
            await asyncio.sleep(0)
        with pytest.raises(AdmissionBusyError):
            async with controller.slot():
                pytest.fail("Thirteenth request was admitted")
        for gate in gates:
            gate.set()
        await asyncio.gather(*tasks)
        assert controller.counts == (0, 0)

    asyncio.run(run())


def test_fifo_and_cancellation_during_capacity_transfer() -> None:
    """Transfer each released slot to the oldest uncancelled waiter."""
    async def run() -> None:
        controller = AdmissionController(1, 3)
        gate = asyncio.Event()
        order: list[int] = []

        async def first() -> None:
            async with controller.slot():
                await gate.wait()

        async def waiting(index: int) -> None:
            async with controller.slot():
                order.append(index)

        owner = asyncio.create_task(first())
        while controller.counts != (1, 0):
            await asyncio.sleep(0)
        queued = [asyncio.create_task(waiting(i)) for i in (1, 2, 3)]
        while controller.counts != (1, 3):
            await asyncio.sleep(0)
        queued[1].cancel()
        with pytest.raises(asyncio.CancelledError):
            await queued[1]
        gate.set()
        await asyncio.gather(owner, queued[0], queued[2])
        assert order == [1, 3]
        assert controller.counts == (0, 0)

    asyncio.run(run())


def test_timeout_and_failure_release_capacity() -> None:
    """Remove expired waiters and release slots after worker exceptions."""
    async def run() -> None:
        controller = AdmissionController(1, 1, 0.01)
        async with controller.slot():
            with pytest.raises(AdmissionBusyError, match="timed out"):
                async with controller.slot():
                    pytest.fail("Timed-out request entered")
            assert controller.counts == (1, 0)
        with pytest.raises(RuntimeError):
            async with controller.slot():
                raise RuntimeError("synthetic failure")
        assert controller.counts == (0, 0)

    asyncio.run(run())


def test_cancel_after_transfer_passes_slot_to_next_waiter() -> None:
    """Cancellation after grant must pass ownership without leaking a slot."""
    async def run() -> None:
        controller = AdmissionController(1, 2)
        await controller._acquire()
        first = asyncio.create_task(controller._acquire())
        second = asyncio.create_task(controller._acquire())
        while controller.counts != (1, 2):
            await asyncio.sleep(0)
        await controller._release()
        first.cancel()
        with pytest.raises(asyncio.CancelledError):
            await first
        await second
        assert controller.counts == (1, 0)
        await controller._release()
        assert controller.counts == (0, 0)

    asyncio.run(run())


@pytest.mark.parametrize("kwargs", [
    {"max_active": 0}, {"max_active": True}, {"max_waiting": -1},
    {"max_waiting": False}, {"wait_timeout": 0}, {"wait_timeout": float("nan")},
])
def test_invalid_policy_rejected(kwargs: dict[str, object]) -> None:
    """Reject invalid policies including bool values masquerading as integers."""
    with pytest.raises(ValueError):
        AdmissionController(**kwargs)
