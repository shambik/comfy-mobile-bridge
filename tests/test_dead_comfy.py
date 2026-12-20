import unittest
from unittest.mock import AsyncMock, patch

import httpx

import backend.worker as worker_module
from backend.worker import COMFY_REFUSED_DEAD_SECONDS, QueueWorker, RefusalClock

REFUSED = httpx.ConnectError("All connection attempts failed")


class DeadComfyTests(unittest.IsolatedAsyncioTestCase):
    """Issue #123: a ComfyUI that refuses every connection mid-job is dead even when its process is still there."""

    def worker(self, queue_error):
        worker = QueueWorker()
        worker.comfy.queue = AsyncMock(side_effect=queue_error)
        worker.comfy.ready = AsyncMock(return_value=False)
        worker.comfy.discovered_pid = lambda: 24920   # the leftover process of f793f4d9
        return worker

    def test_clock_counts_only_unbroken_refusals(self):
        clock = RefusalClock()
        with patch.object(worker_module.time, "monotonic", side_effect=[100.0, 130.0, 140.0, 150.0]):
            self.assertEqual(clock.note(True), 0.0)
            self.assertEqual(clock.note(True), 30.0)
            self.assertEqual(clock.note(False), 0.0)   # one answer (or a timeout) starts the count again
            self.assertEqual(clock.note(True), 0.0)
            self.assertEqual(clock.note(True), 10.0)

    async def test_lingering_process_that_refuses_for_a_minute_fails_the_job(self):
        worker = self.worker(REFUSED)
        clock = RefusalClock()
        clock.since = worker_module.time.monotonic() - COMFY_REFUSED_DEAD_SECONDS - 1
        with self.assertRaisesRegex(RuntimeError, "refused every connection .* process 24920 is still there"):
            await worker._check_comfy_refusals("prompt-1", REFUSED, clock)
        self.assertTrue(worker.crash_restart_pending)   # ComfyUI is restarted before the next job

    async def test_refusals_under_a_minute_keep_waiting(self):
        worker = self.worker(REFUSED)
        clock = RefusalClock()
        await worker._check_comfy_refusals("prompt-1", REFUSED, clock)
        clock.since -= COMFY_REFUSED_DEAD_SECONDS - 5
        await worker._check_comfy_refusals("prompt-1", REFUSED, clock)
        self.assertFalse(worker.crash_restart_pending)

    async def test_a_busy_comfy_that_times_out_is_never_declared_dead(self):
        worker = self.worker(httpx.ReadTimeout("queue timed out"))
        clock = RefusalClock()
        clock.since = worker_module.time.monotonic() - 3600
        await worker._check_comfy_refusals("prompt-1", httpx.ReadTimeout("history timed out"), clock)
        self.assertIsNone(clock.since)
        self.assertFalse(worker.crash_restart_pending)

    async def test_an_answering_queue_is_not_a_refusal(self):
        worker = self.worker(None)
        worker.comfy.queue = AsyncMock(return_value={"queue_running": [[1, "prompt-1"]], "queue_pending": []})
        clock = RefusalClock()
        clock.since = worker_module.time.monotonic() - 3600
        await worker._check_comfy_refusals("prompt-1", REFUSED, clock)
        self.assertIsNone(clock.since)

    async def test_crash_restart_stops_and_starts_comfy_before_the_next_job(self):
        worker = QueueWorker()
        worker.crash_restart_pending = True
        calls = []
        worker.comfy.shutdown = AsyncMock(side_effect=lambda: calls.append("shutdown"))
        worker.comfy.ensure_started = AsyncMock(side_effect=lambda: calls.append("start"))
        worker.reconcile = AsyncMock()

        def take_next():
            calls.append("take")
            worker.stopping = True
            return ("job", {"id": "next"})

        worker.take_next = take_next
        worker._execute_job = AsyncMock()
        await worker.loop()
        self.assertEqual(calls, ["shutdown", "start", "take"])
        self.assertFalse(worker.crash_restart_pending)


if __name__ == "__main__":
    unittest.main()
