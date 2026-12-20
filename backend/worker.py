import asyncio
import logging
import json
import re
import secrets
import shutil
import subprocess
import sys
import time
import uuid
from pathlib import Path

import httpx

from .comfy import (ComfyBusyError, ComfyCancellationError, ComfyClient,
                    find_video, gpu_sample, media_probe)
from .config import (AUDIOLOCK_NODE_DIR, AUDIO_VAE, CLIPPROJ_NODE_DIR, CLIPPROJ_PROJECTION,
                     CLIPPROJ_TEXT_ENCODER, FUSED_MAINODES_DIR, FUSED_MOTION_ADAPTER,
                     FUSED_SLA_MODEL, FUSED_SLA_NODE_DIR, FUSED_VIDEO_VAE,
                     FUSED_WORKFLOW_FILES, INPUT, LTX_MODEL_FILES, LTX_REFERENCE_FILES,
                     LOGS, MODELS, OMNI_FILES, PIKA_FILES, PIKA_TURBO4_FILES, REF2VA_MODEL, REF2VA_TURBO_LORA, SEQUENCES, PRISM_MODEL, SINGULARITY_FULL_MODEL,
                     SKIN_FILES, SKIN_MODELS, OUTPUT, TEMP, VISUAL_ENHANCER_CLI, visual_enhancer_ready)
from .db import (connect, get_job, get_sequence, historical_generation_seconds,
                 now_iso, update_job, update_running_job, update_sequence)
from .diagnostics import (JobTimeline, comfy_log_lines, host_snapshot, keep_samples,
                          log_offset, workflow_graph)
from .media import assemble_clips, extract_last_frame
from .reference_check import sheet_frames
from .library import finalize_completed_asset, resolve_asset_path
from .generation import pika_options, single_job_needs_memory_nodes
from .reference_prep import prepare_reference
from .spill_rules import SHORT_JOB_SECONDS, SpillWatch, StepClock, rule_cancel_reason, step_limit
from .video_edit import H3_EDIT, edit_workflow
from .post_process import (H3_DETAIL, VISUAL_ENHANCER_TIMEOUT_SECONDS, chunk_cut_command, chunk_join_command,
                           chunk_keep, decimate_command, h3_detail_workflow, needs_rate_step, post_node_classes, post_required_files,
                           post_process_workflow, uses_visual_enhancer, visual_enhancer_command,
                           visual_enhancer_finish_command, spare_frames_command, h3_detail_trim_command,
                           source_sound_commands,
                           LTX_UPSCALE, ltx_join_command, ltx_piece_command, ltx_pin_command, ltx_upscale_workflow)
from .workflows import (long_take_info, long_take_saved_count, long_take_saved_parts, long_take_start_clip, graph_spec_workflow, official_ltx_template_workflow, workflow_node_values, apply_attention_mode, apply_steady_memory, attention_node_classes, steady_memory_needed, STEADY_MEMORY_NODE,
                        apply_int8_decode, int8_decode_needed,
                        fused_sla_audio_lock_workflow, ltx_lipsync_workflow,
                        ltx_node_classes, ltx_reference_workflow, ltx_video_workflow,
                        native_audio_lock_workflow,
                        official_fused_workflow, omni_workflow,
                        reference_workflow, singularity_app_workflow, singularity_workflow,
                        spectrum_workflow, standard_workflow, turbo_workflow,
                        LONG_TAKE_MODE_NODE_CLASSES, LONG_TAKE_NODE_CLASSES, LONG_TAKE_PART_SECONDS, MEMORY_NODE_CLASSES, apply_memory_nodes,
                        LONG_TAKE_SMALL_BATCH_PARTS, long_take_rest_after, add_master_frame, long_take_batch_first,
                        long_take_master_part, long_take_batch_size, long_take_part_starts, cutback_trim_command, CUTBACK_TRIM_FRAMES,
                        long_take_batches, long_take_parts, long_take_workflow)


SAMPLER_NODE_ID = "14"
ACTIVE_STATUSES = ("starting", "running", "verifying")
# LTX reference clips are checked for frames that show the reference sheet
# itself; a clip that does is set aside and re-rendered with a new seed.
LTX_REFERENCE_ATTEMPTS = 3
LTX_REFERENCE_SEED_STEP = 7919
# Time for ComfyUI's queue thread to apply /free before the next prompt.
MODEL_UNLOAD_SETTLE_SECONDS = 2.0
# Running jobs persist their diagnostics every this many 5-second polls, so a
# stuck or failed job keeps its evidence.
DIAGNOSTICS_PERSIST_POLLS = 6


class ReferenceSheetShown(RuntimeError):
    """An LTX reference render showed the reference sheet instead of the scene."""

    def __init__(self, video: Path, check: dict):
        frames = check["sheet_frames"]
        super().__init__(f"The clip showed the reference sheet in frames {frames[0]}-{frames[-1]}")
        self.video = video
        self.check = check


# Issue #123: a ComfyUI that dies mid-job can leave its process behind (one thread, no CPU, its port refusing connections),
# which counted as alive, so the job waited until it was canceled by hand (lab 66e962eb on 2026-11-26, f793f4d9 and
# 6fd9bcdd on 2026-12-20). A busy ComfyUI times out; it does not refuse connections. When every request is refused this
# long in a row, the job fails and ComfyUI is restarted before the next one.
COMFY_REFUSED_DEAD_SECONDS = 60


class RefusalClock:
    """How long ComfyUI has refused every connection in a row (issue #123); 0 while it answers or only times out."""

    def __init__(self):
        self.since: float | None = None

    def note(self, refused: bool) -> float:
        if not refused:
            self.since = None
            return 0.0
        now = time.monotonic()
        if self.since is None:
            self.since = now
        return now - self.since


def comfy_dead_error(seconds: float, process_pid) -> RuntimeError:
    left = f" (its process {process_pid} is still there)" if process_pid else ""
    return RuntimeError(f"ComfyUI refused every connection for {int(seconds)} s while this generation was running{left}: "
                        "it most likely crashed. The bridge restarts ComfyUI before the next job.")


def post_saved_without_sound(options: dict) -> bool:
    """Whether the post graph saved the picture alone and the source's sound must be copied back (issue #119): every
    graph that only passes the source's sound through. Change what they say mixes a new voice in its graph and keeps it."""
    return bool(options.get("audio")) and not (options.get("method") == H3_EDIT and options.get("task") == "words")


def history_retry_phase(sampling_started: float | None) -> dict:
    """Once sampling has started, keep the phase the progress events set: a slow
    history poll during a long step does not mean the video is being processed."""
    return {} if sampling_started is not None else {"phase": "starting"}


def locked_soundtrack_path(job: dict, long_parts: int) -> str | None:
    """Issue #107 locked soundtrack: a Singularity reference long take with an uploaded song gets it as
    Context-Loop's source timeline, so each part lip-syncs to its window of the song (Ref2V + song)."""
    if long_parts > 1 and job.get("mode") == "reference" and job.get("source_audio_path"):
        return Path(job["source_audio_path"]).as_posix()
    return None


class QueueWorker:
    def __init__(self):
        self.comfy = ComfyClient()
        self.after_swap_hooks: list = []   # backend.main registers character_swap.follow
        self.task: asyncio.Task | None = None
        self.wake = asyncio.Event()
        self.stopping = False
        self.current_job: str | None = None
        self.current_sequence: str | None = None
        self.cancelled: set[str] = set()
        # A prompt can survive /interrupt while a model forward is running.
        # Keep the worker blocked until Comfy has been restarted, so a new
        # queued job can never run behind the canceled prompt.
        self.comfy_restart_required = False
        self.comfy_manual_stop = False
        # Issue #82, the user's rule: after a spill or a spill-rule cancel, ComfyUI is stopped and started again
        # before the next job (comfy_restart_required alone only makes sure it is running).
        self.spill_restart_pending = False
        # Issue #123: ComfyUI refused every connection mid-job; stop what is left of it and start it again first.
        self.crash_restart_pending = False
        # ComfyUI prompts survive a bridge restart.  Recovery uses this map to
        # resume those prompts instead of submitting duplicate generations.
        self.recovered_prompts: dict[str, dict[str, str | None]] = {}
        # Engine family of the last prompt this worker submitted.  ComfyUI keeps
        # every loaded model in RAM, so LTX and H3 together overflow 64 GB;
        # switching families unloads the previous one first.
        self.loaded_engine_family: str | None = None

    @staticmethod
    def _engine_family(job: dict) -> str:
        if job["engine"] == "ltx":
            return "ltx"
        if job["engine"] == "post" and (job.get("workflow_variant") or "") == "ltxup":
            return "ltx"   # LTX x2 + refine (issue #111) loads the LTX 22B model
        if job["engine"] == "fused_sla":
            return "fused_sla"
        # Their models are not the Turbo family's: unload when switching, as between LTX and H3.
        if job["engine"] in ("singularity", "pika", "omni", "post", "swap"):
            return job["engine"]
        return "h3"

    async def _free_comfy_models(self):
        """Unload ComfyUI models before the next prompt is submitted.

        ComfyUI applies /free between prompts: the request only wakes its
        queue thread.  Pausing lets that thread unload before the next prompt
        arrives, otherwise the unload would run after that prompt instead.
        """
        await self.comfy.free_models()
        await asyncio.sleep(MODEL_UNLOAD_SETTLE_SECONDS)
        self.loaded_engine_family = None

    async def _unload_other_engine_family(self, job: dict):
        family = self._engine_family(job)
        if self.loaded_engine_family not in (None, family):
            await self._free_comfy_models()
        self.loaded_engine_family = family

    @staticmethod
    def _error_text(exc: BaseException) -> str:
        """Keep failure cards useful even when an exception has no message."""
        detail = str(exc).strip()
        return f"{type(exc).__name__}: {detail}" if detail else type(exc).__name__

    async def _read_comfy_history(self, prompt_id: str):
        """Read history without turning a transient bridge poll failure into a job failure."""
        try:
            return await self.comfy.history(prompt_id), None
        except (httpx.HTTPError, asyncio.TimeoutError, ValueError) as exc:
            return None, exc

    async def _check_comfy_refusals(self, prompt_id: str, history_error, refusals: RefusalClock):
        """Issue #123, for the piece and chunk loops: fail once ComfyUI has refused every connection for too long."""
        refused, pid = False, None
        if isinstance(history_error, httpx.ConnectError):
            observation = await self._observe_comfy_prompt(prompt_id)
            refused = bool(observation["queue_refused"]) and not observation["server_ready"]
            pid = observation["process_pid"]
        seconds = refusals.note(refused)
        if seconds >= COMFY_REFUSED_DEAD_SECONDS:
            self.crash_restart_pending = True
            raise comfy_dead_error(seconds, pid)

    async def _observe_comfy_prompt(self, prompt_id: str) -> dict[str, object]:
        """Observe prompt liveness without treating a blocked HTTP endpoint as death.

        H3's first high-resolution forward can occupy ComfyUI's event loop
        long enough for both /history and /system_stats to time out.  The
        queue endpoint, a configured process, or the listening port can still
        prove that the prompt is alive.  This observation is persisted with
        the job so a later recovery has enough evidence to reconcile it.
        """
        queue_available = False
        queue_state: str | None = None
        queue_error: str | None = None
        queue_refused = False
        try:
            payload = await self.comfy.queue()
            queue_available = True
            queue_state = ComfyClient.prompt_queue_state(payload, prompt_id)
        except Exception as exc:
            queue_error = self._error_text(exc)
            queue_refused = isinstance(exc, httpx.ConnectError)   # refused outright, not a timeout (issue #123)

        server_ready = queue_available or await self.comfy.ready()
        process_pid = await asyncio.to_thread(self.comfy.discovered_pid)
        return {
            "queue_available": queue_available,
            "queue_state": queue_state,
            "queue_error": queue_error,
            "queue_refused": queue_refused,
            "server_ready": server_ready,
            "process_alive": process_pid is not None,
            "process_pid": process_pid,
        }

    def start(self):
        self.task = asyncio.create_task(self.loop())

    async def stop(self):
        self.stopping = True
        self.wake.set()
        if self.task:
            await self.task
        # The bridge lifecycle is independent from ComfyUI. Restarting or
        # reloading the app must not kill a manually running ComfyUI process;
        # only the explicit /api/comfy/stop action calls shutdown().

    def notify(self):
        self.wake.set()

    async def _cancel_comfy_prompt(self, prompt_id: str | None):
        if not prompt_id:
            # ComfyUI's /interrupt endpoint is global. A queued/starting
            # bridge job has not submitted a prompt yet, so interrupting here
            # could terminate an unrelated manual ComfyUI generation.
            return
        try:
            await self.comfy.cancel(prompt_id)
        except ComfyCancellationError:
            # The queue could not prove that a global interrupt was safe. Keep
            # the process alive and hold the worker at the recovery gate; a
            # manual ComfyUI render must never be sacrificed for a UI cancel.
            self.comfy_restart_required = True
        except Exception:
            # If Comfy did not acknowledge the cancellation, kill only the
            # configured ComfyUI process tree.  The loop will restart it
            # before taking another queued job.
            self.comfy_restart_required = True
            try:
                await self.comfy.shutdown()
            except Exception:
                pass

    async def start_comfy(self):
        self.comfy_manual_stop = False
        await self.comfy.ensure_started()

    async def stop_comfy(self):
        self.comfy_manual_stop = True
        if self.current_job:
            self.cancelled.add(self.current_job)
            current = get_job(self.current_job, public=False)
            await self._cancel_comfy_prompt(current.get("prompt_id") if current else None)
        await self.comfy.shutdown()
        self.comfy_restart_required = False

    async def cancel(self, job_id: str):
        job = get_job(job_id, public=False)
        if not job:
            return False
        if job["status"] == "queued":
            update_job(
                job_id, status="canceled", phase="canceled",
                finished_at=now_iso(), error=None, eta_seconds=None,
            )
            if job.get("sequence_id"):
                self._fail_connected_sequence(job, "canceled", "Sequence canceled")
            return True
        if job_id == self.current_job and job["status"] in ACTIVE_STATUSES:
            self.cancelled.add(job_id)
            if job.get("prompt_id"):
                await self._cancel_comfy_prompt(job["prompt_id"])
            self.wake.set()
            return True
        return False

    async def cancel_sequence(self, sequence_id: str):
        sequence = get_sequence(sequence_id, public=False)
        if not sequence or sequence["status"] not in ("queued", *ACTIVE_STATUSES):
            return False
        if sequence_id == self.current_sequence and sequence.get("phase") == "assembling":
            # FFmpeg assembly is intentionally atomic for both connected and
            # history sequences. The completed result can be deleted after it
            # finishes, but interrupting the encoder risks a corrupt MP4.
            return False

        now = now_iso()
        with connect() as db:
            db.execute(
                """UPDATE sequences SET status='canceled',phase='canceled',error=NULL,
                   eta_seconds=NULL,finished_at=?,updated_at=? WHERE id=?""",
                (now, now, sequence_id),
            )
            db.execute(
                """UPDATE jobs SET status='canceled',phase='canceled',error=NULL,
                   eta_seconds=NULL,finished_at=?,updated_at=?
                   WHERE sequence_id=? AND status='queued'""",
                (now, now, sequence_id),
            )
            db.execute(
                "UPDATE sequence_items SET status='canceled' WHERE sequence_id=? AND status='queued'",
                (sequence_id,),
            )

        if sequence_id == self.current_sequence and self.current_job:
            self.cancelled.add(self.current_job)
            current = get_job(self.current_job, public=False)
            prompt_id = current.get("prompt_id") if current else None
            if prompt_id:
                await self._cancel_comfy_prompt(prompt_id)
            self.wake.set()
        return True

    @staticmethod
    def _queue_records(payload: dict) -> list[dict]:
        """Normalize ComfyUI's tuple-shaped and dict-shaped queue entries."""
        records: list[dict] = []
        for queue_name in ("queue_running", "queue_pending"):
            for item in payload.get(queue_name) or []:
                if isinstance(item, (list, tuple)):
                    if len(item) < 2:
                        continue
                    priority = item[0]
                    prompt_id = item[1]
                    workflow = item[2] if len(item) > 2 and isinstance(item[2], dict) else {}
                    extra = item[3] if len(item) > 3 and isinstance(item[3], dict) else {}
                elif isinstance(item, dict):
                    priority = item.get("priority")
                    prompt_id = item.get("prompt_id")
                    workflow = item.get("prompt") or item.get("workflow") or {}
                    extra = item.get("extra_data") or item.get("extra") or {}
                else:
                    continue
                if prompt_id:
                    records.append({
                        "queue": queue_name,
                        "priority": priority,
                        "prompt_id": str(prompt_id),
                        "workflow": workflow,
                        "client_id": extra.get("client_id") if isinstance(extra, dict) else None,
                    })
        return records

    @staticmethod
    def _job_id_from_workflow(workflow: dict) -> str | None:
        """Extract the bridge job ID from a SaveVideo filename prefix."""
        if not isinstance(workflow, dict):
            return None
        for node in workflow.values():
            if not isinstance(node, dict) or node.get("class_type") != "SaveVideo":
                continue
            prefix = str((node.get("inputs") or {}).get("filename_prefix") or "")
            match = re.search(r"h3_bridge_([0-9a-f]{32})(?:$|[/\\_])", prefix, re.IGNORECASE)
            if match:
                return match.group(1)
        return None

    @classmethod
    def _prompts_for_job(cls, payload: dict, job_id: str) -> list[dict]:
        return [
            record for record in cls._queue_records(payload)
            if cls._job_id_from_workflow(record["workflow"]) == job_id
        ]

    async def _claim_existing_prompt(
        self, job_id: str, preferred_prompt_id: str | None = None,
    ) -> dict | None:
        """Claim one prompt and remove only duplicate pending copies.

        This is deliberately separate from ``ComfyClient.cancel``.  Calling
        ``/interrupt`` during recovery would stop the valid prompt currently
        using the GPU just because another copy is waiting in the queue.
        """
        try:
            payload = await self.comfy.queue()
        except Exception:
            return None
        matches = self._prompts_for_job(payload, job_id)
        if not matches:
            return None

        running = [record for record in matches if record["queue"] == "queue_running"]
        preferred = next(
            (record for record in matches if record["prompt_id"] == preferred_prompt_id),
            None,
        )
        # The GPU-active prompt always wins over a pending prompt.  This is
        # the key guard against a restart attaching the card to a duplicate.
        selected = running[0] if running else preferred or min(
            matches,
            key=lambda record: (record["priority"] is None, record["priority"] or 0),
        )
        duplicate_pending = [
            record["prompt_id"] for record in matches
            if record["prompt_id"] != selected["prompt_id"]
            and record["queue"] == "queue_pending"
        ]
        if duplicate_pending:
            try:
                await self.comfy.delete_queued(duplicate_pending)
            except Exception:
                # Cleanup is best effort.  A transient queue API failure must
                # not turn the valid generation into a failed job.
                pass
        return selected

    async def _recover_prompt_for_job(self, job: dict) -> dict | None:
        runtime = {}
        try:
            runtime = json.loads(job.get("runtime_json") or "{}")
        except (TypeError, json.JSONDecodeError):
            pass
        runtime_prompt_id = ((runtime.get("comfy") or {}).get("prompt_id"))
        return await self._claim_existing_prompt(
            job["id"], job.get("prompt_id") or runtime_prompt_id,
        )

    async def reconcile(self):
        self.recovered_prompts.clear()
        with connect() as db:
            rows = db.execute(
                "SELECT * FROM jobs WHERE status IN ('starting','running','verifying')"
            ).fetchall()
        recovered_sequences: set[str] = set()
        for row in rows:
            job = dict(row)
            prompt = await self._recover_prompt_for_job(job)
            if prompt:
                self.recovered_prompts[job["id"]] = {
                    "prompt_id": prompt["prompt_id"],
                    "client_id": prompt.get("client_id"),
                }
                if job.get("sequence_id"):
                    recovered_sequences.add(job["sequence_id"])
                update_job(
                    job["id"], status="running", phase="starting",
                    prompt_id=prompt["prompt_id"], progress=0, step=0,
                    total_steps=0, eta_seconds=None, error=None,
                )
                continue

            history = None
            prompt_id = job.get("prompt_id")
            try:
                runtime = json.loads(job.get("runtime_json") or "{}")
                prompt_id = prompt_id or ((runtime.get("comfy") or {}).get("prompt_id"))
                history = await self.comfy.history(prompt_id) if prompt_id and await self.comfy.ready() else None
            except Exception:
                pass
            if history and history.get("status", {}).get("completed") and prompt_id:
                # Reuse the completed prompt so run_job performs its normal
                # output validation without generating a second video.
                self.recovered_prompts[job["id"]] = {
                    "prompt_id": prompt_id, "client_id": None,
                }
                if job.get("sequence_id"):
                    recovered_sequences.add(job["sequence_id"])
                update_job(
                    job["id"], status="running", phase="starting",
                    prompt_id=prompt_id, progress=0, step=0,
                    total_steps=0, eta_seconds=None, error=None,
                )
                continue

            update_job(
                job["id"], status="queued", phase="queued", prompt_id=None,
                progress=0, step=0, total_steps=0, eta_seconds=None,
                error="Requeued after app restart",
            )

        with connect() as db:
            now = now_iso()
            active_sequences = db.execute(
                "SELECT id FROM sequences WHERE status IN ('starting','running','verifying')"
            ).fetchall()
            for sequence in active_sequences:
                sequence_id = sequence["id"]
                if sequence_id in recovered_sequences:
                    db.execute(
                        """UPDATE sequences SET status='running',phase='starting',
                           eta_seconds=NULL,updated_at=? WHERE id=?""",
                        (now, sequence_id),
                    )
                else:
                    db.execute(
                        """UPDATE sequences SET status='queued',phase='queued',
                           eta_seconds=NULL,updated_at=? WHERE id=?""",
                        (now, sequence_id),
                    )

    async def _execute_job(self, job: dict, recovered_prompt: dict | None = None):
        self.current_job = job["id"]
        self.current_sequence = job.get("sequence_id")
        try:
            reference_retries: list[dict] = []
            while True:
                try:
                    await self.run_job(job, recovered_prompt=recovered_prompt,
                                       reference_retries=reference_retries)
                    break
                except ReferenceSheetShown as exc:
                    # Keep the rejected render beside the outputs under a name
                    # find_video cannot match, then re-render with a new seed.
                    rejected = exc.video.with_name(f"rejected{len(reference_retries) + 1}_{exc.video.name}")
                    exc.video.replace(rejected)
                    reference_retries.append({
                        "seed": job.get("seed"), "sheet_frames": exc.check["sheet_frames"],
                        "rejected_output": str(rejected),
                    })
                    if len(reference_retries) >= LTX_REFERENCE_ATTEMPTS or job["id"] in self.cancelled:
                        raise RuntimeError(
                            f"LTX reference kept showing the reference sheet after {len(reference_retries)} "
                            "renders with different seeds; try a clearer sheet description in the prompt"
                        ) from exc
                    next_seed = str((int(job["seed"]) + LTX_REFERENCE_SEED_STEP) % (2 ** 53))
                    update_job(job["id"], seed=next_seed, status="starting", phase="starting",
                               progress=0, step=0, total_steps=0, prompt_id=None)
                    job = get_job(job["id"], public=False) or {**job, "seed": next_seed}
                    recovered_prompt = None
        except asyncio.CancelledError:
            raise
        except ComfyBusyError as exc:
            # A live manual/ComfyUI process whose health endpoint is busy is a
            # transient resource condition, not a generation failure. Keep
            # the job queued and let the next worker pass retry after a short
            # backoff. Do not call /interrupt or kill the existing process.
            if job["id"] in self.cancelled:
                error = "Generation canceled while waiting for ComfyUI"
                update_job(
                    job["id"], status="canceled", phase="canceled", eta_seconds=None,
                    error=None, finished_at=now_iso(),
                )
                if job.get("sequence_id"):
                    self._fail_connected_sequence(job, "canceled", error)
            else:
                error = self._error_text(exc)[:8000]
                update_job(
                    job["id"], status="queued", phase="queued", progress=0,
                    step=0, total_steps=0, eta_seconds=None, error=error,
                )
                if job.get("sequence_id"):
                    update_sequence(
                        job["sequence_id"], status="queued", phase="queued",
                        eta_seconds=None, error=error,
                    )
                await asyncio.sleep(5)
        except Exception as exc:
            status = "canceled" if job["id"] in self.cancelled else "failed"
            error = self._error_text(exc)[:8000]
            update_job(
                job["id"], status=status, phase=status, eta_seconds=None,
                error=error, finished_at=now_iso(),
            )
            if job.get("sequence_id"):
                self._fail_connected_sequence(job, status, error)
        finally:
            self.cancelled.discard(job["id"])
            self.current_job = None
            self.current_sequence = None
            if job.get("engine") == "swap":
                await self.run_after_swap_hooks()

    async def run_after_swap_hooks(self):
        """Character swap: the next window job, the join job or the finished swap (backend.character_swap.follow)."""
        for hook in self.after_swap_hooks:
            try:
                await asyncio.to_thread(hook)
            except Exception:
                logging.exception("Character swap follow-up failed")

    def _take_recovered(self):
        if not self.recovered_prompts:
            return None
        job_id, prompt = next(iter(self.recovered_prompts.items()))
        del self.recovered_prompts[job_id]
        job = get_job(job_id, public=False)
        return (job, prompt) if job else None

    def _assembly_candidate(self, db):
        return db.execute(
            """
            SELECT s.* FROM sequences s
            WHERE s.status='queued' AND (
                s.kind='history' OR (
                    s.kind='connected'
                    AND NOT EXISTS (
                        SELECT 1 FROM jobs j
                        WHERE j.sequence_id=s.id AND j.status <> 'completed'
                    )
                )
            )
            ORDER BY s.position,s.created_at LIMIT 1
            """
        ).fetchone()

    def take_next(self):
        while True:
            with connect() as db:
                job_row = db.execute(
                    """SELECT * FROM jobs WHERE status='queued'
                       ORDER BY position,COALESCE(sequence_index,0),created_at LIMIT 1"""
                ).fetchone()
                sequence_row = self._assembly_candidate(db)

                if not job_row and not sequence_row:
                    return None

                choose_sequence = bool(sequence_row) and (
                    not job_row
                    or (sequence_row["position"], sequence_row["created_at"])
                    < (job_row["position"], job_row["created_at"])
                )
                now = now_iso()
                if choose_sequence:
                    db.execute(
                        """UPDATE sequences SET status='starting',phase='assembling',
                           started_at=COALESCE(started_at,?),updated_at=?,error=NULL
                           WHERE id=?""",
                        (now, now, sequence_row["id"]),
                    )
                    return "sequence", dict(sequence_row)

                job = dict(job_row)
                if job.get("sequence_id"):
                    sequence = db.execute(
                        "SELECT * FROM sequences WHERE id=?", (job["sequence_id"],)
                    ).fetchone()
                    if not sequence or sequence["status"] in ("failed", "canceled", "completed"):
                        db.execute(
                            """UPDATE jobs SET status='canceled',phase='canceled',
                               finished_at=?,updated_at=? WHERE id=?""",
                            (now, now, job["id"]),
                        )
                        continue
                    db.execute(
                        """UPDATE sequences SET status='running',phase='starting',
                           current_item=?,started_at=COALESCE(started_at,?),updated_at=?,error=NULL
                           WHERE id=?""",
                        (job["sequence_index"], now, now, job["sequence_id"]),
                    )

                db.execute(
                    """
                    UPDATE jobs SET status='starting',started_at=COALESCE(started_at,?),
                        updated_at=?,error=NULL,phase='starting',progress=0,step=0,
                        total_steps=0,eta_seconds=NULL WHERE id=?
                    """,
                    (now, now, job["id"]),
                )
                return "job", job

    async def loop(self):
        await self.reconcile()
        while not self.stopping:
            if (self.spill_restart_pending or self.crash_restart_pending) and not self.comfy_manual_stop:
                self.spill_restart_pending = self.crash_restart_pending = False
                try:
                    await self.comfy.shutdown()
                except Exception:
                    pass
                self.comfy_restart_required = True
            if self.comfy_restart_required and not self.comfy_manual_stop:
                try:
                    await self.comfy.ensure_started()
                except Exception:
                    # Do not dequeue work while the recovery start is still
                    # failing.  The next pass retries without losing jobs.
                    await asyncio.sleep(2)
                    continue
                self.comfy_restart_required = False

            recovered = self._take_recovered()
            if recovered:
                job, prompt = recovered
                if job and job["status"] in ACTIVE_STATUSES:
                    await self._execute_job(job, recovered_prompt=prompt)
                continue

            task = self.take_next()
            if not task:
                self.wake.clear()
                try:
                    await asyncio.wait_for(self.wake.wait(), timeout=300)
                except asyncio.TimeoutError:
                    await self.comfy.free_models()
                    self.loaded_engine_family = None
                continue

            task_type, record = task
            if task_type == "sequence":
                self.current_sequence = record["id"]
                try:
                    await self.assemble_sequence(record["id"])
                except asyncio.CancelledError:
                    raise
                except Exception as exc:
                    error = self._error_text(exc)
                    update_sequence(
                        record["id"], status="failed", phase="failed",
                        eta_seconds=None, error=error[:8000], finished_at=now_iso(),
                    )
                finally:
                    self.current_sequence = None
                continue

            await self._execute_job(record)

    def _fail_connected_sequence(self, job: dict, status: str, error: str):
        sequence_id = job.get("sequence_id")
        if not sequence_id:
            return
        sequence_status = "canceled" if status == "canceled" else "failed"
        now = now_iso()
        with connect() as db:
            db.execute(
                """UPDATE sequences SET status=?,phase=?,error=?,eta_seconds=NULL,
                   finished_at=?,updated_at=? WHERE id=?""",
                (sequence_status, sequence_status, error, now, now, sequence_id),
            )
            db.execute(
                """UPDATE jobs SET status='canceled',phase='canceled',
                   error='Canceled because another shot in the sequence failed',
                   eta_seconds=NULL,finished_at=?,updated_at=?
                   WHERE sequence_id=? AND status='queued'""",
                (now, now, sequence_id),
            )
            db.execute(
                """UPDATE sequence_items SET status=CASE
                     WHEN job_id=? THEN ? WHEN status='queued' THEN 'canceled' ELSE status END
                   WHERE sequence_id=?""",
                (job["id"], sequence_status, sequence_id),
            )

    async def _ensure_continuity_frame(self, job: dict):
        if not job.get("sequence_id") or int(job.get("sequence_index") or 1) <= 1:
            return
        if job.get("first_frame_name") and Path(job.get("first_frame_path") or "").exists():
            return

        with connect() as db:
            previous = db.execute(
                """SELECT j.id,j.output_path FROM jobs j
                   WHERE j.sequence_id=? AND j.sequence_index=? AND j.status='completed'""",
                (job["sequence_id"], job["sequence_index"] - 1),
            ).fetchone()
        previous_path = resolve_asset_path("job", previous["id"]) if previous else None
        if not previous_path:
            raise RuntimeError("The previous sequence shot has no validated output")

        frame_name = f"sequence_{job['sequence_id']}_shot{job['sequence_index'] - 1:02d}_last.png"
        frame_path = INPUT / frame_name
        await asyncio.to_thread(
            extract_last_frame, previous_path, frame_path,
            int(job["width"]), int(job["height"]),
        )
        update_job(job["id"], first_frame_path=str(frame_path), first_frame_name=frame_name)
        with connect() as db:
            db.execute(
                """UPDATE sequence_items SET continuity_frame_path=?
                   WHERE sequence_id=? AND item_index=?""",
                (str(frame_path), job["sequence_id"], job["sequence_index"] - 1),
            )
        job["first_frame_path"] = str(frame_path)
        job["first_frame_name"] = frame_name

    def _update_parent_progress(self, job: dict, phase: str, fraction: float, eta: float | None):
        if not job.get("sequence_id"):
            return
        index = int(job["sequence_index"])
        total = int(job["sequence_total"])
        overall = min(0.98, max(0.0, ((index - 1) + fraction) / total))
        update_sequence(
            job["sequence_id"], status="running", phase=phase,
            current_item=index, progress=overall,
            eta_seconds=round(max(0.0, eta), 1) if eta is not None else None,
        )

    async def run_job(self, job: dict, recovered_prompt: dict | None = None,
                      reference_retries: list | None = None):
        await self._ensure_continuity_frame(job)
        estimated_total = historical_generation_seconds(
            job["mode"], job["duration"], job["engine"], job["steps"],
            job["width"], job["height"], job.get("encoder") or "native",
            job.get("turbo_profile") or "v1",
            job.get("attention_mode") or "standard",
        )
        if estimated_total:
            update_job(job["id"], phase="starting", eta_seconds=round(estimated_total, 1))
            self._update_parent_progress(job, "starting", 0, estimated_total)
        if job["engine"] == "post":
            post_options = json.loads(job.get("post_options_json") or "null")
            if post_options and post_options.get("method") == LTX_UPSCALE:
                # LTX x2 + refine (issue #111): one run, or chained pinned pieces joined with crossfades.
                await self._run_ltx_upscale_job(job, post_options, estimated_total)
                return
            if post_options and post_options.get("chunks"):
                # A clip longer than one tested run: chunk by chunk, then joined (post_process.chunk_plan, issue #44).
                await self._run_chunked_post_job(job, post_options, estimated_total)
                return
            if post_options and uses_visual_enhancer(post_options):
                # RTX VSR / FSR 3 are not ComfyUI nodes: the worker runs VE_CLI.exe itself, in the same queue.
                await self._run_visual_enhancer_job(job, post_options, estimated_total)
                return
        await self.comfy.ensure_started()
        runtime = await self.comfy.runtime_metadata()
        runtime["job"] = {
            "mode": job["mode"], "engine": job["engine"],
            "turbo_profile": job.get("turbo_profile") or "v1",
            "attention_mode": job.get("attention_mode") or "standard",
            "encoder": job.get("encoder") or "native", "duration": job["duration"],
            "steps": job["steps"], "width": job["width"], "height": job["height"],
            "megapixels": job.get("megapixels"), "aspect_ratio": job.get("aspect_ratio"),
            "seed": job.get("seed"), "no_audio": bool(job.get("no_audio")),
        }
        update_job(job["id"], runtime=runtime)
        info = await self.comfy.object_info()
        required = {
            "UNETLoader", "VAELoader", "MiniMaxH3ImageToVideo", "CreateVideo", "SaveVideo",
            "ResolutionSelector", "ComfyMathExpression",
        }
        encoder = job.get("encoder") or "native"
        if encoder == "clipproj":
            required.add("ClipProjLoader")
            required_files = [
                MODELS / "text_encoders" / CLIPPROJ_TEXT_ENCODER,
                MODELS / "clip_projections" / CLIPPROJ_PROJECTION,
                CLIPPROJ_NODE_DIR / "clipproj_nodes.py",
            ]
            missing_files = [str(path) for path in required_files if not path.exists()]
            if missing_files:
                raise RuntimeError("ClipProj is not fully installed: " + ", ".join(missing_files))
        else:
            required.add("CLIPLoader")

        ltx_workflow = None
        post_options = json.loads(job.get("post_options_json") or "null") if job["engine"] == "post" else None
        swap_options = json.loads(job.get("swap_options_json") or "null") if job["engine"] == "swap" else None
        if job["engine"] == "swap":
            # Character swap (issue #46): its graph comes from the swap, with its own node classes and models.
            if not swap_options or not swap_options.get("graph"):
                raise RuntimeError("Swap job has no graph")
            graph_file = swap_options["graph"].get("file")
            if graph_file and not Path(graph_file).is_file():
                raise RuntimeError("akatz's graph is missing: install the H3 Relay node pack in ComfyUI "
                                   f"({graph_file})")
            required = {node["class_type"] for node in graph_spec_workflow(swap_options["graph"], "check").values()}
            missing_files = [str(MODELS / folder / name) for folder, name in swap_options.get("models") or []
                             if not (MODELS / folder / name).exists()]
            if missing_files:
                raise RuntimeError("Character swap model is not installed: " + ", ".join(missing_files))
        elif job["engine"] == "post":
            # Upscale / interpolation of a finished video: none of the diffusion node classes are involved.
            if not post_options:
                raise RuntimeError("Post-process job has no options")
            required = post_node_classes(post_options)
            missing_files = [str(path) for path in post_required_files(post_options) if not path.exists()]
            if missing_files:
                raise RuntimeError("Post-process model is not installed: " + ", ".join(missing_files))
            if not job.get("input_name") or not (INPUT / job["input_name"]).is_file():
                raise RuntimeError("The source video for this post-process job is missing")
        elif job["engine"] == "ltx":
            # LTX runs its own graph; none of the H3 node classes are involved.
            reference_model = (job.get("ltx_reference_model") or "2.5") if job["mode"] == "reference" else None
            model_files = LTX_REFERENCE_FILES[reference_model] if reference_model else LTX_MODEL_FILES
            missing_files = [
                str(MODELS / folder / name) for folder, name in model_files
                if not (MODELS / folder / name).exists()
            ]
            if missing_files:
                label = f"LTX {reference_model} reference mode" if reference_model else "LTX 2.5"
                raise RuntimeError(f"{label} is not fully installed: " + ", ".join(missing_files))
            if reference_model:
                sheets = json.loads(job.get("reference_images_json") or "[]") or [job.get("input_name")]
                if reference_model == "2.3" and not recovered_prompt:
                    # The 2.3 checkpoint stages about 43 GB of RAM; unload
                    # whatever the previous job left resident first.
                    await self._free_comfy_models()
                ltx_workflow = ltx_reference_workflow(
                    reference_model, job["prompt"], job["duration"], int(job["seed"]),
                    f"h3_bridge_{job['id']}", sheets[0],
                    include_audio=not bool(job.get("no_audio")),
                )
                required = {node["class_type"] for node in ltx_workflow.values()}
            elif job["mode"] == "lip_sync":
                if not job.get("reference_audio_name"):
                    raise RuntimeError("Lip-sync job has no uploaded audio")
                if not job.get("first_frame_name"):
                    raise RuntimeError("LTX 2.5 lip-sync job has no opening image")
                required = ltx_node_classes()
            else:
                first_frame_name = job.get("first_frame_name")
                last_frame_name = job.get("last_frame_name")
                if job["mode"] == "opening":
                    first_frame_name = first_frame_name or job.get("input_name")
                elif job["mode"] == "closing":
                    last_frame_name = last_frame_name or job.get("input_name")
                if job.get("ltx_recipe") == "official":
                    ltx_workflow = official_ltx_template_workflow(
                        job["mode"], job["prompt"], job["duration"], int(job["seed"]), f"h3_bridge_{job['id']}",
                        job["width"], job["height"], first_frame_name, last_frame_name)
                else:
                    ltx_workflow = ltx_video_workflow(
                        job["mode"], job["prompt"], job["duration"], int(job["seed"]),
                        f"h3_bridge_{job['id']}", job["width"], job["height"],
                        first_frame_name=first_frame_name, last_frame_name=last_frame_name,
                        include_audio=not bool(job.get("no_audio")),
                        sharp_decode=bool(job.get("ltx_sharp_decode")),
                        calm_sampler=bool(job.get("ltx_calm_sampler")),
                    )
                required = {node["class_type"] for node in ltx_workflow.values()}
        elif job["engine"] == "omni":
            if job["mode"] != "reference":
                raise RuntimeError("Omni runs reference mode only")
            required |= {
                "MiniMaxH3ReferenceToVideo", "MiniMaxH3SigmaShift", "ModelAttentionBackend", "BlockSparseAttention",
                "KSamplerSelect", "BasicScheduler", "BasicGuider", "RandomNoise", "SamplerCustomAdvanced",
                "VAEDecode", "VAEDecodeAudio", "LoadImage",
            }
            if job.get("reference_audio_name"):
                required.add("LoadAudio")
            if json.loads(job.get("reference_videos_json") or "[]"):
                required |= {"LoadVideo", "GetVideoComponents"}
            missing_files = [str(base / folder / name) for base, folder, name in OMNI_FILES
                             if not (base / folder / name).exists()]
            if missing_files:
                raise RuntimeError("The Omni engine is not fully installed: " + ", ".join(missing_files))
        elif job["engine"] in ("singularity", "pika"):
            pika = job["engine"] == "pika"
            pika_turbo = pika and job.get("workflow_variant") == "turbo4"
            required |= {
                "LoraLoaderModelOnly", "VAEDecodeTiled", "VAEDecodeAudio", "SamplerCustomAdvanced", "BasicGuider",
                "RandomNoise", "KSamplerSelect", "ManualSigmas",
            }
            if pika_turbo:
                required.add("MiniMaxH3DualClockSamplerT8")
            elif not pika and job.get("workflow_variant") != "skin_app":
                required |= {"MiniMaxH3DualClockSamplerT8", "MiniMaxH3TurboLoRA"}
            if pika or job["mode"] != "reference":
                required.add("MiniMaxH3ImageToVideo" if job["mode"] != "reference" else "MiniMaxH3ReferenceToVideo")
            if not pika and job.get("workflow_variant") == "skin_app":
                required |= {"MiniMaxH3ImageToVideo", "MiniMaxH3TurboSampler", "MiniMaxH3SigmaShift",
                             "BasicScheduler", "VAEDecode"}
            if job["mode"] == "reference":
                required.add("MiniMaxH3ReferenceToVideo")
                if job.get("reference_audio_name"):
                    required.add("LoadAudio")
                if json.loads(job.get("reference_videos_json") or "[]"):
                    required |= {"LoadVideo", "GetVideoComponents"}
                if not pika and int(json.loads(job.get("skin_options_json") or "{}").get("parts") or 1) > 1:
                    required |= LONG_TAKE_NODE_CLASSES | LONG_TAKE_MODE_NODE_CLASSES  # Context-Loop pack + VHS loader (#65, #88)
                    if int(json.loads(job.get("skin_options_json") or "{}").get("part_seconds") or 5) >= 7:
                        required |= MEMORY_NODE_CLASSES  # issue #84: 7 s and 10 s parts need them
            elif job["mode"] == "lip_sync":
                required |= {"LoadAudio", "MiniMaxH3NativeAudioLock"}
                if not (AUDIOLOCK_NODE_DIR / "__init__.py").exists():
                    raise RuntimeError("Native AudioLock node is not installed")
                if not job.get("reference_audio_name"):
                    raise RuntimeError("Lip-sync job has no uploaded audio")
            skin_options = pika_options(job.get("workflow_variant")) if pika else json.loads(job.get("skin_options_json") or "null") or {}
            if skin_options.get("tail_steps"):
                required.add("MiniMaxH3AVTailDetailScheduleT8Advanced")
            skin_files = list((PIKA_TURBO4_FILES if pika_turbo else PIKA_FILES) if pika else SKIN_FILES)
            if skin_options.get("model") == "full":
                skin_files.append((SKIN_MODELS, "diffusion_models", SINGULARITY_FULL_MODEL))
            if skin_options.get("model") == "prism":   # issue #91
                skin_files.append((SKIN_MODELS, "diffusion_models", PRISM_MODEL))
            missing_files = [str(base / folder / name) for base, folder, name in skin_files
                             if not (base / folder / name).exists()]
            if missing_files:
                raise RuntimeError(f"The {'Pika' if pika else 'Singularity skin'} engine is not fully installed: " + ", ".join(missing_files))
        elif job["mode"] == "lip_sync":
            required |= {"KSamplerSelect", "LoadAudio", "MiniMaxH3NativeAudioLock"}
            if job["engine"] == "turbo":
                required |= {"MiniMaxH3TurboLoRA", "MiniMaxH3TurboSampler", "MiniMaxH3SigmaShift"}
            elif job["engine"] == "fused_sla":
                required |= {
                    "MiniMaxH3SigmaShift", "MiniMaxChunkFeedForward", "H3SLAAttention",
                    "VAEDecode", "SamplerCustomAdvanced", "BasicGuider",
                    "BasicScheduler", "RandomNoise",
                }
                required_files = [
                    MODELS / "diffusion_models" / FUSED_SLA_MODEL,
                    MODELS / "vae" / FUSED_VIDEO_VAE,
                    MODELS / "vae" / AUDIO_VAE,
                    FUSED_SLA_NODE_DIR / "__init__.py",
                    AUDIOLOCK_NODE_DIR / "__init__.py",
                ]
            elif job["engine"] != "standard":
                raise RuntimeError("Lip-sync supports the Standard, Turbo or Fused SLA engine")
            if (job.get("encoder") or "native") != "native":
                raise RuntimeError("Lip-sync requires the native 32B encoder")
            if not (AUDIOLOCK_NODE_DIR / "__init__.py").exists():
                raise RuntimeError("Native AudioLock node is not installed")
            if job["engine"] == "fused_sla":
                missing_files = [str(path) for path in required_files if not path.exists()]
                if missing_files:
                    raise RuntimeError("Fused H3 lip-sync is not fully installed: " + ", ".join(missing_files))
            if not job.get("reference_audio_name"):
                raise RuntimeError("Lip-sync job has no uploaded audio")
        elif job["mode"] == "reference" and job["engine"] != "fused_sla":
            required.add("MiniMaxH3ReferenceToVideo")
            if job["engine"] == "turbo":
                required |= {"LoraLoaderModelOnly", "KSamplerSelect", "MiniMaxH3SigmaShift"}
                if not (MODELS / "loras" / REF2VA_TURBO_LORA).exists():
                    raise RuntimeError(f"Ref2VA Turbo LoRA is not installed: {REF2VA_TURBO_LORA}")
            elif job["engine"] == "spectrum":
                required |= {"KSamplerSelect", "MiniMaxH3SigmaShift", "SpectrumApplyMiniMaxH3"}
            else:
                required.add("KSamplerSelect")
            if job.get("reference_audio_name"):
                required.add("LoadAudio")
            reference_videos = json.loads(job.get("reference_videos_json") or "[]")
            if reference_videos:
                required |= {"LoadVideo", "GetVideoComponents"}
            ref_path = MODELS / "diffusion_models" / REF2VA_MODEL
            if not ref_path.exists():
                raise RuntimeError(f"Reference model is not installed: {REF2VA_MODEL}")
        elif job["engine"] == "fused_sla":
            variant = job.get("workflow_variant") or ("ref2va" if job["mode"] == "reference" else "direct")
            required |= {
                "KSamplerSelect", "MiniMaxH3SigmaShift", "MiniMaxChunkFeedForward",
                "H3SLAAttention", "VAEDecode", "VAEDecodeAudio",
                "SamplerCustomAdvanced", "BasicGuider", "BasicScheduler", "RandomNoise",
            }
            required_files = [
                MODELS / "diffusion_models" / FUSED_SLA_MODEL,
                MODELS / "vae" / FUSED_VIDEO_VAE,
                FUSED_SLA_NODE_DIR / "__init__.py",
            ]
            workflow_path = FUSED_WORKFLOW_FILES.get(variant)
            if workflow_path is None or not workflow_path.exists():
                required_files.append(workflow_path or MODELS / "missing-official-workflow.json")
            if variant in {"derope", "dyrope"}:
                required |= {
                    "H3JerkOracle", "H3TimeSmear", "H3V2VInit", "H3InjectSchedule",
                    "H3ExactRecover", "H3JerkHeatmap", "H3AudioSmear", "H3AudioRecover",
                    "H3ClockRemap", "H3SaveHoldMap", "VAEEncode", "VAEEncodeAudio",
                }
                required_files.append(FUSED_MAINODES_DIR / "__init__.py")
            if variant in {"ref2va", "ref2va_multiref"}:
                required.add("MiniMaxH3ReferenceToVideo")
            if variant == "ref2va_multiref":
                reference_videos = json.loads(job.get("reference_videos_json") or "[]")
                if reference_videos:
                    required |= {"LoadVideo", "GetVideoComponents"}
                if job.get("reference_audio_name"):
                    required.add("LoadAudio")
            if variant == "dyrope":
                required |= {"H3DyRoPE", "LoraLoaderModelOnly"}
                required_files.append(MODELS / "loras" / FUSED_MOTION_ADAPTER)
            missing_files = [str(path) for path in required_files if not path.exists()]
            if missing_files:
                raise RuntimeError("H3 Fused SLA is not fully installed: " + ", ".join(missing_files))
        elif job["engine"] == "turbo":
            required |= {"MiniMaxH3TurboLoRA", "MiniMaxH3TurboSampler", "MiniMaxH3SigmaShift"}
            if int8_decode_needed("turbo", job.get("attention_mode") or "standard"):
                int8_vae = MODELS / "vae" / FUSED_VIDEO_VAE
                if not int8_vae.exists():
                    raise RuntimeError(f"The int8 option needs {int8_vae.name} in models/vae")
        elif job["engine"] == "spectrum":
            required |= {"KSamplerSelect", "MiniMaxH3SigmaShift", "SpectrumApplyMiniMaxH3"}
        else:
            required.add("KSamplerSelect")
        attention_mode = job.get("attention_mode") or "standard"
        required |= attention_node_classes(attention_mode)
        if steady_memory_needed(job["engine"], attention_mode):
            required.add(STEADY_MEMORY_NODE)
        missing = sorted(required - set(info))
        if missing:
            raise RuntimeError("ComfyUI is missing node classes: " + ", ".join(missing))

        seed = int(job["seed"])
        prefix = f"h3_bridge_{job['id']}"
        image_name = job.get("input_name")
        workflow_builder = "unknown"
        if job["engine"] == "swap":
            workflow_builder = "graph_spec_workflow"
            workflow = graph_spec_workflow(swap_options["graph"], prefix)
        elif job["engine"] == "post" and post_options.get("method") == H3_EDIT:
            # H3 edit LoRAs (issue #54): Ref2VA + DMAD 4-step + the task's LoRA over the prepared source clip.
            workflow_builder = "edit_workflow"
            workflow = edit_workflow(post_options, job["input_name"], prefix, seed)
        elif job["engine"] == "post" and post_options.get("method") == H3_DETAIL:
            # RTX VSR + H3 detail (issue #50): a short H3 pass with the source clip's own prompt and model.
            workflow_builder = "h3_detail_workflow"
            workflow = h3_detail_workflow(post_options, job["input_name"], prefix, seed)
        elif job["engine"] == "post":
            workflow_builder = "post_process_workflow"
            workflow = post_process_workflow(post_options, job["input_name"], prefix)
        elif ltx_workflow is not None:
            workflow_builder = ("ltx_reference_workflow" if job["mode"] == "reference" else
                                "official_ltx_template_workflow" if job.get("ltx_recipe") == "official" else "ltx_video_workflow")
            workflow = ltx_workflow
        elif job["engine"] == "ltx":
            workflow_builder = "ltx_lipsync_workflow"
            workflow = ltx_lipsync_workflow(
                job["prompt"], job["duration"], seed, prefix,
                audio_name=job["reference_audio_name"],
                first_frame_name=job["first_frame_name"],
                width=job["width"], height=job["height"],
            )
        elif job["engine"] == "omni":
            workflow_builder = "omni_workflow"
            reference_images = json.loads(job.get("reference_images_json") or "[]")
            if not reference_images and image_name:
                reference_images = [image_name]
            workflow = omni_workflow(
                job["prompt"], job["duration"], seed, prefix, job["width"], job["height"], reference_images,
                video_names=json.loads(job.get("reference_videos_json") or "[]"),
                audio_name=job.get("reference_audio_name"),
                include_audio=not bool(job.get("no_audio")),
            )
        elif job["engine"] in ("singularity", "pika"):
            pika = job["engine"] == "pika"
            workflow_builder = "pika_workflow" if pika else "singularity_workflow"
            skin_options = pika_options(job.get("workflow_variant")) if pika else json.loads(job.get("skin_options_json") or "null")
            reference_images = json.loads(job.get("reference_images_json") or "[]")
            if not reference_images and image_name and job["mode"] == "reference":
                reference_images = [image_name]
            first_frame_name = job.get("first_frame_name")
            last_frame_name = job.get("last_frame_name")
            if job["mode"] == "opening":
                first_frame_name = first_frame_name or image_name
            elif job["mode"] == "closing":
                last_frame_name = last_frame_name or image_name
            if not pika and job.get("workflow_variant") == "skin_app":
                workflow_builder = "singularity_app_workflow"
                workflow = singularity_app_workflow(
                    job["prompt"], job["duration"], seed, prefix, job["mode"], job["width"], job["height"],
                    first_frame_name=first_frame_name, last_frame_name=last_frame_name,
                    audio_name=job.get("reference_audio_name"), include_audio=not bool(job.get("no_audio")),
                    steps=job["steps"], options=skin_options,
                )
            else:
                long_parts = 1 if pika else int((skin_options or {}).get("parts") or 1)
                # Issue #88: a lip-sync long take is built in text mode (Context-Loop feeds each part its window of
                # the voice track); a first + last long take starts from end image 1 (each part gets its own below).
                long_lip_sync = long_parts > 1 and job["mode"] == "lip_sync"
                end_frames = json.loads(job.get("end_frames_json") or "[]") if long_parts > 1 else []
                workflow = singularity_workflow(
                    job["prompt"], LONG_TAKE_PART_SECONDS if long_parts > 1 else job["duration"], seed, prefix,
                    "skin_max" if pika else job.get("workflow_variant") or "skin_god",
                    job["width"], job["height"], reference_images, mode="text" if long_lip_sync else job["mode"],
                    first_frame_name=first_frame_name, last_frame_name=end_frames[0] if end_frames else last_frame_name,
                    video_names=json.loads(job.get("reference_videos_json") or "[]"),
                    audio_name=None if long_lip_sync else job.get("reference_audio_name"),
                    include_audio=not bool(job.get("no_audio")),
                    steps=job["steps"], options=skin_options,
                    locked_audio_name=job.get("source_audio_name") if long_parts == 1 and job["mode"] == "reference"
                    else None,
                )
                if long_parts > 1:
                    # Issue #65: the same graph, run part by part through Context-Loop.
                    workflow_builder = "singularity_long_take_workflow"
                    parts = long_take_parts(job["prompt"])
                    if len(parts) != long_parts:
                        raise RuntimeError(f"Long take needs {long_parts} prompt parts, found {len(parts)}")
                    workflow = long_take_workflow(
                        workflow, parts, seed, job["steps"], job["width"], job["height"],
                        run_name=f"bridge_{job['id']}", include_audio=not bool(job.get("no_audio")),
                        continuity=(skin_options or {}).get("continuity") or "visual",
                        part_seconds=int((skin_options or {}).get("part_seconds") or LONG_TAKE_PART_SECONDS),
                        end_frame_names=end_frames or None,
                        cuts=list((skin_options or {}).get("part_cuts") or []) or None,
                        source_audio_path=(INPUT / job["reference_audio_name"]).as_posix() if long_lip_sync
                        else locked_soundtrack_path(job, long_parts))
                    if int((skin_options or {}).get("part_seconds") or LONG_TAKE_PART_SECONDS) >= 7:
                        workflow = apply_memory_nodes(workflow)  # issue #84
            if single_job_needs_memory_nodes(pika, int((skin_options or {}).get("parts") or 1), job["duration"]):
                # Issue #97: single jobs over 7 s (up to 10 s at 1 MP, 15 s at 0.8 MP) get the memory nodes the
                # long-take parts of that length were measured with.
                workflow = apply_memory_nodes(workflow)
        elif job["mode"] == "lip_sync":
            if job["engine"] == "fused_sla":
                workflow_builder = "fused_sla_audio_lock_workflow"
                workflow = fused_sla_audio_lock_workflow(
                    job["prompt"], job["duration"], seed, prefix,
                    audio_name=job["reference_audio_name"],
                    first_frame_name=job.get("first_frame_name"),
                    last_frame_name=job.get("last_frame_name"),
                    steps=job["steps"], width=job["width"], height=job["height"],
                    megapixels=job.get("megapixels"), aspect_ratio=job.get("aspect_ratio"),
                )
            else:
                workflow_builder = "native_audio_lock_workflow"
                workflow = native_audio_lock_workflow(
                    job["prompt"], job["duration"], seed, prefix,
                    audio_name=job["reference_audio_name"],
                    first_frame_name=job.get("first_frame_name"),
                    last_frame_name=job.get("last_frame_name"),
                    steps=job["steps"], width=job["width"], height=job["height"],
                    megapixels=job.get("megapixels"), aspect_ratio=job.get("aspect_ratio"),
                    encoder=encoder,
                    turbo=job["engine"] == "turbo", turbo_profile=job.get("turbo_profile") or "v1",
                )
        elif job["mode"] == "reference" and job["engine"] != "fused_sla":
            workflow_builder = "reference_workflow"
            reference_images = json.loads(job.get("reference_images_json") or "[]")
            if not reference_images and image_name:
                reference_images = [image_name]
            workflow = reference_workflow(
                job["prompt"], job["duration"], seed, prefix, reference_images[0] if reference_images else None,
                audio_name=job.get("reference_audio_name"),
                steps=job["steps"], width=job["width"], height=job["height"],
                megapixels=job.get("megapixels"), aspect_ratio=job.get("aspect_ratio"),
                spectrum=job["engine"] == "spectrum", turbo=job["engine"] == "turbo", encoder=encoder,
                image_names=reference_images, video_names=json.loads(job.get("reference_videos_json") or "[]"),
                include_audio=not bool(job.get("no_audio")),
            )
        elif job["engine"] == "fused_sla":
            variant = job.get("workflow_variant") or ("ref2va" if job["mode"] == "reference" else "direct")
            first_frame_name = job.get("first_frame_name")
            last_frame_name = job.get("last_frame_name")
            if job["mode"] == "opening":
                first_frame_name = first_frame_name or image_name
            elif job["mode"] == "closing":
                last_frame_name = last_frame_name or image_name
            reference_images = json.loads(job.get("reference_images_json") or "[]")
            if not reference_images and job["mode"] == "reference" and image_name:
                reference_images = [image_name]
            reference_videos = json.loads(job.get("reference_videos_json") or "[]")
            workflow_builder = f"official_{variant}_workflow"
            workflow = official_fused_workflow(
                variant, job["prompt"], job["duration"], seed, prefix,
                first_frame_name=first_frame_name,
                last_frame_name=last_frame_name,
                reference_image_name=reference_images[0] if reference_images else None,
                reference_image_names=reference_images if variant == "ref2va_multiref" else None,
                reference_video_names=reference_videos if variant == "ref2va_multiref" else None,
                reference_audio_name=job.get("reference_audio_name") if variant == "ref2va_multiref" else None,
                steps=job["steps"], width=job["width"], height=job["height"],
                megapixels=job.get("megapixels"), aspect_ratio=job.get("aspect_ratio"),
                include_audio=not bool(job.get("no_audio")),
            )
        else:
            first_frame_name = job.get("first_frame_name")
            last_frame_name = job.get("last_frame_name")
            if job["mode"] == "opening":
                first_frame_name = first_frame_name or image_name
            elif job["mode"] == "closing":
                last_frame_name = last_frame_name or image_name
            workflow_builder = {
                "turbo": turbo_workflow,
                "spectrum": spectrum_workflow,
                "standard": standard_workflow,
            }[job["engine"]]
            workflow_builder_name = f"{workflow_builder.__name__}"
            workflow_options = {
                "first_frame_name": first_frame_name,
                "last_frame_name": last_frame_name,
                "steps": job["steps"], "width": job["width"], "height": job["height"],
                "megapixels": job.get("megapixels"), "aspect_ratio": job.get("aspect_ratio"),
                "encoder": encoder,
                "include_audio": not bool(job.get("no_audio")),
            }
            if job["engine"] == "turbo":
                workflow_options["turbo_profile"] = job.get("turbo_profile") or "v1"
            workflow = workflow_builder(
                job["prompt"], job["duration"], seed, prefix, **workflow_options,
            )
            workflow_builder = workflow_builder_name

        workflow = apply_attention_mode(workflow, attention_mode)
        if int8_decode_needed(job["engine"], attention_mode):
            workflow = apply_int8_decode(workflow)
        if steady_memory_needed(job["engine"], attention_mode):
            workflow = apply_steady_memory(workflow)
        # Context-Loop long takes: the card shows "Part k/N" and plays each part as soon as
        # Context-Loop saves it (user 2026-11-22: the card only said "step x/8", which restarts every part).
        long_take = long_take_info(workflow)
        if long_take:
            long_take_start, long_take_since = long_take_start_clip(workflow), time.time()
            runtime["long_take"] = {**long_take, "saved": long_take_saved_count(
                long_take_saved_parts(OUTPUT, long_take["run"]), long_take_start, long_take_since)}
        runtime["workflow"] = {
            "builder": workflow_builder,
            "attention_mode": attention_mode,
            "node_count": len(workflow),
            "node_classes": sorted({str(node.get("class_type")) for node in workflow.values()}),
            "nodes": workflow_node_values(workflow),
        }
        update_job(job["id"], runtime=runtime)

        # Issue #84: more than 3 parts run as batches of 3 on the same Context-Loop run, one prompt after another
        # inside this job (RAM climbs per part within one prompt and resets between them).
        # Issue #91: a cut back starts a batch, so its master frame can be taken from the parts saved before it.
        part_cuts = list((json.loads(job.get("skin_options_json") or "null") or {}).get("part_cuts") or []) if long_take else []
        cut_breaks = tuple(index + 1 for index, cut in enumerate(part_cuts) if cut == "cutback")
        # Issue #95: 15 s parts run 2 per batch (two of them already took 45 GB of RAM in one prompt).
        batch_size = long_take_batch_size(int((json.loads(job.get("skin_options_json") or "null") or {})
                                              .get("part_seconds") or LONG_TAKE_PART_SECONDS)) if long_take else 0
        batch_graphs = (long_take_batches(workflow, long_take["parts"], prefix, size=batch_size, breaks=cut_breaks)
                        if long_take else [workflow])
        master_frame = None
        if len(batch_graphs) > 1:
            runtime["long_take"]["batches"] = len(batch_graphs)
            update_job(job["id"], runtime=runtime)
        timeline = JobTimeline(workflow)
        comfy_log = LOGS / "comfy-8190.log"
        log_start = log_offset(comfy_log)
        listening_pid = getattr(self.comfy, "_listening_pid", None)
        comfy_pid = await asyncio.to_thread(listening_pid) if listening_pid else None
        diagnostics = {
            "graph": workflow_graph(workflow),
            "host_at_start": await asyncio.to_thread(host_snapshot),
            "comfy_pid": comfy_pid,
        }

        def diagnostics_payload() -> dict:
            return {**diagnostics, "timeline": timeline.as_dict(),
                    "comfy_log": comfy_log_lines(comfy_log, log_start)}

        update_job(job["id"], metrics={"diagnostics": diagnostics_payload()})

        recovered_prompt = recovered_prompt or {}
        client_id = recovered_prompt.get("client_id") or str(uuid.uuid4())
        prompt_id: str | None = recovered_prompt.get("prompt_id")
        if not prompt_id:
            # A previous bridge process may have submitted this job and died
            # before persisting its prompt ID.  Claim that prompt rather than
            # enqueueing a duplicate.
            existing = await self._claim_existing_prompt(job["id"])
            if existing:
                prompt_id = existing["prompt_id"]
                client_id = existing.get("client_id") or client_id
        started = time.monotonic()
        sampling_started: float | None = None
        # A swap job samples one ~5 s window after another; count the sampler runs so the card can say
        # "window k/N" (the swap options give N and the steps per window).
        swap_meta = json.loads(job.get("swap_options_json") or "null") if job["engine"] == "swap" else None
        swap_window_steps = int(swap_meta.get("steps") or 0) if swap_meta and int(swap_meta.get("windows") or 0) > 1 else 0
        swap_window = {"index": 0, "last": float("inf")}
        # The user's spill rules (issue #82): watch every GPU sample for a spill, time each real sampling step, and
        # cancel under the step limits unless the job has "No limits". After a spill or a rule cancel ComfyUI
        # restarts before the next job.
        step_state = {"step": 0, "total": 0}
        # The spill rules time the sampler's own steps only (issue #91: a resumed long-take batch's frame-loading bar,
        # 300/350, overwrote the step and a healthy 88 s/step batch was canceled as "step 300/350 ran 453 s").
        sampler_state = {"step": 0, "total": 0}
        spill_watch, step_clock = SpillWatch(), StepClock()
        try:
            skin_parts = int((json.loads(job.get("skin_options_json") or "null") or {}).get("parts") or 1)
        except (TypeError, ValueError, AttributeError):
            skin_parts = 1
        long_take_job = job["engine"] == "singularity" and skin_parts > 1
        part_seconds_option = int((json.loads(job.get("skin_options_json") or "null") or {}).get("part_seconds")
                                  or LONG_TAKE_PART_SECONDS) if long_take_job else 0
        clip_seconds = float(part_seconds_option if long_take_job else (job.get("duration") or 0))
        megapixels = (int(job.get("width") or 0) * int(job.get("height") or 0)) / 1_000_000
        rule_step_limit = step_limit(clip_seconds, megapixels)
        single_short_job = not long_take_job and 0 < clip_seconds <= SHORT_JOB_SECONDS and job["engine"] != "post"
        no_limits = bool(job.get("no_limits"))
        runtime["spill_rules"] = {"step_limit_seconds": rule_step_limit, "single_short_job": single_short_job,
                                  "no_limits": no_limits}
        ws_ready = asyncio.Event()
        ws_stop = asyncio.Event()
        # Issue #117: once every batch has finished, the live feed may still deliver queued events; they must not
        # move the job (now verifying or completed) back to running.
        progress_feed = {"open": True}

        async def on_comfy_message(message: dict):
            nonlocal sampling_started
            if not progress_feed["open"]:
                return
            data = message.get("data") or {}
            event_prompt_id = data.get("prompt_id")
            if not prompt_id or event_prompt_id != prompt_id:
                return

            event_type = message.get("type")
            elapsed = max(0.0, time.monotonic() - started)
            timeline.record(event_type, data, elapsed)
            historical_eta = max(0.0, estimated_total - elapsed) if estimated_total else None

            if event_type == "execution_start":
                if update_running_job(job["id"], status="running", phase="starting", eta_seconds=historical_eta):
                    self._update_parent_progress(job, "starting", 0, historical_eta)
                return

            if event_type == "executing":
                node_id = str(data.get("node")) if data.get("node") is not None else None
                if node_id == SAMPLER_NODE_ID:
                    if sampling_started is None:
                        sampling_started = time.monotonic()
                    if update_running_job(job["id"], status="running", phase="sampling"):
                        self._update_parent_progress(job, "sampling", 0, historical_eta)
                elif sampling_started is not None and node_id is not None:
                    if update_running_job(job["id"], status="running", phase="processing", progress=1,
                                          eta_seconds=historical_eta):
                        self._update_parent_progress(job, "processing", 1, historical_eta)
                return

            if event_type == "progress":
                try:
                    value = float(data.get("value", 0))
                    total = int(float(data.get("max", 0)))
                except (TypeError, ValueError):
                    return
                if total <= 0:
                    return
                if sampling_started is None:
                    sampling_started = time.monotonic()
                if swap_window_steps and total == swap_window_steps:
                    if value < swap_window["last"]:           # a new window's sampler started
                        swap_window["index"] += 1
                        runtime.setdefault("swap", {})["window_now"] = swap_window["index"]
                        update_job(job["id"], runtime=runtime)
                    swap_window["last"] = value
                fraction = min(1.0, max(0.0, value / total))
                step = min(total, max(0, int(round(value))))
                step_state["step"], step_state["total"] = step, total
                progress_node = str(data.get("node")) if data.get("node") is not None else None
                # Context-Loop runs later parts as an expanded copy of the loop: the sampler then reports as
                # "<prefix>.14" (ComfyUI GraphBuilder ids), so the last segment names it.
                if progress_node is None or progress_node.rsplit(".", 1)[-1] == SAMPLER_NODE_ID:
                    sampler_state["step"], sampler_state["total"] = step, total
                seen = runtime.setdefault("progress_nodes", [])
                if progress_node and progress_node not in seen and len(seen) < 40:
                    seen.append(progress_node)   # which nodes reported progress (run details, for diagnosis)
                sample_elapsed = max(0.0, time.monotonic() - sampling_started)
                step_eta = ((total - value) * sample_elapsed / value) if value > 0 else None
                candidates = [eta for eta in (step_eta, historical_eta) if eta is not None]
                eta = max(candidates) if candidates else None
                if update_running_job(
                    job["id"], status="running", phase="sampling", progress=fraction,
                    step=step, total_steps=total,
                    eta_seconds=round(max(0.0, eta), 1) if eta is not None else None,
                ):
                    self._update_parent_progress(job, "sampling", fraction, eta)
                return

            if event_type == "executed" and str(data.get("node")) == SAMPLER_NODE_ID:
                if update_running_job(job["id"], status="running", phase="processing", progress=1,
                                      eta_seconds=historical_eta):
                    self._update_parent_progress(job, "processing", 1, historical_eta)

        monitor_task = asyncio.create_task(
            self.comfy.monitor_progress(client_id, on_comfy_message, ws_ready, ws_stop)
        )
        try:
            try:
                await asyncio.wait_for(ws_ready.wait(), timeout=5)
            except asyncio.TimeoutError:
                pass

            peak = {}
            samples = []
            polls = 0
            # The list's tail can be re-split while it is walked (issue #86); the iterator reads it by index.
            for batch_index, batch_graph in enumerate(batch_graphs):
                batch_ram_mib = 0
                if batch_index:  # the next batch of the same take: a new prompt
                    prompt_id = None
                    sampler_state["step"], sampler_state["total"] = 0, 0   # nothing timed until its sampler runs
                first_part = long_take_batch_first(batch_graph)
                if first_part and first_part in cut_breaks:
                    master_frame = await self._long_take_master_frame(job, long_take["run"], part_cuts, first_part)
                    runtime["long_take"]["master_frame"] = {"part": first_part, "from_part": master_frame[1]}
                if master_frame:   # from the first cut back on, every batch gets the latest master frame
                    batch_graph = add_master_frame(batch_graph, master_frame[0])
                    runtime["long_take"]["batch"] = batch_index + 1
                    update_job(job["id"], runtime=runtime)
                if not prompt_id:
                    await self._unload_other_engine_family(job)
                    prompt_id = await self.comfy.submit(batch_graph, client_id)
                update_job(
                    job["id"], status="running", phase="starting", prompt_id=prompt_id,
                    progress=0, step=0, total_steps=0,
                    eta_seconds=round(estimated_total, 1) if estimated_total else None,
                )
                runtime.setdefault("comfy", {})["prompt_id"] = prompt_id
                update_job(job["id"], runtime=runtime)
                consecutive_history_failures = 0
                consecutive_comfy_down_failures = 0
                total_history_failures = 0
                refusals = RefusalClock()   # issue #123
                # Keep polling until Comfy reports completion, the prompt becomes
                # unreachable, or the user cancels the job. Generation time is
                # deliberately unbounded because H3 runtime varies sharply with
                # duration, resolution, VRAM, and model offload behavior.
                while True:
                    if job["id"] in self.cancelled:
                        raise RuntimeError("Generation canceled")
                    if long_take:
                        saved = long_take_saved_count(await asyncio.to_thread(long_take_saved_parts, OUTPUT, long_take["run"]),
                                                      long_take_start, long_take_since)
                        if saved != runtime["long_take"]["saved"]:
                            runtime["long_take"]["saved"] = saved
                            update_job(job["id"], runtime=runtime)
                    history, history_error = await self._read_comfy_history(prompt_id)
                    if history_error is not None:
                        consecutive_history_failures += 1
                        total_history_failures += 1
                        poll_error = self._error_text(history_error)
                        observation = await self._observe_comfy_prompt(prompt_id)
                        queue_state = observation["queue_state"]
                        queue_available = bool(observation["queue_available"])
                        server_ready = bool(observation["server_ready"])
                        process_alive = bool(observation["process_alive"])
                        process_pid = observation["process_pid"]
                        # A prompt visible in either Comfy queue is definitive
                        # evidence that the generation is still owned by Comfy.
                        # A responsive queue, live process, or listening port is
                        # also enough to classify this as transport noise rather
                        # than a terminal generation failure.
                        if queue_state or queue_available or server_ready or process_alive:
                            consecutive_comfy_down_failures = 0
                        else:
                            consecutive_comfy_down_failures += 1
                        refused_seconds = refusals.note(isinstance(history_error, httpx.ConnectError)
                                                        and bool(observation["queue_refused"]) and not server_ready)
                        runtime.setdefault("comfy", {})["history_poll"] = {
                            "status": "retrying",
                            "consecutive_failures": consecutive_history_failures,
                            "server_ready": server_ready,
                            "queue_available": queue_available,
                            "queue_state": queue_state,
                            "queue_error": observation["queue_error"],
                            "process_alive": process_alive,
                            "process_pid": process_pid,
                            "consecutive_comfy_down_failures": consecutive_comfy_down_failures,
                            "refused_seconds": round(refused_seconds, 1),
                            "total_failures": total_history_failures,
                            "last_error": poll_error,
                            "last_attempt_at": now_iso(),
                        }
                        if refused_seconds >= COMFY_REFUSED_DEAD_SECONDS:
                            runtime["comfy"]["history_poll"]["status"] = "dead"
                            update_job(job["id"], runtime=runtime)
                            self.crash_restart_pending = True
                            raise comfy_dead_error(refused_seconds, process_pid if process_alive else None)
                        # Do not fail solely because /history and /system_stats
                        # timed out.  Only terminalize after the queue endpoint is
                        # also unavailable and neither the configured process nor
                        # its listening port can be found.
                        if not queue_available and not server_ready and not process_alive and consecutive_comfy_down_failures >= 3:
                            update_job(job["id"], runtime=runtime)
                            raise RuntimeError(
                                "ComfyUI process and prompt became unreachable while this generation was running"
                            )
                        if consecutive_history_failures == 1 or consecutive_history_failures % 5 == 0:
                            update_job(
                                job["id"],
                                status="running",
                                **history_retry_phase(sampling_started),
                                runtime=runtime,
                                error=None,
                            )
                        await asyncio.sleep(5)
                        continue

                    if consecutive_history_failures:
                        runtime.setdefault("comfy", {})["history_poll"] = {
                            "status": "recovered",
                            "consecutive_failures": consecutive_history_failures,
                            "server_ready": True,
                            "consecutive_comfy_down_failures": 0,
                            "total_failures": total_history_failures,
                            "recovered_at": now_iso(),
                        }
                        update_job(job["id"], runtime=runtime, error=None)
                        consecutive_history_failures = 0
                        consecutive_comfy_down_failures = 0
                        refusals.note(False)

                    sample = await asyncio.to_thread(gpu_sample, comfy_pid)
                    rule_now = time.monotonic()
                    if sample:
                        spilling = spill_watch.feed(sample, rule_now)
                        spill_state = runtime.get("spill") or {}
                        if spilling and not spill_state.get("active"):
                            runtime["spill"] = {"active": True, "detected_at": now_iso(), "sample": spill_watch.last,
                                                "no_limits": no_limits}
                            self.spill_restart_pending = True   # the user's rule: restart before the next job
                            update_job(job["id"], runtime=runtime)
                        elif not spilling and spill_state.get("active"):
                            spill_state.update(active=False, longest_seconds=round(spill_watch.longest))
                            update_job(job["id"], runtime=runtime)
                    step_seconds = step_clock.feed(sampler_state["step"], sampler_state["total"], rule_now)
                    if not no_limits:
                        reason = rule_cancel_reason(
                            step_seconds=step_seconds, step=sampler_state["step"], total=sampler_state["total"],
                            limit=rule_step_limit, single_short_job=single_short_job,
                            running_seconds=rule_now - started)
                        if reason:
                            self.spill_restart_pending = True
                            runtime["spill_rules"]["canceled"] = reason
                            update_job(job["id"], runtime=runtime)
                            await self._cancel_comfy_prompt(prompt_id)
                            raise RuntimeError(reason)
                    if sample:
                        samples.append({"at_seconds": round(time.monotonic() - started, 1), **sample})
                        if (sample.get("vram_used_mib") or 0) > (peak.get("vram_used_mib") or 0):
                            peak = sample
                        batch_ram_mib = max(batch_ram_mib, sample.get("ram_used_mib") or 0)
                    polls += 1
                    if polls % DIAGNOSTICS_PERSIST_POLLS == 0:
                        update_job(job["id"], metrics={"diagnostics": diagnostics_payload(),
                                                       "samples": keep_samples(samples)})
                    if history:
                        status = history.get("status", {})
                        if status.get("status_str") == "error" or not status.get("completed", False):
                            messages = status.get("messages", [])
                            errors = [m for m in messages if m and m[0] == "execution_error"]
                            if errors:
                                raise RuntimeError("ComfyUI execution error: " + json.dumps(errors[-1][1], ensure_ascii=False)[:7500])
                        if status.get("completed"):
                            break
                    await asyncio.sleep(5)
                if batch_index < len(batch_graphs) - 1:  # an earlier batch's partial take is not the result
                    for partial in OUTPUT.glob(f"{prefix}_batch{batch_index + 1}_*"):
                        partial.unlink(missing_ok=True)
                    # Issue #86: a batch over ~55 GB of RAM -> the rest of the take runs 2 parts per batch.
                    rest = long_take_rest_after(workflow, batch_graphs, batch_index, batch_ram_mib, long_take["parts"],
                                                prefix, cut_breaks) if long_take else None
                    if rest:
                        batch_graphs[batch_index + 1:] = rest
                        runtime["long_take"].update(batches=len(batch_graphs), batch_parts=LONG_TAKE_SMALL_BATCH_PARTS,
                                                    batch_ram_gb=round(batch_ram_mib / 1024, 1))
                        update_job(job["id"], runtime=runtime)

            progress_feed["open"] = False   # every batch finished: later feed events are stale (issue #117)
            elapsed = time.monotonic() - started
            eta = max(0.0, estimated_total - elapsed) if estimated_total else None
            update_job(
                job["id"], status="verifying", phase="verifying", progress=1,
                eta_seconds=round(eta, 1) if eta is not None else None,
            )
            self._update_parent_progress(job, "verifying", 1, eta)
            video = None
            # SaveVideo can finish just after the completed history response;
            # give the filesystem a short grace period before declaring the
            # output missing.
            for _ in range(12):
                video = find_video(
                    prefix,
                    exact_prefix=job["engine"] == "fused_sla" and (job.get("workflow_variant") or "direct") in {"derope", "dyrope"},
                )
                if video:
                    break
                await asyncio.sleep(5)
            if not video:
                raise RuntimeError("ComfyUI completed but no MP4 was found")
            if long_take and cut_breaks:
                await self._trim_cutback_heads(video, long_take, part_cuts, skin_options or {})
            if (job["engine"] == "post" and post_options and post_options.get("method") == H3_DETAIL
                    and post_options.get("pad_frames")):
                # Issue #108: H3 ran on the clip padded up to 17n+5 frames; cut the padding off again.
                await self._trim_h3_detail_output(video, post_options)
            if job["engine"] == "post" and post_options and needs_rate_step(post_options):
                # RIFE 60 fps (issue #52): the graph made 120 fps; keep every second frame, on the CPU.
                await self._decimate_output(video, post_options)
            if job["engine"] == "post" and post_options and post_saved_without_sound(post_options):
                # Issue #119: the graph saved the picture alone; put the source's own sound back.
                await self._restore_source_sound(video, INPUT / job["input_name"])
            probe = await asyncio.to_thread(
                media_probe, video, require_audio=not bool(job.get("no_audio"))
            )
            reference_check = None
            if job["engine"] == "ltx" and job["mode"] == "reference":
                sheets = json.loads(job.get("reference_images_json") or "[]") or [job.get("input_name")]
                reference_check = await asyncio.to_thread(sheet_frames, video, INPUT / sheets[0])
                if reference_check["shows_sheet"]:
                    raise ReferenceSheetShown(video, reference_check)

            if job.get("sequence_id") and job["sequence_index"] < job["sequence_total"]:
                frame_name = f"sequence_{job['sequence_id']}_shot{job['sequence_index']:02d}_last.png"
                frame_path = INPUT / frame_name
                await asyncio.to_thread(
                    extract_last_frame, video, frame_path,
                    int(job["width"]), int(job["height"]),
                )
                with connect() as db:
                    next_job = db.execute(
                        "SELECT id FROM jobs WHERE sequence_id=? AND sequence_index=?",
                        (job["sequence_id"], job["sequence_index"] + 1),
                    ).fetchone()
                    if not next_job:
                        raise RuntimeError("The next sequence shot is missing")
                    now = now_iso()
                    db.execute(
                        """UPDATE jobs SET first_frame_path=?,first_frame_name=?,updated_at=?
                           WHERE id=?""",
                        (str(frame_path), frame_name, now, next_job["id"]),
                    )
                    db.execute(
                        """UPDATE sequence_items SET continuity_frame_path=?
                           WHERE sequence_id=? AND item_index=?""",
                        (str(frame_path), job["sequence_id"], job["sequence_index"]),
                    )

            elapsed = round(time.monotonic() - started, 1)
            metrics = {
                "generation_seconds": elapsed, "peak_gpu": peak,
                "samples": keep_samples(samples), "ffprobe": probe,
                "diagnostics": diagnostics_payload(),
            }
            if reference_check is not None:
                metrics["reference_check"] = reference_check
                metrics["reference_retries"] = reference_retries or []
            update_job(
                job["id"], status="completed", phase="completed", progress=1,
                eta_seconds=0, output_path=str(video), metrics=metrics,
                finished_at=now_iso(), error=None,
            )
            organized = await asyncio.to_thread(finalize_completed_asset, "job", job["id"])
            if organized:
                video = organized

            if job.get("sequence_id"):
                with connect() as db:
                    db.execute(
                        """UPDATE sequence_items SET status='completed',clip_path=?
                           WHERE sequence_id=? AND item_index=?""",
                        (str(video), job["sequence_id"], job["sequence_index"]),
                    )
                index = int(job["sequence_index"])
                total = int(job["sequence_total"])
                update_sequence(
                    job["sequence_id"], status="running", phase="between_shots",
                    current_item=index, progress=min(0.98, index / total), eta_seconds=None,
                )
                if index == total:
                    try:
                        await self.assemble_sequence(job["sequence_id"])
                    except asyncio.CancelledError:
                        raise
                    except Exception as exc:
                        # The final child MP4 has already passed validation.
                        # Keep it completed even if only final assembly fails.
                        update_sequence(
                            job["sequence_id"], status="failed", phase="failed",
                            eta_seconds=None, error=str(exc)[:8000], finished_at=now_iso(),
                        )
        finally:
            progress_feed["open"] = False
            ws_stop.set()
            try:
                await asyncio.wait_for(monitor_task, timeout=3)
            except (asyncio.TimeoutError, asyncio.CancelledError):
                monitor_task.cancel()
                await asyncio.gather(monitor_task, return_exceptions=True)

    @staticmethod
    def _kill_process_tree(process: subprocess.Popen):
        if process.poll() is not None:
            return
        if sys.platform == "win32":
            subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"], capture_output=True, timeout=30)
        else:
            process.kill()
        try:
            process.wait(timeout=30)
        except subprocess.TimeoutExpired:
            pass

    async def _trim_cutback_heads(self, video, long_take: dict, cuts: list[str], options: dict) -> None:
        """Issue #91: drop the first frames of every cut-back part (a reference-picture flash at the hard cut)."""
        starts = long_take_part_starts(long_take["parts"], options.get("continuity") or "visual",
                                       int(options.get("part_seconds") or LONG_TAKE_PART_SECONDS), cuts)
        ranges = [(starts[index], starts[index] + CUTBACK_TRIM_FRAMES) for index, cut in enumerate(cuts) if cut == "cutback"]
        video = Path(video)
        part = video.with_name(video.stem + "_trim_part.mp4")
        out = await asyncio.to_thread(subprocess.run, cutback_trim_command(video, part, ranges),
                                      capture_output=True, text=True, timeout=900)
        if out.returncode or not part.is_file():
            part.unlink(missing_ok=True)
            raise RuntimeError("Could not trim the cut back: " + (out.stderr.strip().splitlines() or ["unknown"])[-1])
        part.replace(video)

    async def _long_take_master_frame(self, job: dict, run: str, cuts: list[str], part: int) -> tuple[str, int]:
        """Issue #91: the last frame of the latest wide part before cut-back part `part`, saved small (~0.33 MP, like
        the lab's 768x436 master frame) as an input picture. Returns (input name, the part it came from)."""
        source_part = long_take_master_part(cuts, part)
        saved = await asyncio.to_thread(long_take_saved_parts, OUTPUT, run)
        if not source_part or len(saved) < source_part:
            raise RuntimeError(f"Part {part} cuts back to the wide, but part {source_part}'s clip is not saved")
        frame = TEMP / f"h3_bridge_{job['id']}_master_{part}.png"
        out = await asyncio.to_thread(subprocess.run, ["ffmpeg", "-v", "error", "-y", "-sseof", "-0.1", "-i",
                                      str(saved[source_part - 1]), "-frames:v", "1", "-update", "1", str(frame)],
                                      capture_output=True, text=True, timeout=120)
        if out.returncode or not frame.is_file():
            raise RuntimeError("Could not take the master frame: " + (out.stderr.strip().splitlines() or ["unknown"])[-1])
        prepared, _ = await asyncio.to_thread(prepare_reference, frame, "layout", None, INPUT)
        frame.unlink(missing_ok=True)
        return prepared.name, source_part

    @staticmethod
    async def _trim_h3_detail_output(video, options: dict):
        """Replace the padded H3 detail clip by its first `out_frames` frames, in place (issue #108)."""
        video = Path(video)
        part = video.with_name(video.stem + "_trimmed_part.mp4")
        out = await asyncio.to_thread(subprocess.run, h3_detail_trim_command(options, video, part),
                                      capture_output=True, text=True, timeout=900)
        if out.returncode or not part.is_file():
            part.unlink(missing_ok=True)
            raise RuntimeError("Could not trim the H3 detail clip back to its length: "
                               + (out.stderr.strip().splitlines() or ["unknown"])[-1])
        part.replace(video)

    @staticmethod
    async def _restore_source_sound(video, source: Path):
        """Replace a post-process clip saved without sound by the same picture with the source's sound (issue #119)."""
        video = Path(video)
        probe = await asyncio.to_thread(subprocess.run, ["ffprobe", "-v", "error", "-show_entries", "format=duration",
                                        "-of", "default=nw=1:nk=1", str(video)], capture_output=True, text=True, timeout=60)
        try:
            seconds = float(probe.stdout.strip())
        except ValueError:
            raise RuntimeError("Could not read the processed clip's length: " + (probe.stderr.strip() or "no duration"))
        part = video.with_name(video.stem + "_sound_part.mp4")
        errors = []
        for command in source_sound_commands(video, source, part, seconds):
            out = await asyncio.to_thread(subprocess.run, command, capture_output=True, text=True, timeout=900)
            if not out.returncode and part.is_file():
                part.replace(video)
                return
            part.unlink(missing_ok=True)
            errors.append((out.stderr.strip().splitlines() or ["unknown"])[-1])
        raise RuntimeError("Could not put the source's sound back on the clip: " + " / ".join(errors))

    @staticmethod
    async def _decimate_output(video, options: dict):
        """Replace a RIFE x5 (120 fps) clip by its every-second-frame 60 fps version, in place."""
        video = Path(video)
        part = video.with_name(video.stem + "_60fps_part.mp4")
        out = await asyncio.to_thread(subprocess.run, decimate_command(options, video, part),
                                      capture_output=True, text=True, timeout=900)
        if out.returncode or not part.is_file():
            part.unlink(missing_ok=True)
            raise RuntimeError("Could not make the 60 fps version: " + (out.stderr.strip().splitlines() or ["unknown"])[-1])
        part.replace(video)

    async def _run_ltx_upscale_job(self, job: dict, options: dict, estimated_total: float | None):
        """LTX x2 + refine (issue #111): every piece of the prepared clip through the LTX graph in order, each piece
        after the first pinned to the previous piece's refined frame at the same source frame, then the pieces joined
        with a crossfade over each overlap and cut back to the clip's own frame count. A random seed per piece."""
        source = INPUT / (job.get("input_name") or "")
        if not job.get("input_name") or not source.is_file():
            raise RuntimeError("The source video for this post-process job is missing")
        missing = [str(path) for path in post_required_files(options) if not path.exists()]
        if missing:
            raise RuntimeError("LTX model is not installed: " + ", ".join(missing))
        await self.comfy.ensure_started()
        await self._unload_other_engine_family(job)   # the LTX 22B model does not fit next to H3's on 10 GB
        info = await self.comfy.object_info()
        absent = sorted(post_node_classes(options) - set(info))
        if absent:
            raise RuntimeError("ComfyUI is missing node classes: " + ", ".join(absent))
        pieces = options["pieces"]
        prefix = f"h3_bridge_{job['id']}"
        output = OUTPUT / f"{prefix}_00001_.mp4"
        seeds = [secrets.randbits(63) for _ in pieces]
        runtime = await self.comfy.runtime_metadata()
        runtime.update({"job": {"mode": job["mode"], "engine": job["engine"], "method": options["method"],
                                "width": job["width"], "height": job["height"], "duration": job["duration"],
                                "no_audio": bool(job.get("no_audio"))},
                        "pieces": [{**piece, "seed": seed} for piece, seed in zip(pieces, seeds)]})
        update_job(job["id"], status="running", phase="sampling", progress=0, step=0, total_steps=len(pieces),
                   runtime=runtime, eta_seconds=round(estimated_total, 1) if estimated_total else None)
        started = time.monotonic()
        parts: list[Path] = []
        leftovers: list[Path] = []
        work = TEMP / f"{prefix}_ltx"
        shutil.rmtree(work, ignore_errors=True)
        work.mkdir(parents=True)
        try:
            for index, (piece, seed) in enumerate(zip(pieces, seeds)):
                if job["id"] in self.cancelled:
                    raise RuntimeError("Generation canceled")
                update_job(job["id"], phase="sampling", step=index + 1, total_steps=len(pieces),
                           progress=round(index / len(pieces), 3))
                name = f"{prefix}_piece{index}.mp4"
                if len(pieces) == 1:
                    shutil.copyfile(source, INPUT / name)
                else:
                    cut = await asyncio.to_thread(subprocess.run, ltx_piece_command(options, piece, source, INPUT / name),
                                                  capture_output=True, text=True, timeout=900)
                    if cut.returncode or not (INPUT / name).is_file():
                        raise RuntimeError(f"Cutting piece {index + 1} failed: " + cut.stderr.strip()[-800:])
                leftovers.append(INPUT / name)
                pin_name = None
                if parts:
                    pin_name = f"{prefix}_piece{index}_pin.png"
                    pin = await asyncio.to_thread(
                        subprocess.run, ltx_pin_command(parts[-1], piece["start"] - pieces[index - 1]["start"],
                                                        INPUT / pin_name), capture_output=True, text=True, timeout=300)
                    if pin.returncode or not (INPUT / pin_name).is_file():
                        raise RuntimeError(f"Reading the pin frame for piece {index + 1} failed: "
                                           + pin.stderr.strip()[-800:])
                    leftovers.append(INPUT / pin_name)
                piece_prefix = f"{prefix}_piece{index}"
                workflow = ltx_upscale_workflow(options, name, piece_prefix, seed, piece["frames"], pin_name)
                if "workflow" not in runtime:
                    runtime["workflow"] = {
                        "builder": f"ltx_upscale_workflow, {len(pieces)} piece{'s' if len(pieces) > 1 else ''}",
                        "node_count": len(workflow),
                        "node_classes": sorted({str(node.get("class_type")) for node in workflow.values()}),
                        "nodes": workflow_node_values(workflow),
                        "nodes_note": "Piece 1's graph; later pieces add the frame-0 pin and differ in clip and seed."}
                prompt_id = await self.comfy.submit(workflow, str(uuid.uuid4()))
                runtime.setdefault("comfy", {}).setdefault("prompt_ids", []).append(prompt_id)
                runtime["comfy"]["prompt_id"] = prompt_id
                update_job(job["id"], prompt_id=prompt_id, runtime=runtime)
                refusals = RefusalClock()
                while True:
                    if job["id"] in self.cancelled:
                        raise RuntimeError("Generation canceled")
                    history, history_error = await self._read_comfy_history(prompt_id)
                    await self._check_comfy_refusals(prompt_id, history_error, refusals)
                    status = (history or {}).get("status", {})
                    errors = [m for m in status.get("messages", []) if m and m[0] == "execution_error"]
                    if errors:
                        raise RuntimeError(f"ComfyUI failed on piece {index + 1}: "
                                           + json.dumps(errors[-1][1], ensure_ascii=False)[:3000])
                    if status.get("completed"):
                        break
                    await asyncio.sleep(3)
                video = None
                for _ in range(12):
                    video = find_video(piece_prefix)
                    if video:
                        break
                    await asyncio.sleep(5)
                if not video:
                    raise RuntimeError(f"Piece {index + 1} finished but no MP4 was found")
                parts.append(Path(video))
                leftovers.append(Path(video))

            update_job(job["id"], phase="processing", progress=0.97)
            joined = await asyncio.to_thread(subprocess.run, ltx_join_command(options, parts, source, output),
                                             capture_output=True, text=True, timeout=1800)
            if joined.returncode:
                output.unlink(missing_ok=True)
                raise RuntimeError("Joining the pieces failed: " + joined.stderr.strip()[-1500:])
            update_job(job["id"], status="verifying", phase="verifying", progress=1, eta_seconds=0)
            probe = await asyncio.to_thread(media_probe, output, require_audio=not bool(job.get("no_audio")))
            metrics = {"generation_seconds": round(time.monotonic() - started, 1), "ffprobe": probe,
                       "pieces": {"count": len(pieces), "frames": [p["frames"] for p in pieces], "seeds": seeds,
                                  "expected_frames": options["out_frames"]}}
            update_job(job["id"], status="completed", phase="completed", progress=1, eta_seconds=0,
                       output_path=str(output), metrics=metrics, finished_at=now_iso(), error=None)
            await asyncio.to_thread(finalize_completed_asset, "job", job["id"])
        finally:
            shutil.rmtree(work, ignore_errors=True)
            for path in leftovers:
                path.unlink(missing_ok=True)

    async def _run_chunked_post_job(self, job: dict, options: dict, estimated_total: float | None):
        """Upscale or smooth a long clip chunk by chunk in one job (issue #44): each chunk is cut from the source, processed
        exactly like a short clip (VE_CLI, or the ComfyUI post graph), and the kept frames of every chunk are joined in
        order at the target frame rate with the source's own sound (post_process.chunk_plan / chunk_keep)."""
        source = INPUT / (job.get("input_name") or "")
        if not job.get("input_name") or not source.is_file():
            raise RuntimeError("The source video for this post-process job is missing")
        ve = uses_visual_enhancer(options)
        if ve and not visual_enhancer_ready():
            raise RuntimeError("Visual Enhancer is not set up: point visual_enhancer_cli in config.local.json at "
                               "your VE_CLI.exe")
        if ve:
            if await self.comfy.ready():
                await self._free_comfy_models()
            else:
                self.loaded_engine_family = None
        else:
            missing = [str(path) for path in post_required_files(options) if not path.exists()]
            if missing:
                raise RuntimeError("Post-process model is not installed: " + ", ".join(missing))
            await self.comfy.ensure_started()
        chunks = options["chunks"]
        prefix = f"h3_bridge_{job['id']}"
        work = TEMP / f"{prefix}_chunks"
        shutil.rmtree(work, ignore_errors=True)
        work.mkdir(parents=True)
        output = OUTPUT / f"{prefix}_00001_.mp4"
        # The run-details panel reads the same runtime record as every other job: ComfyUI / PyTorch / CUDA versions,
        # the workflow and its nodes, the prompt ID (issue #78: the panel was empty on every upscale).
        runtime = {} if ve else await self.comfy.runtime_metadata()
        runtime.update({"job": {"mode": job["mode"], "engine": job["engine"], "method": options["method"],
                                "width": job["width"], "height": job["height"], "duration": job["duration"],
                                "seed": job.get("seed"), "no_audio": bool(job.get("no_audio"))},
                        "chunks": {"count": len(chunks), "frames": [c["count"] for c in chunks],
                                   "borrowed_next_frame": any(c["borrow"] for c in chunks)}})
        if ve:
            runtime["workflow"] = {"builder": f"visual_enhancer_cli ({options['method']}), {len(chunks)} chunks"}
        update_job(job["id"], status="running", phase="sampling", progress=0, step=0, total_steps=len(chunks),
                   runtime=runtime, eta_seconds=round(estimated_total, 1) if estimated_total else None)
        started = time.monotonic()
        chunk_options = {k: v for k, v in options.items() if k != "chunks"}
        chunk_options["audio"] = False
        parts: list[Path] = []
        leftovers: list[Path] = []
        try:
            for index, chunk in enumerate(chunks):
                if job["id"] in self.cancelled:
                    raise RuntimeError("Generation canceled")
                update_job(job["id"], phase="sampling", step=index + 1, total_steps=len(chunks),
                           progress=round(index / len(chunks), 3))
                piece = work / f"chunk{index}.mp4"
                frames_in = chunk["count"] + int(chunk["borrow"])
                cut = await asyncio.to_thread(subprocess.run, chunk_cut_command(options, chunk, source, piece),
                                              capture_output=True, text=True, timeout=900)
                if cut.returncode:
                    raise RuntimeError(f"Cutting chunk {index + 1} failed: " + cut.stderr.strip()[-800:])
                piece_options = {**chunk_options, "source_frames": frames_in}
                if ve:
                    rendered = work / f"chunk{index}_out.mp4"
                    command = visual_enhancer_command(VISUAL_ENHANCER_CLI, piece_options, piece, rendered)
                    # VE's output goes to files, as in the single run: an unread pipe filled up and VE stopped on the
                    # first chunk (issue #43, the first per-shot FSR 3 run, 2026-11-30)
                    stderr_path = work / f"chunk{index}_ve_stderr.txt"
                    with (work / f"chunk{index}_ve_stdout.txt").open("wb") as stdout, stderr_path.open("wb") as stderr:
                        process = subprocess.Popen(command, stdout=stdout, stderr=stderr, cwd=str(work),
                                                   creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
                        chunk_started = time.monotonic()
                        try:
                            while process.poll() is None:
                                if job["id"] in self.cancelled:
                                    raise RuntimeError("Generation canceled")
                                if time.monotonic() - chunk_started > VISUAL_ENHANCER_TIMEOUT_SECONDS:
                                    raise RuntimeError(f"Visual Enhancer did not finish chunk {index + 1} in time")
                                await asyncio.sleep(1)
                        finally:
                            await asyncio.to_thread(self._kill_process_tree, process)
                    if process.returncode != 0 or not rendered.is_file():
                        reason = stderr_path.read_text(encoding="utf-8", errors="replace").strip()[-800:]
                        raise RuntimeError(f"Visual Enhancer failed on chunk {index + 1} (exit {process.returncode})"
                                           + (f": {reason}" if reason else ""))
                    parts.append(rendered)
                else:
                    name = f"{prefix}_chunk{index}.mp4"
                    shutil.copyfile(piece, INPUT / name)
                    leftovers.append(INPUT / name)
                    chunk_prefix = f"{prefix}_chunk{index}"
                    chunk_workflow = post_process_workflow(piece_options, name, chunk_prefix)
                    if "workflow" not in runtime:
                        runtime["workflow"] = {
                            "builder": f"post_process_workflow ({options['method']}), {len(chunks)} chunks",
                            "node_count": len(chunk_workflow),
                            "node_classes": sorted({str(node.get("class_type")) for node in chunk_workflow.values()}),
                            "nodes": workflow_node_values(chunk_workflow),
                            "nodes_note": "Chunk 1's graph; later chunks differ only in their input clip and frame count."}
                    prompt_id = await self.comfy.submit(chunk_workflow, str(uuid.uuid4()))
                    runtime.setdefault("comfy", {}).setdefault("prompt_ids", []).append(prompt_id)
                    runtime["comfy"]["prompt_id"] = prompt_id
                    update_job(job["id"], prompt_id=prompt_id, runtime=runtime)
                    refusals = RefusalClock()
                    while True:
                        if job["id"] in self.cancelled:
                            raise RuntimeError("Generation canceled")
                        history, history_error = await self._read_comfy_history(prompt_id)
                        await self._check_comfy_refusals(prompt_id, history_error, refusals)
                        status = (history or {}).get("status", {})
                        errors = [m for m in status.get("messages", []) if m and m[0] == "execution_error"]
                        if errors:
                            raise RuntimeError(f"ComfyUI failed on chunk {index + 1}: "
                                               + json.dumps(errors[-1][1], ensure_ascii=False)[:3000])
                        if status.get("completed"):
                            break
                        await asyncio.sleep(3)
                    video = None
                    for _ in range(12):
                        video = find_video(chunk_prefix)
                        if video:
                            break
                        await asyncio.sleep(5)
                    if not video:
                        raise RuntimeError(f"Chunk {index + 1} finished but no MP4 was found")
                    parts.append(Path(video))
                    leftovers.append(Path(video))

            update_job(job["id"], phase="processing", progress=0.97)
            keeps = [chunk_keep(options, chunk) for chunk in chunks]
            command = chunk_join_command(options, parts, source, output)
            joined = await asyncio.to_thread(subprocess.run, command, capture_output=True, text=True, timeout=1800)
            if joined.returncode:
                output.unlink(missing_ok=True)
                raise RuntimeError("Joining the chunks failed: " + joined.stderr.strip()[-1500:])
            if needs_rate_step(options):   # 60 / 120 fps: the joined RIFE xN clip stepped to the target rate
                await self._decimate_output(output, options)
            update_job(job["id"], status="verifying", phase="verifying", progress=1, eta_seconds=0)
            probe = await asyncio.to_thread(media_probe, output, require_audio=not bool(job.get("no_audio")))
            metrics = {"generation_seconds": round(time.monotonic() - started, 1), "ffprobe": probe,
                       "chunks": {"count": len(chunks), "kept_frames": keeps, "expected_frames": options["frames"],
                              "cuts": options.get("cuts") or []}}
            update_job(job["id"], status="completed", phase="completed", progress=1, eta_seconds=0,
                       output_path=str(output), metrics=metrics, finished_at=now_iso(), error=None)
            await asyncio.to_thread(finalize_completed_asset, "job", job["id"])
        finally:
            shutil.rmtree(work, ignore_errors=True)
            for path in leftovers:
                path.unlink(missing_ok=True)

    async def _run_visual_enhancer_job(self, job: dict, options: dict, estimated_total: float | None):
        """Upscale (RTX VSR) or smooth (FSR 3) one video with the user's own Visual Enhancer VE_CLI.exe (issue #39).

        VE shares the GPU with ComfyUI, so ComfyUI's models are freed first. It runs as an owned child process with a
        time limit and stops on cancel; FFmpeg then crops to the target and copies the source's original sound.
        """
        if not visual_enhancer_ready():
            raise RuntimeError("Visual Enhancer is not set up: point visual_enhancer_cli in config.local.json at "
                               "your VE_CLI.exe")
        source = INPUT / (job.get("input_name") or "")
        if not job.get("input_name") or not source.is_file():
            raise RuntimeError("The source video for this post-process job is missing")
        if await self.comfy.ready():
            await self._free_comfy_models()
        else:
            self.loaded_engine_family = None

        prefix = f"h3_bridge_{job['id']}"
        work = TEMP / f"{prefix}_visual_enhancer"
        shutil.rmtree(work, ignore_errors=True)
        work.mkdir(parents=True)
        rendered = work / "rendered.mp4"
        output = OUTPUT / f"{prefix}_00001_.mp4"
        ve_source = source
        if options["method"] == "rtx" and options.get("source_frames"):
            # Issue #108: RTX VSR can drop the last frames; it gets spare frames, trimmed off in the finishing pass.
            ve_source = work / "with_spare_frames.mp4"
            pad = await asyncio.to_thread(
                subprocess.run, spare_frames_command(source, ve_source, int(options["source_frames"]),
                                                     float(options.get("source_fps") or 24)),
                capture_output=True, text=True, timeout=600)
            if pad.returncode or not ve_source.is_file():
                raise RuntimeError("Adding spare frames for RTX VSR failed: " + pad.stderr.strip()[-800:])
        command = visual_enhancer_command(VISUAL_ENHANCER_CLI, options, ve_source, rendered)
        runtime = {
            "job": {"mode": job["mode"], "engine": job["engine"], "method": options["method"],
                    "width": job["width"], "height": job["height"], "duration": job["duration"],
                    "seed": job.get("seed"), "no_audio": bool(job.get("no_audio"))},
            "visual_enhancer": {"cli": str(VISUAL_ENHANCER_CLI), "arguments": command[1:]},
        }
        update_job(job["id"], status="running", phase="sampling", progress=0, step=0, total_steps=0,
                   runtime=runtime, eta_seconds=round(estimated_total, 1) if estimated_total else None)
        started = time.monotonic()
        peak: dict = {}
        samples: list[dict] = []
        stdout_path, stderr_path = work / "ve_stdout.txt", work / "ve_stderr.txt"
        try:
            with stdout_path.open("wb") as stdout, stderr_path.open("wb") as stderr:
                process = subprocess.Popen(
                    command, stdout=stdout, stderr=stderr, cwd=str(work),
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
                try:
                    while process.poll() is None:
                        elapsed = time.monotonic() - started
                        if job["id"] in self.cancelled:
                            raise RuntimeError("Generation canceled")
                        if elapsed > VISUAL_ENHANCER_TIMEOUT_SECONDS:
                            raise RuntimeError(f"Visual Enhancer did not finish within "
                                               f"{VISUAL_ENHANCER_TIMEOUT_SECONDS // 60} minutes; it was stopped")
                        sample = await asyncio.to_thread(gpu_sample, None)
                        if sample:
                            samples.append({"at_seconds": round(elapsed, 1), **sample})
                            if (sample.get("vram_used_mib") or 0) > (peak.get("vram_used_mib") or 0):
                                peak = sample
                        if estimated_total:
                            fraction = min(0.95, elapsed / estimated_total)
                            update_job(job["id"], progress=round(fraction, 3),
                                       eta_seconds=round(max(0.0, estimated_total - elapsed), 1))
                        await asyncio.sleep(1)
                finally:
                    await asyncio.to_thread(self._kill_process_tree, process)
            ve_seconds = round(time.monotonic() - started, 1)
            report = stdout_path.read_text(encoding="utf-8", errors="replace").strip()
            errors = stderr_path.read_text(encoding="utf-8", errors="replace").strip()
            try:
                result = json.loads(report.splitlines()[-1]) if report else {}
            except json.JSONDecodeError:
                result = {"raw": report[-2000:]}
            runtime["visual_enhancer"].update(exit_code=process.returncode, seconds=ve_seconds, result=result)
            update_job(job["id"], runtime=runtime)
            if process.returncode != 0 or not rendered.is_file():
                item_errors = [item.get("error") for item in result.get("items") or [] if item.get("error")]
                stderr_lines = [line for line in errors.splitlines() if line.strip()]
                detail = (item_errors or stderr_lines[-1:] or [f"exit code {process.returncode}"])[-1]
                raise RuntimeError("Visual Enhancer failed: " + str(detail)[:2000])

            update_job(job["id"], phase="processing", progress=0.97)
            finish = await asyncio.to_thread(
                subprocess.run, visual_enhancer_finish_command(options, rendered, source, output),
                capture_output=True, text=True, timeout=600,
            )
            if finish.returncode:
                output.unlink(missing_ok=True)
                raise RuntimeError("Finishing the Visual Enhancer video failed: " + finish.stderr.strip()[-1500:])
            update_job(job["id"], status="verifying", phase="verifying", progress=1, eta_seconds=0)
            probe = await asyncio.to_thread(media_probe, output, require_audio=not bool(job.get("no_audio")))
            metrics = {"generation_seconds": round(time.monotonic() - started, 1),
                       "visual_enhancer_seconds": ve_seconds, "peak_gpu": peak,
                       "samples": keep_samples(samples), "ffprobe": probe}
            update_job(job["id"], status="completed", phase="completed", progress=1, eta_seconds=0,
                       output_path=str(output), metrics=metrics, finished_at=now_iso(), error=None)
            await asyncio.to_thread(finalize_completed_asset, "job", job["id"])
        finally:
            shutil.rmtree(work, ignore_errors=True)

    async def assemble_sequence(self, sequence_id: str):
        sequence = get_sequence(sequence_id, public=False)
        if not sequence:
            raise RuntimeError("Sequence not found")
        with connect() as db:
            rows = db.execute(
                """
                SELECT i.item_index,i.clip_path,i.job_id,i.source_job_id,i.source_sequence_id,
                       j.output_path AS job_output_path
                FROM sequence_items i
                LEFT JOIN jobs j ON j.id=i.job_id
                WHERE i.sequence_id=? ORDER BY i.item_index
                """,
                (sequence_id,),
            ).fetchall()
        clips: list[Path] = []
        path_updates: list[tuple[str, int, str]] = []
        for row in rows:
            current: Path | None = None
            if row["job_id"]:
                current = resolve_asset_path("job", row["job_id"])
            if not current and row["source_job_id"]:
                current = resolve_asset_path("job", row["source_job_id"])
            if not current and row["source_sequence_id"]:
                current = resolve_asset_path("sequence", row["source_sequence_id"])
            if not current and row["clip_path"]:
                candidate = Path(row["clip_path"])
                current = candidate if candidate.is_file() else None
            if current:
                clips.append(current)
                if str(current) != str(row["clip_path"] or ""):
                    path_updates.append((str(current), row["item_index"], sequence_id))
        if path_updates:
            with connect() as db:
                db.executemany(
                    "UPDATE sequence_items SET clip_path=? WHERE item_index=? AND sequence_id=?",
                    path_updates,
                )
        if len(clips) != int(sequence["total_items"]):
            raise RuntimeError("Not every selected clip is available for assembly")
        if any(not path.exists() for path in clips):
            raise RuntimeError("One or more source clips are missing from disk")

        update_sequence(
            sequence_id, status="verifying", phase="assembling", progress=0.99,
            current_item=sequence["total_items"], eta_seconds=None,
        )
        output_dir = SEQUENCES / sequence_id
        output_name = "connected-final.mp4" if sequence["kind"] == "connected" else "history-joined.mp4"
        output = output_dir / output_name
        started = time.monotonic()
        result = await asyncio.to_thread(assemble_clips, clips, output)
        metrics = {
            "assembly_seconds": round(time.monotonic() - started, 1),
            "source_count": result["source_count"],
            "source_durations": result["source_durations"],
            "ffprobe": result["ffprobe"],
        }
        update_sequence(
            sequence_id, status="completed", phase="completed", progress=1,
            eta_seconds=0, output_path=str(output), metrics=metrics,
            error=None, finished_at=now_iso(),
        )
        await asyncio.to_thread(finalize_completed_asset, "sequence", sequence_id)
